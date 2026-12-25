"""Internal leave amendment events. Producers supply authenticated, authorized IDs."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, RootModel, model_validator


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)


class PolicyRevision(_Contract):
    policy_id: UUID
    revision_id: UUID
    policy_version: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class ImpactConfirmed(_Contract):
    kind: Literal["impact_confirmed"]
    trigger: Literal["leave_amendment"]
    context_refs: tuple[UUID, ...] = Field(min_length=1)
    proposal_ref: UUID
    resolution: Literal["confirmed"]


class OutcomeRecorded(_Contract):
    kind: Literal["outcome_recorded"]
    outcome_ref: UUID


class DecisionEvent(_Contract):
    schema_version: Literal["decision.v1"]
    tenant_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
    actor_id: UUID
    revision: PolicyRevision
    decision_id: UUID
    event_id: UUID
    sequence: int = Field(gt=0)
    event_time: AwareDatetime
    recorded_time: AwareDatetime
    action: ImpactConfirmed | OutcomeRecorded = Field(discriminator="kind")


class DecisionTrace(RootModel[tuple[DecisionEvent, ...]]):
    """Validate a complete ordered history, never a partial delivery batch."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)
    root: tuple[DecisionEvent, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_history(self):
        first = self.root[0]
        if not isinstance(first.action, ImpactConfirmed):
            raise ValueError("a leave decision starts with an impact confirmation")
        seen = set()
        for position, event in enumerate(self.root, start=1):
            if event.tenant_id != first.tenant_id or event.decision_id != first.decision_id:
                raise ValueError("events must belong to one tenant and decision")
            if event.revision != first.revision:
                raise ValueError("a decision must refer to one exact policy revision")
            if event.event_id in seen or event.sequence != position:
                raise ValueError("events require distinct IDs and consecutive sequence numbers")
            if position > 1 and isinstance(event.action, ImpactConfirmed):
                raise ValueError("a decision cannot be confirmed twice")
            seen.add(event.event_id)
        return self
