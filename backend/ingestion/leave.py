"""Assigned leave impact reviews in the same PostgreSQL catalog as decision history."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import text

from backend.core.decision_events import DecisionEvent
from backend.ingestion import store
from backend.ingestion.auth import Maintainer


class StaleAmendment(Exception):
    pass


def pending_reviews(reviewer: Maintainer) -> list[dict]:
    with store._engine().connect() as db:
        rows = db.execute(text("""
            SELECT revision_id, policy_version, amendment_summary, impact_assessment, proposal_ref
            FROM leave_amendments
            WHERE tenant_id = :tenant_id AND maintainer_id = :actor_id
              AND is_current AND confirmed_event_id IS NULL
            ORDER BY revision_id
        """), reviewer._asdict())
        return [dict(row) for row in rows.mappings()]


def confirm_impact(reviewer: Maintainer, revision_id: UUID, proposal_ref: UUID) -> UUID | None:
    scope = {**reviewer._asdict(), "revision_id": revision_id}
    with store._engine().begin() as db:
        # Concurrent retries must observe the receipt committed by the first writer.
        row = db.execute(text("""
            SELECT policy_id, policy_version, context_refs, proposal_ref, is_current, confirmed_event_id
            FROM leave_amendments
            WHERE tenant_id = :tenant_id AND maintainer_id = :actor_id AND revision_id = :revision_id
            FOR UPDATE
        """), scope).mappings().one_or_none()
        if row is None:
            return None
        if not row["is_current"] or row["proposal_ref"] != proposal_ref:
            raise StaleAmendment
        if row["confirmed_event_id"] is not None:
            return row["confirmed_event_id"]

        now = datetime.now(timezone.utc)
        event = DecisionEvent(
            schema_version="decision.v1", tenant_id=reviewer.tenant_id, actor_id=reviewer.actor_id,
            decision_id=uuid4(), event_id=uuid4(), sequence=1, event_time=now, recorded_time=now,
            revision={"policy_id": row["policy_id"], "revision_id": revision_id,
                      "policy_version": row["policy_version"]},
            action={"kind": "impact_confirmed", "trigger": "leave_amendment",
                    "context_refs": tuple(row["context_refs"]), "proposal_ref": row["proposal_ref"],
                    "resolution": "confirmed"},
        )
        db.execute(text("""
            INSERT INTO decision_events (
                tenant_id, event_id, decision_id, sequence, schema_version, actor_id, policy_id,
                revision_id, policy_version, event_time, recorded_time, action_kind, context_refs, proposal_ref
            ) VALUES (
                :tenant_id, :event_id, :decision_id, :sequence, :schema_version, :actor_id, :policy_id,
                :revision_id, :policy_version, :event_time, :recorded_time, :kind, :context_refs, :proposal_ref
            )
        """), {
            **event.model_dump(exclude={"revision", "action"}), **event.revision.model_dump(),
            "kind": event.action.kind, "context_refs": list(event.action.context_refs),
            "proposal_ref": event.action.proposal_ref,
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
