"""Confirm an assigned assessment without granting approval or publication."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError

from backend.ingestion import leave
from backend.ingestion.auth import Maintainer, require_maintainer

router = APIRouter()


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_ref: UUID


@router.get("")
def pending_reviews(response: Response, reviewer: Maintainer = Depends(require_maintainer)):
    response.headers["Cache-Control"] = "no-store"
    try:
        return leave.pending_reviews(reviewer)
    except (RuntimeError, SQLAlchemyError) as exc:
        raise HTTPException(503, "Leave reviews are unavailable") from exc


@router.post("/{revision_id}/confirm")
def confirm_impact(revision_id: UUID, confirmation: Confirmation, request: Request,
                   reviewer: Maintainer = Depends(require_maintainer)):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send the confirmation as JSON")
    try:
        event_id = leave.confirm_impact(reviewer, revision_id, confirmation.proposal_ref)
    except leave.StaleAmendment as exc:
        raise HTTPException(409, "This assessment has changed. Refresh your reviews.") from exc
    except (RuntimeError, SQLAlchemyError) as exc:
        raise HTTPException(503, "Could not confirm the assessment. Retry the same review.") from exc
    if event_id is None:
        raise HTTPException(404, "Review not found")
    return {"event_id": event_id}
