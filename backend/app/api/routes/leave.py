"""Confirm an assigned assessment without granting approval or publication."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError

from backend.ingestion import leave
from backend.ingestion.auth import Maintainer, Reviewer, require_maintainer, require_reviewer
from backend.core.decision_events import IncidentAction, PolicyAction

router = APIRouter()


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_ref: UUID


class Assessment(Confirmation):
    evidence_ref: UUID | None = None


class IncidentRequest(IncidentAction):
    model_config = ConfigDict(strict=False)


class Transition(Confirmation):
    sequence: int = Field(strict=True, ge=1)
    action: IncidentRequest | PolicyAction = Field(discriminator="kind")


@router.get("/lifecycle")
def lifecycle(response: Response, reviewer: Reviewer = Depends(require_reviewer)):
    response.headers["Cache-Control"] = "no-store"
    try:
        return leave.reviews(reviewer)
    except (RuntimeError, SQLAlchemyError) as exc:
        raise HTTPException(503, "Reviews unavailable") from exc


@router.post("/{revision_id}/actions")
def act(revision_id: UUID, command: Transition, reviewer: Reviewer = Depends(require_reviewer)):
    try:
        event = leave.transition(reviewer, revision_id, command.proposal_ref, command.sequence, command.action)
    except PermissionError as exc:
        raise HTTPException(403, "Action not permitted for this review") from exc
    except leave.StaleAmendment as exc:
        raise HTTPException(409, "Refresh the review") from exc
    except (RuntimeError, SQLAlchemyError) as exc:
        raise HTTPException(503, "Retry the same action") from exc
    if not event:
        raise HTTPException(404, "Review not found")
    return {"event_id": event}


@router.get("")
def pending_reviews(response: Response, reviewer: Maintainer = Depends(require_maintainer)):
    response.headers["Cache-Control"] = "no-store"
    try:
        return leave.pending_reviews(reviewer)
    except (RuntimeError, SQLAlchemyError) as exc:
        raise HTTPException(503, "Leave reviews are unavailable") from exc


@router.post("/{revision_id}/confirm")
def confirm_impact(revision_id: UUID, confirmation: Assessment, request: Request,
                   reviewer: Maintainer = Depends(require_maintainer)):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send the confirmation as JSON")
    try:
        event_id = leave.confirm_impact(reviewer, revision_id, confirmation.proposal_ref, confirmation.evidence_ref)
    except leave.StaleAmendment as exc:
        raise HTTPException(409, "This assessment has changed. Refresh your reviews.") from exc
    except (RuntimeError, SQLAlchemyError) as exc:
        raise HTTPException(503, "Could not confirm the assessment. Retry the same review.") from exc
    if event_id is None:
        raise HTTPException(404, "Review not found")
    return {"event_id": event_id}
