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
        "OIDC_CREATOR_GROUP": "creators", "TRUST_PROXY_AUTH_HEADERS": True,
    }.items():
        monkeypatch.setattr(store.settings, key, value)
    store._engine.cache_clear()
    try:
        yield TestClient(app, headers=HEADERS)
    finally:
        store._engine().dispose()
        store._engine.cache_clear()


def seed(db, tenant="workspace", actor=ACTOR, current=True, impact="uncertain", limits=False, policy=None):
    revision, proposal = uuid4(), uuid4()
    db.execute("""
        INSERT INTO leave_amendments (
            tenant_id, revision_id, policy_id, policy_version, maintainer_id, amendment_summary,
            impact_assessment, proposal_ref, context_refs, is_current, impact, within_limits
        ) VALUES (%s, %s, %s, 'v2.3', %s, 'Increase annual leave from 20 to 25 days',
                  'No payroll dependency identified.', %s, ARRAY[gen_random_uuid()], %s, %s, %s)
    """, (tenant, revision, policy or uuid4(), actor, proposal, current, impact, limits))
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


CREATOR = {"X-Forwarded-User": "creator", "X-Forwarded-Groups": "workspace-users,creators"}


def act(client, path, body, seq, kind, creator=False, **refs):
    return client.post(path.replace("/confirm", "/actions"), headers=CREATOR if creator else {},
                       json={**body, "sequence": seq, "action": {"kind": kind, **refs}})


@pytest.mark.parametrize("impact,limits,escalated", [
    ("nonfinancial", True, False), ("nonfinancial", False, True),
    ("financial", True, True), ("uncertain", True, True),
])
def test_publish_exact_revision(client, decision_catalog, impact, limits, escalated):
    db, _ = decision_catalog
    path, body = seed(db, impact=impact, limits=limits)
    assert client.post(path, json=body).status_code == 200
    seq = 1
    if escalated:
        assert act(client, path, body, seq, "published").status_code == 403
        assert act(client, path, body, seq, "approved").status_code == 403
        assert act(client, path, body, seq, "approved", True).status_code == 200
        seq += 1
    response = act(client, path, body, seq, "published")
    assert response.status_code == 200
    assert act(client, path, body, seq, "published").json() == response.json()
    assert counts(db) == (1, seq+1, seq+1)
    assert str(db.execute("SELECT revision_id FROM published_leave_policies").fetchone()[0]) in path


def test_rejected_challenge_and_superseded_approval(client, decision_catalog):
    db, _ = decision_catalog
    path, body = seed(db, impact="nonfinancial", limits=True)
    assert client.post(path, json={**body, "evidence_ref": str(uuid4())}).status_code == 200
    assert act(client, path, body, 1, "rejected", True).status_code == 200
    assert act(client, path, body, 2, "published").status_code == 403
    review = client.get(PATH+"/lifecycle").json()[0]
    assert [e["action_kind"] for e in review["history"]] == ["impact_disputed", "rejected"]
    path, body = seed(db)
    client.post(path, json=body)
    assert act(client, path, body, 1, "approved", True).status_code == 200
    db.execute("UPDATE leave_amendments SET is_current=false")
    assert act(client, path, body, 2, "published").status_code == 409
    policy = db.execute("SELECT policy_id FROM leave_amendments WHERE proposal_ref=%s",
                        (body["proposal_ref"],)).fetchone()[0]
    replacement, new_body = seed(db, policy=policy)
    assert act(client, replacement, new_body, 1, "published").status_code == 409
    assert client.post(replacement, json=new_body).status_code == 200
    assert act(client, replacement, new_body, 1, "published").status_code == 403
    other, payload = seed(db, tenant="other")
    assert act(client, other, payload, 1, "approved", True).status_code == 404


def test_incident_replay(client, decision_catalog):
    from backend.ingestion.leave import replay
    db, _ = decision_catalog
    path, body = seed(db, impact="nonfinancial", limits=True)
    client.post(path, json=body)
    ref = uuid4()
    refs = dict(incident_ref=str(ref), evidence_ref=str(uuid4()))
    for seq, (kind, creator, active) in enumerate([
        ("proposed", False, False), ("confirmed", True, True), ("disputed", False, True),
        ("retained", True, True), ("disputed", True, True), ("revoked", True, False)
    ], 1):
        if kind != "disputed":
            assert act(client, path, body, seq, kind, not creator, **refs).status_code == 403
        response = act(client, path, body, seq, kind, creator, **refs)
        assert response.status_code == 200
        assert act(client, path, body, seq, kind, creator, **refs).json() == response.json()
        review = client.get(PATH+"/lifecycle").json()[0]
        assert review["projection_eligible"] is active
        assert review["incidents"][0]["active"] is active
    history = review["history"]
    assert [replay(history[:i])[1][str(ref)] for i in (3,4,5,6,7)] == [
        "confirmed", "disputed", "confirmed", "disputed", "revoked"]
    refs["incident_ref"] = str(uuid4())
    assert act(client, path, body, 7, "proposed", **refs).status_code == 200
    assert act(client, path, body, 8, "declined", True, **refs).status_code == 200
    assert not client.get(PATH+"/lifecycle").json()[0]["projection_eligible"]


def test_dispatch_crash_and_concurrent_claim(client, decision_catalog):
    from backend.workers.decision_outbox import dispatch_one
    from sqlalchemy import text
    db, _ = decision_catalog
    path, body = seed(db)
    client.post(path, json=body)
    db.execute("CREATE TABLE effects (event_id uuid PRIMARY KEY)")

    def consume(conn, event):
        conn.execute(text("INSERT INTO effects VALUES (:event_id)"), dict(event))
        assert not dispatch_one(consume)

    def crash(conn, event):
        consume(conn, event)
        raise RuntimeError("crash")

    with pytest.raises(RuntimeError):
        dispatch_one(crash)
    assert db.execute("SELECT count(*) FROM effects").fetchone() == (0,)
    assert db.execute("SELECT state, attempts FROM decision_outbox").fetchone() == ("pending", 1)
    db.execute("UPDATE decision_outbox SET next_attempt_at=now()")
    assert dispatch_one(consume)
    assert not dispatch_one(consume)
    assert db.execute("SELECT count(*) FROM effects").fetchone() == (1,)


def test_backfill_matches_delayed_delivery_and_revocation(client, decision_catalog):
    from backend.ingestion import store
    from backend.ingestion.decision_projection import eligible_traces, projection_consumer
    from backend.workers.decision_outbox import dispatch_one

    db, _ = decision_catalog
    path, body = seed(db, impact="nonfinancial", limits=True)
    client.post(path, json=body)
    target = {}

    def replace(conn, tenant, decision, history):
        key = tenant, decision
        if history:
            target[key] = [row["event_id"] for row in history]
        else:
            target.pop(key, None)

    consume = projection_consumer(replace)
    assert dispatch_one(consume)
    assert not target
    refs = dict(incident_ref=str(uuid4()), evidence_ref=str(uuid4()))
    assert act(client, path, body, 1, "proposed", **refs).status_code == 200
    assert dispatch_one(consume)
    assert not target
    assert act(client, path, body, 2, "confirmed", True, **refs).status_code == 200
    assert dispatch_one(consume)
    with store._engine().begin() as conn:
        assert not list(eligible_traces(conn, "other"))
        trace, = eligible_traces(conn, "workspace")
        assert [e["sequence"] for e in trace] == [1, 2, 3]
        assert str(trace[0]["proposal_ref"]) == body["proposal_ref"]
        assert trace[0]["context_refs"]
        for event in (trace[2], trace[0], trace[0], trace[1]):
            consume(conn, event)
        assert target == {("workspace", trace[0]["decision_id"]): [e["event_id"] for e in trace]}
    assert act(client, path, body, 3, "disputed", **refs).status_code == 200
    assert dispatch_one(consume)
    assert len(next(iter(target.values()))) == 4
    assert act(client, path, body, 4, "revoked", True, **refs).status_code == 200
    assert dispatch_one(consume)
    with store._engine().begin() as conn:
        consume(conn, trace[2])
        assert not list(eligible_traces(conn, "workspace"))
        assert not target


@pytest.mark.parametrize("classification", [None, "override", "exception", "significant"])
def test_only_classified_outcomes_promote_routine_reviews(client, decision_catalog, classification):
    from backend.ingestion import store
    from backend.ingestion.decision_projection import eligible_traces

    db, _ = decision_catalog
    path, body = seed(db, impact="nonfinancial", limits=True)
    client.post(path, json=body)
    db.execute("""
        INSERT INTO decision_events (tenant_id,event_id,decision_id,sequence,schema_version,actor_id,
            policy_id,revision_id,policy_version,event_time,recorded_time,action_kind,outcome_ref,outcome_class)
        SELECT tenant_id,gen_random_uuid(),decision_id,2,schema_version,actor_id,
            policy_id,revision_id,policy_version,now(),now(),'outcome_recorded',gen_random_uuid(),%s
        FROM decision_events
    """, (classification,))
    with store._engine().begin() as conn:
        assert bool(list(eligible_traces(conn, "workspace"))) == bool(classification)
    assert client.get(PATH+"/lifecycle").json()[0]["projection_eligible"] == bool(classification)
