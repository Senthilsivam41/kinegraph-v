"""Read-only leave review reconstruction from the authoritative event log."""
from sqlalchemy import text

from backend.ingestion import risk, store
from backend.ingestion.leave import replay

# A late predecessor must not let a later sequence appear in a partial history.
_SCOPE = """
    WITH history AS (
        SELECT e.*, max(e.recorded_time) OVER (
            PARTITION BY e.tenant_id,e.decision_id ORDER BY e.sequence
        ) AS known_at
        FROM available_leave_amendments a
        JOIN decision_events first_event ON first_event.tenant_id=a.tenant_id
            AND first_event.event_id=a.confirmed_event_id AND first_event.sequence=1
            AND first_event.revision_id=a.revision_id
        JOIN decision_events e ON e.tenant_id=a.tenant_id AND e.decision_id=first_event.decision_id
        WHERE a.tenant_id=:tenant_id AND (:creator OR (:maintainer AND a.maintainer_id=:actor_id))
          AND (CAST(:revision AS uuid) IS NULL OR a.revision_id=CAST(:revision AS uuid))
    )
"""


def override_report(actor, as_of):
    with store._engine().connect() as db:
        total, overrides = db.execute(text(_SCOPE + """
            SELECT count(DISTINCT decision_id),
                   count(DISTINCT decision_id) FILTER (WHERE outcome_class='override')
            FROM history WHERE known_at <= :cutoff
        """), dict(actor._asdict(), revision=None, cutoff=as_of)).one()
    return dict(as_of=as_of, decisions=total, overrides=overrides,
                override_rate=overrides / total if total else None)


def review_at(actor, revision, as_of):
    with store._engine().connect() as db:
        events = db.execute(text(_SCOPE + """
            SELECT * FROM history WHERE known_at <= :cutoff ORDER BY sequence
        """), dict(actor._asdict(), revision=revision, cutoff=as_of)).mappings().all()
        if not events:
            return None
        first = events[0]
        snapshot = risk.recorded(db, actor, first)
    status, links = replay(events)
    if snapshot:
        lags = [snapshot[key] for key in ("graph_lag", "vector_lag") if snapshot[key] is not None]
        snapshot["freshness"] = ("unknown" if not lags else
                                 "stale" if max(lags) > snapshot["threshold"] else "fresh")
    fields = ("sequence", "event_id", "actor_id", "event_time", "recorded_time", "action_kind",
              "incident_ref", "evidence_ref", "outcome_ref", "outcome_class")
    assessment = {key: first[key] for key in (*fields, "policy_id", "policy_version", "context_refs",
                                              "proposal_ref", "impact", "escalated", "reassessment_reason")}
    return dict(as_of=as_of, revision_id=revision, decision_id=first["decision_id"],
                assessment=dict(assessment, risk=snapshot), status=status, incidents=links,
                later_events=[{key: e[key] for key in fields} for e in events[1:]])
