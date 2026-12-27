"""Run only against the disposable P0 PostgreSQL database."""

from uuid import uuid4

import pytest

@pytest.fixture
def application(decision_catalog):
    database, _ = decision_catalog
    # Give a non-owner even the mutation grants so the trigger itself is exercised.
    role = f"decision_test_{uuid4().hex}"
    with database.transaction(force_rollback=True):
        database.execute(f"CREATE ROLE {role} NOLOGIN")
        schema = database.execute("SELECT current_schema()").fetchone()[0]
        database.execute(f"GRANT USAGE ON SCHEMA {schema} TO {role}")
        database.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON decision_events TO {role}")
        database.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON decision_outbox TO {role}")
        database.execute(f"GRANT TRUNCATE ON leave_amendments, pending_risk_reviews TO {role}")
        database.execute(f"SET LOCAL ROLE {role}")
        yield database


CONFIRM = """
    INSERT INTO decision_events (
        tenant_id, event_id, decision_id, sequence, schema_version, actor_id, policy_id,
        revision_id, policy_version, event_time, recorded_time, action_kind, context_refs, proposal_ref
    ) VALUES (
        %s, %s, %s, 1, 'decision.v1', gen_random_uuid(), gen_random_uuid(),
        gen_random_uuid(), 'v2.3', now(), now(), 'impact_confirmed', ARRAY[gen_random_uuid()], gen_random_uuid()
    )
"""


def test_tenant_keys_and_delivery_reference(application):
    from psycopg.errors import ForeignKeyViolation, UniqueViolation

    db = application
    event, decision = uuid4(), uuid4()
    db.execute(CONFIRM, ("alpha", event, decision))
    for duplicate in [("alpha", event, uuid4()), ("alpha", uuid4(), decision)]:
        with pytest.raises(UniqueViolation), db.transaction():
            db.execute(CONFIRM, duplicate)
    with pytest.raises(ForeignKeyViolation), db.transaction():
        db.execute("INSERT INTO decision_outbox (tenant_id, event_id) VALUES ('beta', %s)", (event,))
    db.execute(CONFIRM, ("beta", event, decision))


def test_outcome_requires_previous_event_in_same_decision(application):
    from psycopg.errors import ForeignKeyViolation

    db = application
    decision = uuid4()
    db.execute(CONFIRM, ("alpha", uuid4(), decision))
    outcome = """
        INSERT INTO decision_events (
            tenant_id, event_id, decision_id, sequence, schema_version, actor_id, policy_id,
            revision_id, policy_version, event_time, recorded_time, action_kind, outcome_ref
        )
        SELECT %s, gen_random_uuid(), %s, %s, schema_version, gen_random_uuid(), policy_id,
               revision_id, policy_version, now(), now(), 'outcome_recorded', gen_random_uuid()
        FROM decision_events WHERE tenant_id = 'alpha' AND sequence = 1
    """
    for invalid in [("alpha", decision, 3), ("alpha", uuid4(), 2), ("beta", decision, 2)]:
        with pytest.raises(ForeignKeyViolation), db.transaction():
            db.execute(outcome, invalid)
    assert db.execute(outcome, ("alpha", decision, 2)).rowcount == 1


def test_dispatch_and_attempted_mutations_preserve_history(application):
    from psycopg.errors import ObjectNotInPrerequisiteState

    db = application
    event = uuid4()
    db.execute(CONFIRM, ("alpha", event, uuid4()))
    read = "SELECT * FROM decision_events WHERE tenant_id = 'alpha' AND event_id = %s"
    original = db.execute(read, (event,)).fetchone()
    assert db.execute("""
        INSERT INTO decision_outbox (tenant_id, event_id) VALUES ('alpha', %s)
        RETURNING state, attempts
    """, (event,)).fetchone() == ("pending", 0)
    assert db.execute("""
        UPDATE decision_outbox SET attempts = attempts + 1, state = 'dispatched'
        WHERE tenant_id = 'alpha' AND event_id = %s RETURNING state, attempts
    """, (event,)).fetchone() == ("dispatched", 1)
    for statement in (
        "UPDATE decision_events SET policy_version = 'v3'",
        "DELETE FROM decision_events",
        "TRUNCATE decision_events CASCADE",
    ):
        with pytest.raises(ObjectNotInPrerequisiteState, match="append-only"), db.transaction():
            db.execute(statement)
    assert db.execute(read, (event,)).fetchone() == original
