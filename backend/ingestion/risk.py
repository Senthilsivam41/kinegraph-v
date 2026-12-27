"""Historical advice for an assigned assessment. No approval decisions live here."""
import json
import logging
import os
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import text

from backend.ingestion import store
from backend.ingestion.auth import Reviewer

logger = logging.getLogger(__name__)


def warning_state(graph, vector, threshold):
    known = [lag for lag in (graph, vector) if lag is not None]
    return "active" if known and max(known) <= threshold else "advisory"


def match(row, decision, edges):
    policy = next((e for e in edges if e["kind"] == "APPLIED_POLICY"), None)
    if not policy or policy["revision"] == str(row["revision_id"]):
        return None
    current = {str(ref) for ref in row["context_refs"]}
    shared = sorted({e["ref"] for e in edges if e["kind"] == "USED_CONTEXT"
                     and e["sequence"] == 1 and not e["state"] and e["ref"] in current})
    constraint = policy["ref"] == str(row["policy_id"]) and policy["state"] == row["policy_version"]
    if not shared and not constraint:
        return None
    adverse = [e for e in edges if
               (e["kind"] == "CAUSED_OUTCOME" and e["state"] in ("confirmed", "disputed"))
               or (e["kind"] == "RECORDED_OUTCOME" and e["state"] == "risk")]
    if not adverse and policy["status"] != "rejected":
        return None
    return dict(decision=decision, sequence=policy["applied"], policy_version=policy["state"],
                reason="Shared dependency" if shared else "Same policy and version",
                relationship_refs=shared or [policy["ref"]], resolution=policy["status"],
                outcomes=[{"state": e["state"], "ref": e["ref"]} for e in adverse])


def candidates(db, actor, row):
    from backend.services.chroma_service import ChromaService
    from backend.services.decision_stores import DecisionGraph, DecisionVectors

    service = ChromaService()
    try:
        vectors = DecisionVectors(service.client, service.embeddings.embed_query)
        query = "Leave amendment " + row["impact"] + " impact_confirmed"
        hits = vectors.search(db, actor, query)
        graph = DecisionGraph(os.environ["DECISION_NEO4J_URI"], os.environ["DECISION_NEO4J_USER"],
                              os.environ["DECISION_NEO4J_PASSWORD"], read_only=True)
        try:
            matches = []
            for hit in hits:
                edges = graph.evidence(db, actor, UUID(hit["decision"]))
                case = match(row, hit["decision"], edges)
                if case:
                    matches.append(case)
            return matches
        finally:
            graph.driver.close()
    finally:
        service.close()


def prepare(db, actor, row):
    from backend.workers.decision_projections import lag_seconds

    if not store.settings.DECISION_RISK_ENABLED:
        return None
    reviewer = Reviewer(actor.tenant_id, actor.actor_id, True, False)
    threshold = store.settings.DECISION_RISK_MAX_LAG_SECONDS
    try:
        cases = candidates(db, reviewer, row)
    except Exception as exc:
        logger.warning("Historical risk check unavailable (%s)", type(exc).__name__)
        cases, state = [], "unavailable"
    else:
        state = "no-match"
    graph, vector = (lag_seconds(db, actor.tenant_id, name) for name in ("graph", "vector"))
    if cases:
        state = warning_state(graph, vector, threshold)
    snapshot = dict(state=state, cases=cases, graph_lag=graph, vector_lag=vector, threshold=threshold,
                    checked_at=datetime.now(timezone.utc).isoformat())
    review_id = uuid4()
    db.execute(text("""
        INSERT INTO pending_risk_reviews VALUES (:tenant,:revision,:actor,:id,CAST(:snapshot AS jsonb))
        ON CONFLICT (tenant_id,revision_id,actor_id) DO UPDATE
        SET review_id=excluded.review_id,snapshot=excluded.snapshot
    """), dict(tenant=actor.tenant_id, revision=row["revision_id"], actor=actor.actor_id,
               id=review_id, snapshot=json.dumps(snapshot)))
    return dict(snapshot, review_id=review_id)


def evidence(actor, decision, document=None):
    from backend.services.decision_stores import authorized

    with store._engine().connect() as db:
        if not authorized(db, actor, decision):
            return None
        docs = db.execute(text("""
            SELECT doc_id,file_name,content_sha256,source_key FROM ingest_documents d
            WHERE owner_sub=:tenant AND state='done' AND expires_at>now()
              AND source_key='uploads/' || doc_id::text
              AND EXISTS (SELECT 1 FROM decision_events e WHERE e.tenant_id=:tenant
                  AND e.decision_id=:decision AND (d.doc_id=ANY(e.context_refs) OR d.doc_id=e.evidence_ref))
        """), dict(tenant=actor.tenant_id, decision=decision)).mappings().all()
        if document is not None:
            return next((d for d in docs if d["doc_id"] == document), None)
        history = db.execute(text("""
            SELECT sequence,action_kind,recorded_time,policy_version,context_refs,evidence_ref,
                   incident_ref,outcome_ref,outcome_class
            FROM decision_events WHERE tenant_id=:tenant AND decision_id=:decision ORDER BY sequence
        """), dict(tenant=actor.tenant_id, decision=decision)).mappings().all()
        return dict(history=[dict(e) for e in history],
                    documents=[dict(id=d["doc_id"], name=d["file_name"]) for d in docs])


def recorded(db, actor, event):
    from backend.services.decision_stores import authorized

    snapshot = event["risk_snapshot"]
    if not snapshot:
        return None
    cases = [case for case in snapshot["cases"] if authorized(db, actor, UUID(case["decision"]))]
    return dict(snapshot, cases=cases, redacted=len(cases) != len(snapshot["cases"]))
