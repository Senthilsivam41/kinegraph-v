from uuid import uuid4

import pytest

from backend.ingestion.risk import match, warning_state


@pytest.mark.parametrize("graph,vector,state", [
    (300, 1, "active"), (1, 300, "active"), (None, 300, "active"), (300, None, "active"),
    (301, 1, "advisory"), (1, 301, "advisory"), (301, None, "advisory"),
    (None, 301, "advisory"), (None, None, "advisory"),
])
def test_slowest_known_projection(graph, vector, state):
    assert warning_state(graph, vector, 300) == state
    assert warning_state(2, 1, 1) == "advisory"


def test_adverse_and_applicable_are_both_required():
    row = dict(policy_id=uuid4(), policy_version="2", revision_id=uuid4(), context_refs=[uuid4()])
    policy = dict(kind="APPLIED_POLICY", ref=str(row["policy_id"]), state="1",
                  revision=str(uuid4()), status="approved", applied=4)
    context = dict(kind="USED_CONTEXT", sequence=1, state="", ref=str(uuid4()))
    incident = dict(kind="CAUSED_OUTCOME", state="confirmed", ref=str(uuid4()))
    edges = [policy, context, incident]
    assert not match(row, "prior", edges)
    context["ref"] = str(row["context_refs"][0])
    assert match(row, "prior", edges)["reason"] == "Shared dependency"
    for state in ("proposed", "declined", "revoked"):
        incident["state"] = state
        assert not match(row, "prior", edges)
    incident.update(kind="RECORDED_OUTCOME", state="significant")
    assert not match(row, "prior", edges)
    incident["state"] = "risk"
    assert match(row, "prior", edges)
    policy.update(state="2", status="rejected")
    assert match(row, "prior", [policy])
