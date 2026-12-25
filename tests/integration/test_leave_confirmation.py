"""Exercise the real FastAPI routes and PostgreSQL writes with a synthetic trusted proxy."""

from concurrent.futures import ThreadPoolExecutor
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest


PATH = "/api/v1/leave-amendments"
ISSUER = "https://issuer.example"
ACTOR = uuid5(NAMESPACE_URL, f"{ISSUER}#reviewer")
HEADERS = {"X-Forwarded-User": "reviewer", "X-Forwarded-Groups": "workspace-users,maintainers"}


@pytest.fixture
def client(decision_catalog, monkeypatch):
    from fastapi.testclient import TestClient

    from backend.app.main import app
    from backend.ingestion import store

    _, url = decision_catalog
    for key, value in {
        "ENVIRONMENT": "production", "INGEST_DATABASE_URL": url,
        "OIDC_ISSUER_URL": ISSUER, "OIDC_AUDIENCE": "kinegraph",
        "OIDC_ALLOWED_GROUP": "workspace-users", "OIDC_MAINTAINER_GROUP": "maintainers",
        "TRUST_PROXY_AUTH_HEADERS": True,
    }.items():
        monkeypatch.setattr(store.settings, key, value)
    store._engine.cache_clear()
    try:
        yield TestClient(app, headers=HEADERS)
    finally:
        store._engine().dispose()
        store._engine.cache_clear()


def seed(db, tenant="workspace", actor=ACTOR, current=True):
    revision, proposal = uuid4(), uuid4()
    db.execute("""
        INSERT INTO leave_amendments (
            tenant_id, revision_id, policy_id, policy_version, maintainer_id, amendment_summary,
            impact_assessment, proposal_ref, context_refs, is_current
        ) VALUES (%s, %s, gen_random_uuid(), 'v2.3', %s, 'Increase annual leave from 20 to 25 days',
                  'No payroll dependency identified.', %s, ARRAY[gen_random_uuid()], %s)
    """, (tenant, revision, actor, proposal, current))
    return f"{PATH}/{revision}/confirm", {"proposal_ref": str(proposal)}


def counts(db):
    return db.execute("""
        SELECT (SELECT count(confirmed_event_id) FROM leave_amendments),
               (SELECT count(*) FROM decision_events), (SELECT count(*) FROM decision_outbox)
    """).fetchone()


def test_concurrent_retry_reuses_exact_confirmation(client, decision_catalog):
    db, _ = decision_catalog
    path, body = seed(db)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post(path, json=body), range(2)))
    responses.append(client.post(path, json=body))
    assert all(r.status_code == 200 for r in responses)
    assert len({r.json()["event_id"] for r in responses}) == 1
    assert counts(db) == (1, 1, 1)
    assert db.execute("""
        SELECT e.actor_id, o.state, o.attempts FROM leave_amendments a
        JOIN decision_events e ON (e.tenant_id, e.event_id) = (a.tenant_id, a.confirmed_event_id)
        JOIN decision_outbox o ON (o.tenant_id, o.event_id) = (e.tenant_id, e.event_id)
        WHERE e.event_id = %s AND e.sequence = 1 AND e.action_kind = 'impact_confirmed'
          AND (e.revision_id, e.policy_id, e.policy_version, e.proposal_ref, e.context_refs)
            = (a.revision_id, a.policy_id, a.policy_version, a.proposal_ref, a.context_refs)
    """, (responses[0].json()["event_id"],)).fetchone() == (ACTOR, "pending", 0)
    assert client.get(PATH).json() == []


def test_scope_staleness_and_forged_identity(client, decision_catalog):
    db, _ = decision_catalog
    path, body = seed(db)
    for hidden, status in [(seed(db, tenant="other"), 404), (seed(db, actor=uuid4()), 404),
                           (seed(db, current=False), 409)]:
        assert client.post(hidden[0], json=hidden[1]).status_code == status
    queue = client.get(PATH)
    assert queue.headers["cache-control"] == "no-store"
    assert [item["proposal_ref"] for item in queue.json()] == [body["proposal_ref"]]
    assert client.post(path, json={**body, "tenant_id": "other", "actor_id": str(ACTOR)}).status_code == 422
    assert client.post(path, json={"proposal_ref": str(uuid4())}).status_code == 409
    assert client.post(path, json=body, headers={"X-Forwarded-Groups": "workspace-users"}).status_code == 403
    assert client.post(path, json=body, headers={"X-Forwarded-User": ""}).status_code == 401
    db.execute("UPDATE leave_amendments SET is_current=false WHERE proposal_ref=%s", (body["proposal_ref"],))
    assert client.post(path, json=body).status_code == 409
    assert counts(db) == (0, 0, 0)


def test_review_content_and_receipt_cannot_be_replaced_in_place(client, decision_catalog):
    from psycopg.errors import ObjectNotInPrerequisiteState

    db, _ = decision_catalog
    path, body = seed(db)
    with pytest.raises(ObjectNotInPrerequisiteState):
        db.execute("UPDATE leave_amendments SET impact_assessment = 'Different assessment'")
    assert client.post(path, json=body).status_code == 200
    with pytest.raises(ObjectNotInPrerequisiteState):
        db.execute("UPDATE leave_amendments SET confirmed_event_id = NULL")
    assert counts(db) == (1, 1, 1)


@pytest.mark.parametrize("table,operation", [
    ("decision_events", "INSERT"), ("leave_amendments", "UPDATE"), ("decision_outbox", "INSERT"),
])
def test_failure_at_each_write_rolls_back_and_allows_retry(client, decision_catalog, table, operation):
    db, _ = decision_catalog
    path, body = seed(db)
    db.execute("""CREATE FUNCTION inject_failure() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'synthetic failure'; END; $$""")
    db.execute(f"CREATE TRIGGER fail_write AFTER {operation} ON {table} FOR EACH ROW EXECUTE FUNCTION inject_failure()")
    response = client.post(path, json=body)
    assert response.status_code == 503
    assert "synthetic failure" not in response.text
    assert counts(db) == (0, 0, 0)
    db.execute(f"DROP TRIGGER fail_write ON {table}")
    assert client.post(path, json=body).status_code == 200
    assert counts(db) == (1, 1, 1)
