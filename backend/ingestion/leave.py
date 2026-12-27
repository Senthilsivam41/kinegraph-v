"""Assigned leave impact reviews in the same PostgreSQL catalog as decision history."""

import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import text

from backend.core.decision_events import DecisionEvent
from backend.ingestion import risk, store
from backend.ingestion.auth import Maintainer, Reviewer


class ReassessmentRequired(Exception):
    pass


class StaleAmendment(Exception):
    pass


def pending_reviews(reviewer: Maintainer) -> list[dict]:
    with store._engine().begin() as db:
        rows = db.execute(text("""
            SELECT revision_id, policy_version, amendment_summary, impact_assessment, proposal_ref, context_refs, policy_id, impact
            FROM available_leave_amendments
            WHERE tenant_id = :tenant_id AND maintainer_id = :actor_id
              AND is_current AND confirmed_event_id IS NULL
            ORDER BY revision_id
        """), reviewer._asdict())
        result = []
        for row in rows.mappings():
            item = {k: row[k] for k in ("revision_id", "policy_version", "amendment_summary",
                                        "impact_assessment", "proposal_ref")}
            if store.settings.DECISION_RISK_ENABLED:
                item["risk"] = risk.prepare(db, reviewer, row)
            result.append(item)
        return result


def confirm_impact(reviewer: Maintainer, revision_id: UUID, proposal_ref: UUID, evidence_ref: UUID | None = None,
                   review_id: UUID | None = None, reason: str | None = None) -> UUID | None:
    reason = (reason or "").strip() or None
    scope = {**reviewer._asdict(), "revision_id": revision_id}
    with store._engine().begin() as db:
        # Concurrent retries must observe the receipt committed by the first writer.
        row = db.execute(text("""
            SELECT impact, within_limits, policy_id, policy_version, context_refs, proposal_ref, is_current, confirmed_event_id
            FROM available_leave_amendments
            WHERE tenant_id = :tenant_id AND maintainer_id = :actor_id AND revision_id = :revision_id
            FOR UPDATE
        """), scope).mappings().one_or_none()
        if row is None:
            return None
        if not row["is_current"] or row["proposal_ref"] != proposal_ref:
            raise StaleAmendment
        if row["confirmed_event_id"] is not None:
            previous = db.execute(text("""
                SELECT evidence_ref,reassessment_reason,risk_snapshot FROM decision_events WHERE tenant_id=:tenant_id AND event_id=:event_id
            """), {**scope, "event_id": row["confirmed_event_id"]}).one()
            if (previous.evidence_ref != evidence_ref or previous.reassessment_reason != reason
                    or (previous.risk_snapshot or {}).get("review_id") != (str(review_id) if review_id else None)):
                raise StaleAmendment
            return row["confirmed_event_id"]

        snapshot = None
        if store.settings.DECISION_RISK_ENABLED:
            snapshot = db.execute(text("""
                DELETE FROM pending_risk_reviews WHERE tenant_id=:tenant_id AND revision_id=:revision_id
                    AND actor_id=:actor_id AND review_id=:review RETURNING snapshot
            """), {**scope, "review": review_id}).scalar_one_or_none()
            if snapshot is None:
                raise StaleAmendment
            snapshot["review_id"] = str(review_id)
            if snapshot["state"] == "active" and not evidence_ref and not reason:
                raise ReassessmentRequired
        elif review_id:
            raise StaleAmendment

        now = datetime.now(timezone.utc)
        event = DecisionEvent(
            schema_version="decision.v1", tenant_id=reviewer.tenant_id, actor_id=reviewer.actor_id,
            decision_id=uuid4(), event_id=uuid4(), sequence=1, event_time=now, recorded_time=now,
            revision={"policy_id": row["policy_id"], "revision_id": revision_id,
                      "policy_version": row["policy_version"]},
            action={"kind": "impact_disputed" if evidence_ref else "impact_confirmed", "trigger": "leave_amendment",
                    "context_refs": tuple(row["context_refs"]), "proposal_ref": row["proposal_ref"],
                    "resolution": "disputed" if evidence_ref else "confirmed",
                    **({"evidence_ref": evidence_ref} if evidence_ref else {})},
        )
        db.execute(text("""
            INSERT INTO decision_events (
                tenant_id, event_id, decision_id, sequence, schema_version, actor_id, policy_id,
                revision_id, policy_version, event_time, recorded_time, action_kind, context_refs, proposal_ref, impact, escalated, evidence_ref, risk_snapshot, reassessment_reason
            ) VALUES (
                :tenant_id, :event_id, :decision_id, :sequence, :schema_version, :actor_id, :policy_id,
                :revision_id, :policy_version, :event_time, :recorded_time, :kind, :context_refs, :proposal_ref, :impact, :escalated, :evidence_ref, CAST(:snapshot AS jsonb), :reason
            )
        """), {
            **event.model_dump(exclude={"revision", "action"}), **event.revision.model_dump(),
            "snapshot": json.dumps(snapshot) if snapshot else None, "reason": reason,
            "kind": event.action.kind, "context_refs": list(event.action.context_refs),
            "proposal_ref": event.action.proposal_ref, "impact": row["impact"], "evidence_ref": evidence_ref,
            "escalated": bool(evidence_ref or row["impact"] != "nonfinancial" or not row["within_limits"]),
        })
        receipt = {**scope, "event_id": event.event_id}
        db.execute(text("""
            UPDATE leave_amendments SET confirmed_event_id = :event_id
            WHERE tenant_id = :tenant_id AND maintainer_id = :actor_id AND revision_id = :revision_id
            RETURNING confirmed_event_id
        """), receipt).scalar_one()
        db.execute(text("""
            INSERT INTO decision_outbox (tenant_id, event_id) VALUES (:tenant_id, :event_id)
            RETURNING event_id
        """), receipt).scalar_one()
        return event.event_id


def replay(history):
    """Fold an ordered history or prefix. Disputes retain the confirmed link."""
    status = "pending"
    links = {}
    for event in history:
        kind = event["action_kind"]
        if kind in ("impact_confirmed", "impact_disputed"):
            status = "escalated" if event["escalated"] is not False else "eligible"
        elif kind in ("approved", "rejected", "published"):
            status = kind
        elif event["incident_ref"]:
            links[event["incident_ref"]] = "confirmed" if kind == "retained" else kind
    return status, links


def projection_eligible(history, links):
    """Only explicit signals qualify. Missing legacy classification is not an escalation."""
    return any(
        e["action_kind"] in ("impact_disputed", "approved", "rejected")
        or e["escalated"] is True
        or (e["action_kind"] == "outcome_recorded" and e["outcome_class"] is not None)
        for e in history
    ) or any(state in ("confirmed", "disputed") for state in links.values())


def _reviews(db, actor, revision_id=None):
    # Lock only the amendment, then read the latest committed history after waiting.
    sql = """SELECT * FROM available_leave_amendments WHERE tenant_id=:tenant_id
             AND (:creator OR maintainer_id=:actor_id)"""
    if revision_id:
        sql += " AND revision_id=:revision_id FOR UPDATE"
    else:
        sql += " AND (is_current OR confirmed_event_id IS NOT NULL) ORDER BY revision_id"
    rows = db.execute(text(sql), {**actor._asdict(), "revision_id": revision_id}).mappings().all()
    for row in rows:
        history = db.execute(text("""
            SELECT e.* FROM decision_events first_event JOIN decision_events e USING (tenant_id, decision_id)
            WHERE first_event.tenant_id=:tenant AND first_event.event_id=:first
            ORDER BY e.sequence
        """), {"tenant": actor.tenant_id, "first": row["confirmed_event_id"]}).mappings().all()
        yield row, history


def _actions(actor, row, history):
    status, links = replay(history)
    assigned = actor.maintainer and row["maintainer_id"] == actor.actor_id
    actions = []
    if row["is_current"]:
        if status == "pending" and assigned:
            actions.extend(["confirm", "challenge"])
        if status == "escalated" and actor.creator:
            actions.extend(["approved", "rejected"])
        if status in ("eligible", "approved") and assigned:
            actions.append("published")
    if history and assigned:
        actions.append("proposed")
    incidents = []
    for ref, state in links.items():
        choices = []
        if state == "proposed" and actor.creator:
            choices = ["confirmed", "declined"]
        if state == "confirmed":
            choices = ["disputed"]
        if state == "disputed" and actor.creator:
            choices = ["retained", "revoked"]
        incidents.append(dict(incident_ref=ref, state=state, actions=choices,
                              active=state in ("confirmed", "disputed")))
    return dict(status=status, actions=actions, incidents=incidents,
                projection_eligible=projection_eligible(history, links))


def reviews(actor: Reviewer):
    with store._engine().begin() as db:
        result = []
        for row, events in _reviews(db, actor):
            state = _actions(actor, row, events)
            if not events and not state["actions"]:
                continue
            snapshot = risk.recorded(db, actor, events[0]) if events else risk.prepare(db, actor, row)
            result.append({
                "risk": snapshot, "reassessment_reason": events[0]["reassessment_reason"] if events else None,
                **{key: row[key] for key in ("revision_id", "proposal_ref", "policy_version", "impact",
                    "within_limits", "amendment_summary", "impact_assessment", "context_refs", "is_current")},
                **state, "sequence": len(events),
                "history": [{k: e[k] for k in ("action_kind", "actor_id", "recorded_time", "incident_ref",
                                               "evidence_ref", "impact", "escalated", "outcome_class")} for e in events],
            })
        return result


def transition(actor, revision_id, proposal_ref, sequence, action):
    with store._engine().begin() as db:
        found = next(_reviews(db, actor, revision_id), None)
        if not found:
            return None
        row, history = found
        if row["proposal_ref"] != proposal_ref or not history:
            raise StaleAmendment
        values = action.model_dump()
        ref = values.get("incident_ref")
        evidence = values.get("evidence_ref")
        if sequence < len(history):
            previous = history[sequence]
            if (previous["actor_id"], previous["action_kind"], previous["incident_ref"], previous["evidence_ref"]) == (
                    actor.actor_id, action.kind, ref, evidence):
                return previous["event_id"]
            raise StaleAmendment
        if not row["is_current"] and action.kind in ("approved", "rejected", "published"):
            raise StaleAmendment
        if sequence != len(history):
            raise StaleAmendment
        state = _actions(actor, row, history)
        link = next((i for i in state["incidents"] if i["incident_ref"] == ref), None)
        allowed = link["actions"] if link else state["actions"]
        if action.kind not in allowed:
            raise PermissionError
        event_id = uuid4()
        db.execute(text("""
            INSERT INTO decision_events (tenant_id, event_id, decision_id, sequence, schema_version,
                actor_id, policy_id, revision_id, policy_version, event_time, recorded_time, action_kind,
                incident_ref, evidence_ref)
            VALUES (:tenant_id, :event_id, :decision_id, :sequence, 'decision.v1', :actor_id,
                :policy_id, :revision_id, :policy_version, statement_timestamp(), statement_timestamp(),
                :kind, :incident, :evidence)
            RETURNING event_id
        """), {**row, "decision_id": history[0]["decision_id"], "event_id": event_id,
               "actor_id": actor.actor_id, "sequence": sequence + 1, "kind": action.kind,
               "incident": ref, "evidence": evidence}).scalar_one()
        db.execute(text("""INSERT INTO decision_outbox (tenant_id,event_id) VALUES (:tenant,:event)
                          RETURNING event_id"""), {"tenant": actor.tenant_id, "event": event_id}).scalar_one()
        return event_id
