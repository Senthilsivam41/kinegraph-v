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


def seed(db, tenant="workspace", actor=ACTOR, current=True, impact="uncertain", limits=False, policy=None, context=None):
    revision, proposal = uuid4(), uuid4()
    db.execute("""
        INSERT INTO leave_amendments (
            tenant_id, revision_id, policy_id, policy_version, maintainer_id, amendment_summary,
            impact_assessment, proposal_ref, context_refs, is_current, impact, within_limits
        ) VALUES (%s, %s, %s, 'v2.3', %s, 'Increase annual leave from 20 to 25 days',
                  'No payroll dependency identified.', %s, ARRAY[%s], %s, %s, %s)
    """, (tenant, revision, policy or uuid4(), actor, proposal, context or uuid4(), current, impact, limits))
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


@pytest.mark.parametrize("failed", ["graph", "vector"])
def test_projection_gap(client, decision_catalog, failed):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from backend.ingestion import store
    from backend.workers.decision_projections import deliver, lag_seconds

    db, _ = decision_catalog
    engine = store._engine()
    for _ in range(2):
        path, body = seed(db)
        assert client.post(path, json=body).status_code == 200
    good = SimpleNamespace(name="vector" if failed == "graph" else "graph", replace=Mock())
    bad = SimpleNamespace(name=failed, replace=Mock(side_effect=[RuntimeError(), None, None]))
    args = engine, "workspace"
    with pytest.raises(RuntimeError):
        deliver(*args, bad)
    assert deliver(*args, bad)
    assert deliver(*args, good) and deliver(*args, good)
    assert lag_seconds(*args, failed) > 0 and lag_seconds(*args, good.name) == 0
    assert not deliver(*args, bad)
    db.execute("UPDATE decision_outbox SET graph_retry=NULL, vector_retry=NULL")
    assert deliver(*args, bad) and not deliver(*args, good)
    assert good.replace.call_count == 2 and lag_seconds(*args, failed) == 0
    from sqlalchemy.exc import SQLAlchemyError
    offline = Mock()
    offline.connect.side_effect = SQLAlchemyError()
    assert lag_seconds(offline, "workspace", failed) is None
    assert db.execute("SELECT DISTINCT state FROM decision_outbox").fetchall() == [("dispatched",)]


@pytest.fixture
def projection_stores(monkeypatch, tmp_path):
    import os
    from types import SimpleNamespace
    if not os.getenv("DECISION_TEST_PASSWORD"):
        pytest.skip("Requires disposable local Neo4j on port 19787")
    import chromadb
    from backend.services import chroma_service
    from chromadb.config import Settings
    from backend.services.decision_stores import DecisionGraph, DecisionVectors
    from backend.core.config import settings
    with pytest.raises(ValueError, match="dedicated"):
        DecisionGraph(settings.NEO4J_URI, "neo4j", "unused")
    graph = DecisionGraph("bolt://127.0.0.1:19787", "neo4j", os.environ["DECISION_TEST_PASSWORD"])
    vectors = DecisionVectors(chromadb.PersistentClient(path=str(tmp_path), settings=Settings(anonymized_telemetry=False)),
                              lambda s: [1., 0., 0.])

    monkeypatch.setenv("DECISION_NEO4J_URI", "bolt://127.0.0.1:19787")
    monkeypatch.setenv("DECISION_NEO4J_USER", "neo4j")
    monkeypatch.setenv("DECISION_NEO4J_PASSWORD", os.environ["DECISION_TEST_PASSWORD"])
    monkeypatch.setattr(chroma_service, "ChromaService", lambda: SimpleNamespace(
        client=vectors.client, embeddings=SimpleNamespace(embed_query=vectors.embed), close=lambda: None))

    try:
        occupied = graph.driver.execute_query(
            "MATCH (n {tenant:'workspace'}) RETURN n LIMIT 1").records
        if occupied:
            pytest.fail("Release tests require an empty disposable Neo4j workspace")
        try:
            yield graph, vectors
        finally:
            graph.clear("workspace")
    finally:
        graph.driver.close()


def test_private_projections(client, decision_catalog, projection_stores):
    from backend.ingestion import risk, store
    from backend.ingestion.auth import Reviewer
    from backend.workers.decision_projections import deliver, rebuild, withdraw_evidence

    db, _ = decision_catalog
    engine = store._engine()
    tenant = "workspace"
    actor = Reviewer(tenant, ACTOR, True, False)
    graph, vectors = projection_stores
    path, body = seed(db, impact="nonfinancial", limits=True)
    assert client.post(path, json=body).status_code == 200
    decision = db.execute("SELECT decision_id FROM decision_events").fetchone()[0]
    current = dict(revision_id=uuid4(), policy_id=uuid4(), policy_version="v3", impact="nonfinancial",
                   context_refs=db.execute("SELECT context_refs FROM decision_events").fetchone()[0])
    refs = dict(incident_ref=str(uuid4()), evidence_ref=str(uuid4()))
    with engine.connect() as conn:
        def read(user=actor):
            return graph.evidence(conn, user, decision), vectors.search(conn, user, "leave")
        for seq, kind in enumerate(["proposed", "confirmed", "disputed", "revoked"], 1):
            assert act(client, path, body, seq, kind, seq % 2 == 0, **refs).status_code == 200
            for target in (graph, vectors):
                assert deliver(engine, tenant, target)
            cases = risk.candidates(conn, actor, current)
            if seq in (1, 4):
                assert not cases
                assert read() == ([], [])
                continue
            assert cases[0]["outcomes"] == [dict(state=kind, ref=refs["incident_ref"])]
            assert not risk.candidates(conn, actor, dict(current, context_refs=[uuid4()]))
            edges, matches = read()
            assert len(matches) == 1 and matches[0]["sequence"] == seq + 1
            assert [e["state"] for e in edges if e["kind"] == "CAUSED_OUTCOME"] == [kind]
            assert read(actor._replace(tenant_id="other")) == ([], [])
            assert read(actor._replace(actor_id=uuid4())) == ([], [])
            for target in (graph, vectors):
                rebuild(engine, tenant, target)
            assert read() == (edges, matches)
        # Redelivery of just the original event cannot undo revocation.
        db.execute("UPDATE decision_outbox SET graph_at=NULL,vector_at=NULL WHERE event_id IN "
                   "(SELECT event_id FROM decision_events WHERE sequence=1)")
        for target in (graph, vectors):
            assert deliver(engine, tenant, target)
        assert read() == ([], [])
        path, body = seed(db, context=decision)
        assert client.post(path, json=body).status_code == 200
        decision, ref = db.execute("SELECT decision_id,context_refs[1] FROM decision_events WHERE escalated").fetchone()
        for target in (graph, vectors):
            assert deliver(engine, tenant, target)
        assert all(read())
        assert any(e["kind"] == "PRECEDENT_OF" for e in read()[0])
        assert "payroll" not in vectors._collection(tenant).get()["documents"][0]
        before = counts(db)
        withdraw_evidence(engine, tenant, ref)
        assert read() == ([], [])
        for target in (graph, vectors):
            assert deliver(engine, tenant, target)
            assert not deliver(engine, tenant, target)
            rebuild(engine, tenant, target)
        assert counts(db) == before and read() == ([], [])
        assert vectors._collection(tenant).count() == 0
        assert not graph.driver.execute_query("MATCH (n {tenant:$t}) RETURN n", t=tenant).records
        assert all(r["proposal_ref"] != body["proposal_ref"] for r in client.get(PATH+"/lifecycle").json())


@pytest.mark.parametrize("state", ["active", "challenge", "advisory", "unavailable", "no-match"])
def test_risk_receipt(client, decision_catalog, monkeypatch, caplog, state):
    from backend.ingestion import store, risk
    from backend.workers import decision_projections

    db, _ = decision_catalog
    previous, proposal = seed(db)
    assert client.post(previous, json=proposal).status_code == 200
    decision, ref = db.execute("SELECT decision_id,context_refs[1] FROM decision_events").fetchone()
    path, body = seed(db, impact="nonfinancial", limits=True, context=ref)
    monkeypatch.setattr(store.settings, "DECISION_RISK_ENABLED", True)
    monkeypatch.setattr(decision_projections, "lag_seconds", lambda *args: 301 if state == "advisory" else 300)

    def lookup(*args):
        if state == "unavailable":
            raise TimeoutError("private text")
        if state == "no-match":
            return []
        return [dict(decision=str(decision), outcomes=[dict(state="disputed", ref=str(ref))])]

    monkeypatch.setattr(risk, "candidates", lookup)
    review = next(r for r in client.get(PATH+"/lifecycle").json() if r["status"] == "pending")
    snapshot = review["risk"]
    assert snapshot["state"] == ("active" if state == "challenge" else state)
    if state == "unavailable":
        assert "Historical risk check unavailable" in caplog.text and "private text" not in caplog.text
    assert client.post(path, json=body).status_code == 409
    assert client.post(path, json=dict(body, review_id=str(uuid4()))).status_code == 409
    body["review_id"] = snapshot["review_id"]
    if state == "active":
        assert client.post(path, json=dict(body, reason="  ")).status_code == 422
        assert client.post(path, json=dict(body, risk={"state": "advisory"})).status_code == 422
        body["reason"] = "The change excludes payroll."
    if state == "challenge":
        body["evidence_ref"] = str(uuid4())
    receipt = client.post(path, json=body)
    assert receipt.status_code == 200
    assert client.post(path, json=body).json() == receipt.json()
    saved, reason, escalation = db.execute(
        "SELECT risk_snapshot,reassessment_reason,escalated FROM decision_events WHERE event_id=%s",
        (receipt.json()["event_id"],)).fetchone()
    if state == "advisory":
        cutoff = db.execute("SELECT recorded_time FROM decision_events WHERE event_id=%s",
                            (receipt.json()["event_id"],)).fetchone()[0]
        monkeypatch.setattr(store.settings, "DECISION_RISK_MAX_LAG_SECONDS", 600)
        audit = client.get(path.replace("/confirm", "/audit"), params={"as_of": cutoff.isoformat()})
        assert audit.json()["assessment"]["risk"] == dict(snapshot, freshness="stale", redacted=False)
    assert saved == snapshot and reason == body.get("reason") and escalation == (state == "challenge")
    creator = client.get(PATH+"/lifecycle", headers=CREATOR).json()
    assert next(r for r in creator if r["revision_id"] == review["revision_id"])["risk"]["state"] == snapshot["state"]
    url = PATH + "/precedents/" + str(decision)
    db.execute("""INSERT INTO ingest_documents
        (doc_id,owner_sub,content_sha256,source_key,file_name,kind,size_bytes,state,stage,expires_at)
        VALUES (%s,'workspace',%s,%s,'policy.txt','text',5,'done','done',now()+interval '1 hour')""",
        (ref, 'a'*64, f"uploads/{ref}"))
    monkeypatch.setattr("backend.ingestion.objects.download_source",
                        lambda key, target, digest: target.write_bytes(b"leave"))
    assert client.get(url, headers=CREATOR).json()["documents"] == [dict(id=str(ref), name="policy.txt")]
    download = url + "/documents/" + str(ref)
    assert client.get(download).content == b"leave"
    assert client.get(download, headers={"X-Forwarded-User": "another"}).status_code == 404
    assert client.get(url + "/documents/" + str(uuid4())).status_code == 404
    assert client.get(url, headers={"X-Forwarded-User": "another"}).status_code == 404
    decision_projections.withdraw_evidence(store._engine(), "workspace", ref)
    assert client.get(url).status_code == 404
    assert client.get(download).status_code == 404


def test_review_at_recorded_time(client, decision_catalog):
    db, _ = decision_catalog
    path, body = seed(db, impact="nonfinancial", limits=True)
    client.post(path, json=body).raise_for_status()
    audit = path.replace("/confirm", "/audit")
    refs = dict(incident_ref=str(uuid4()), evidence_ref=str(uuid4()))
    for seq, kind in enumerate(("proposed", "confirmed", "disputed", "revoked"), 1):
        act(client, path, body, seq, kind, seq in (2, 4), **refs).raise_for_status()
    times = db.execute("SELECT recorded_time FROM decision_events ORDER BY sequence").fetchall()
    assert client.get(audit, params={"as_of": "2020-01-01"}).status_code == 422
    assert client.get(audit, params={"as_of": "2020-01-01T00:00:00Z"}).status_code == 404
    for i, state in enumerate((None, "proposed", "confirmed", "disputed", "revoked")):
        params = {"as_of": times[i][0].isoformat()}
        response = client.get(audit, params=params, headers=CREATOR)
        assert response.headers["cache-control"] == "no-store"
        result = response.json()
        assert result["incidents"].get(refs["incident_ref"]) == state
        assert len(result["later_events"]) == i
        assert result["assessment"]["proposal_ref"] == body["proposal_ref"]
        assert refs["evidence_ref"] not in str(result["assessment"])
        if not i:
            assert refs["incident_ref"] not in response.text
    assert client.get(audit, params=params, headers={"X-Forwarded-User": "other"}).status_code == 404
    from backend.ingestion import store
    from backend.workers.decision_projections import withdraw_evidence
    withdraw_evidence(store._engine(), "workspace", refs["evidence_ref"])
    assert client.get(audit, params=params, headers=CREATOR).status_code == 404


def test_override_report_scope_and_retries(client, decision_catalog):
    from uuid import UUID
    from backend.ingestion import leave
    from backend.ingestion.auth import Maintainer

    db, _ = decision_catalog
    url = PATH + "/override-report"
    assert client.get(url).json()["override_rate"] is None
    for tenant, actor, overridden in [
        ("workspace", ACTOR, True), ("workspace", ACTOR, False), ("workspace", ACTOR, False),
        ("other", ACTOR, True), ("workspace", uuid4(), True),
    ]:
        path, body = seed(db, tenant=tenant, actor=actor, impact="nonfinancial", limits=True)
        args = Maintainer(tenant, actor), UUID(path.split("/")[-2]), UUID(body["proposal_ref"])
        receipt = leave.confirm_impact(*args)
        assert leave.confirm_impact(*args) == receipt
        if not overridden:
            continue
        for seq in (2, 3):
            db.execute("""
                INSERT INTO decision_events (tenant_id,event_id,decision_id,sequence,schema_version,
                    actor_id,policy_id,revision_id,policy_version,event_time,recorded_time,
                    action_kind,outcome_ref,outcome_class)
                SELECT tenant_id,gen_random_uuid(),decision_id,%s,schema_version,actor_id,
                    policy_id,revision_id,policy_version,event_time,clock_timestamp(),
                    'outcome_recorded',gen_random_uuid(),'override' FROM decision_events WHERE event_id=%s
            """, (seq, receipt))
    db.execute("UPDATE decision_outbox SET attempts=5")
    first = db.execute("SELECT min(recorded_time) FROM decision_events").fetchone()[0]
    assert client.get(url, params={"as_of": first.isoformat()}).json()["override_rate"] == 0
    for headers, total, overridden in [({}, 3, 1), (CREATOR, 4, 2)]:
        response = client.get(url, headers=headers)
        assert response.headers["cache-control"] == "no-store"
        report = response.json()
        assert (report["decisions"], report["overrides"]) == (total, overridden)
        assert report["override_rate"] == pytest.approx(overridden / total)


def test_decision_release_gate(client, decision_catalog, projection_stores, monkeypatch):
    """Bridge Chrome requests to FastAPI without replacing any leave API responses."""
    import os
    from pathlib import Path
    from urllib.parse import urlsplit

    if not os.getenv("RISK_TEST_CHROME"):
        pytest.skip("Requires local Chrome")
    from playwright.sync_api import expect, sync_playwright
    from backend.ingestion import store
    from backend.ingestion.auth import Reviewer
    from backend.workers.decision_projections import deliver, lag_seconds, rebuild

    db, _ = decision_catalog
    engine = store._engine()
    graph, vectors = projection_stores
    tenant = "workspace"
    context = uuid4()
    monkeypatch.setattr(store.settings, "DECISION_RISK_ENABLED", False)
    monkeypatch.setattr(store.settings, "DECISION_RISK_MAX_LAG_SECONDS", 300)
    path, body = seed(db, context=context)
    client.post(path, json=body).raise_for_status()
    refs = dict(incident_ref=str(uuid4()), evidence_ref=str(uuid4()))
    for seq, kind in enumerate(("proposed", "confirmed", "disputed"), 1):
        act(client, path, body, seq, kind, seq == 2, **refs).raise_for_status()
    for target in projection_stores:
        assert deliver(engine, tenant, target)

    decision = db.execute("SELECT decision_id FROM decision_events WHERE sequence=1").fetchone()[0]
    actor = Reviewer(tenant, ACTOR, True, False)

    def projected():
        with engine.connect() as conn:
            return graph.evidence(conn, actor, decision), vectors.search(conn, actor, "leave")

    pending, _ = seed(db, context=context, impact="financial")
    revision = pending.split("/")[-2]
    monkeypatch.setattr(store.settings, "DECISION_RISK_ENABLED", True)
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    responses = []

    def bridge(route):
        request = route.request
        url = urlsplit(request.url)
        response = client.request(request.method, url.path, content=request.post_data,
                                  headers={"Content-Type": "application/json"})
        if url.path == PATH + "/lifecycle":
            responses.append(next(r for r in response.json() if r["revision_id"] == revision))
        route.fulfill(status=response.status_code, content_type="application/json", body=response.content)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ["RISK_TEST_CHROME"])
        page = browser.new_page()
        page.route("https://review.test/*", lambda route: route.fulfill(
            path=frontend / route.request.url.split("/")[-1]))
        page.route("**/api/**", bridge)
        card = page.locator("article").filter(has_text=revision)

        def check(stage, expected):
            page.goto("https://review.test/leave-reviews.html")
            expect(card).to_be_visible()
            risk = responses[-1]["risk"]
            assert risk["state"] == expected
            expect(card.locator(".risk")).to_have_attribute("data-risk", expected)
            expect(card.locator("textarea")).to_have_count(int(expected == "active"))
            print(stage, expected, "graph", risk["graph_lag"], "vector", risk["vector_lag"],
                  "threshold", risk["threshold"])
            return risk

        initial = check("caught-up", "active")
        expect(card).to_contain_text("Disputed incident")
        assert initial["graph_lag"] == initial["vector_lag"] == 0
        # Both consumers are stopped. The authoritative revocation commits first.
        act(client, path, body, 4, "revoked", True, **refs).raise_for_status()
        delayed = check("paused", "active")
        assert delayed["graph_lag"] > 0 and delayed["vector_lag"] > 0
        assert delayed["cases"][0]["outcomes"][0]["state"] == "disputed"
        monkeypatch.setattr(store.settings, "DECISION_RISK_MAX_LAG_SECONDS", 0)
        assert deliver(engine, tenant, vectors)
        partial = check("vector-only", "advisory")
        assert partial["graph_lag"] > 0 and partial["vector_lag"] == 0
        monkeypatch.setattr(store.settings, "DECISION_RISK_MAX_LAG_SECONDS", 300)
        assert deliver(engine, tenant, graph)
        recovered = check("recovered", "no-match")
        assert not recovered["cases"]
        edges, hits = projected()
        assert edges and all(e["applied"] == 5 and e["kind"] != "CAUSED_OUTCOME" for e in edges)
        assert [(hit["decision"], hit["sequence"]) for hit in hits] == [(str(decision), 5)]
        before = counts(db)
        for target in projection_stores:
            rebuild(engine, tenant, target)
            assert not deliver(engine, tenant, target)
            assert lag_seconds(engine, tenant, target.name) == 0
        replayed = check("replayed", "no-match")
        assert replayed["cases"] == recovered["cases"] and counts(db) == before
        assert projected() == (edges, hits)

        db.execute("""CREATE FUNCTION fail_gate() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'synthetic outbox failure'; END; $$""")
        db.execute("CREATE TRIGGER fail_gate AFTER INSERT ON decision_outbox "
                   "FOR EACH ROW EXECUTE FUNCTION fail_gate()")
        with page.expect_response("**/confirm") as failed:
            card.get_by_text("Confirm assessment").click()
        assert failed.value.status == 503
        expect(card).to_contain_text("Could not verify the action")
        assert counts(db) == before
        db.execute("DROP TRIGGER fail_gate ON decision_outbox")
        with page.expect_response("**/confirm") as retry:
            card.get_by_text("Confirm assessment").click()
        assert retry.value.status == 200
        expect(card).to_contain_text("At assessment")
        assert counts(db) == tuple(n + 1 for n in before)
        browser.close()

    monkeypatch.setattr(store.settings, "DECISION_RISK_ENABLED", False)
    rollback, command = seed(db, context=context, impact="financial")
    assert "risk" not in client.get(PATH).json()[0]
    assert all(r["risk"] is None for r in client.get(PATH + "/lifecycle").json() if not r["sequence"])
    client.post(rollback, json=command).raise_for_status()
    assert act(client, rollback, command, 1, "published").status_code == 403
    act(client, rollback, command, 1, "approved", True).raise_for_status()
    act(client, rollback, command, 2, "published").raise_for_status()
    assert counts(db) == (3, 9, 9)
    assert db.execute("SELECT risk_snapshot FROM decision_events WHERE proposal_ref=%s",
                      (command["proposal_ref"],)).fetchone() == (None,)
