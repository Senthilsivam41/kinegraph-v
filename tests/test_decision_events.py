import json
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.core.decision_events import DecisionEvent, DecisionTrace


@pytest.fixture
def events():
    # A Maintainer confirms a leave amendment. A payroll incident is reported later.
    confirmation = {
        "schema_version": "decision.v1",
        "tenant_id": "workspace",
        "actor_id": str(uuid4()),
        "revision": {
            "policy_id": str(uuid4()),
            "revision_id": str(uuid4()),
            "policy_version": "v2.3",
        },
        "decision_id": str(uuid4()),
        "event_id": str(uuid4()),
        "sequence": 1,
        "event_time": "2026-01-10T08:00:00Z",
        "recorded_time": "2026-01-10T08:00:02Z",
        "action": {
            "kind": "impact_confirmed",
            "trigger": "leave_amendment",
            "context_refs": [str(uuid4()), str(uuid4())],
            "proposal_ref": str(uuid4()),
            "resolution": "confirmed",
        },
    }
    outcome = {
        **confirmation,
        "event_id": str(uuid4()),
        "actor_id": str(uuid4()),
        "sequence": 2,
        "event_time": "2026-01-24T10:00:00Z",
        "recorded_time": "2026-01-25T09:00:00Z",
        "action": {"kind": "outcome_recorded", "outcome_ref": str(uuid4())},
    }
    return [confirmation, outcome]


def test_leave_confirmation_and_later_outcome_round_trip(events):
    trace = DecisionTrace.model_validate_json(json.dumps(events))
    assert json.loads(trace.model_dump_json()) == events
    first, later = trace.root
    assert first.decision_id == later.decision_id
    assert first.event_id != later.event_id
    assert first.sequence < later.sequence
    assert later.event_time < later.recorded_time
    for event in trace.root:
        assert DecisionEvent.model_validate_json(event.model_dump_json()) == event


@pytest.mark.parametrize("field", ["tenant_id", "actor_id", "revision", "decision_id", "event_id"])
def test_missing_identity_is_rejected(events, field):
    del events[0][field]
    with pytest.raises(ValidationError):
        DecisionEvent.model_validate_json(json.dumps(events[0]))


@pytest.mark.parametrize("field,value", [
    ("tenant_id", " "),
    ("actor_id", "maintainer@example.org"),
    ("schema_version", "decision.v2"),
    ("sequence", True),
    ("sequence", 0),
    ("event_time", "2026-01-10T08:00:00"),
    ("recorded_time", "2026-01-10T08:00:00"),
    ("prompt", "private prompt"),
    ("revision.revision_id", None),
    ("revision.policy_version", ""),
    ("revision.document", "private document"),
    ("action.context_refs", []),
    ("action.context_refs", ["private text"]),
    ("action.proposal_ref", {"body": "private proposal"}),
    ("action.tool_output", "private output"),
    ("action.outcome_ref", str(uuid4())),
])
def test_reject_invalid_fields_and_inline_payloads(events, field, value):
    target = events[0]
    if "." in field:
        section, field = field.split(".")
        target = target[section]
    target[field] = value
    with pytest.raises(ValidationError):
        DecisionEvent.model_validate_json(json.dumps(events[0]))


@pytest.mark.parametrize("change", [
    {"tenant_id": "other"},
    {"decision_id": str(uuid4())},
    {"sequence": 1},
    {"sequence": 3},
])
def test_trace_rejects_mixed_scope_and_bad_order(events, change):
    events[1].update(change)
    with pytest.raises(ValidationError):
        DecisionTrace.model_validate_json(json.dumps(events))


@pytest.mark.parametrize("field", ["revision_id", "policy_id", "policy_version"])
def test_trace_requires_the_exact_confirmed_revision(events, field):
    events[1]["revision"] = {**events[0]["revision"], field: str(uuid4())}
    with pytest.raises(ValidationError):
        DecisionTrace.model_validate_json(json.dumps(events))


@pytest.mark.parametrize("field", ["event_id", "action"])
def test_trace_rejects_duplicate_id_or_second_confirmation(events, field):
    events[1][field] = events[0][field]
    with pytest.raises(ValidationError):
        DecisionTrace.model_validate_json(json.dumps(events))


def test_trace_requires_confirmation_before_outcomes(events):
    DecisionTrace.model_validate_json(json.dumps(events[:1]))
    events[0]["action"] = events[1]["action"]
    with pytest.raises(ValidationError):
        DecisionTrace.model_validate_json(json.dumps(events))
    with pytest.raises(ValidationError):
        DecisionTrace.model_validate_json("[]")


def test_outcome_is_reference_only(events):
    events[1]["action"]["outcome_ref"] = {"incident": "private report"}
    with pytest.raises(ValidationError):
        DecisionTrace.model_validate_json(json.dumps(events))


def test_wire_schema_is_versioned_and_closed():
    schema = DecisionEvent.model_json_schema()
    assert schema["properties"]["schema_version"]["const"] == "decision.v1"
    for model in [schema, *schema["$defs"].values()]:
        assert model["additionalProperties"] is False


@pytest.mark.parametrize("kind,escalated,eligible", [
    ("impact_confirmed", None, False),
    ("impact_confirmed", True, True),
    ("impact_disputed", False, True),
    ("approved", None, True),
    ("rejected", None, True),
    ("published", None, False),
])
def test_projection_requires_positive_evidence(kind, escalated, eligible):
    from backend.ingestion.leave import projection_eligible

    event = {"action_kind": kind, "escalated": escalated}
    assert projection_eligible([event], {}) is eligible


def test_outcome_class_round_trip(events):
    events[1]["action"]["outcome_class"] = "exception"
    trace = DecisionTrace.model_validate_json(json.dumps(events))
    assert json.loads(trace.model_dump_json()) == events
    events[1]["action"]["outcome_class"] = "unreviewed"
    with pytest.raises(ValidationError):
        DecisionTrace.model_validate_json(json.dumps(events))
