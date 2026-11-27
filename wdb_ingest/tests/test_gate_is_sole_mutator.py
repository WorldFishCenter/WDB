"""The gate is the only thing that moves a contribution — and every move is declared."""

import json

import pytest

from wdb_ingest import gate
from wdb_ingest.gate import GateError
from wdb_ingest.models import Provenance, Role, Submission
from wdb_ingest.models import WorkflowState as S


def test_every_system_transition_is_declared():
    """Every action the workflow and build orchestrator ask for must exist in a table."""
    declared = set(gate._BY_ACTION) | set(gate._BY_SYSTEM_ACTION)
    used = {
        "open_for_review", "approve", "resubmit", "curator_approve", "reject",
        "autodraft", "handoff", "build_built", "build_live", "curator_override",
    }
    assert used <= declared


def test_an_undeclared_move_is_refused():
    sub = _fresh()
    with pytest.raises(GateError):
        gate.apply(sub, "publish_immediately", actor="me")


def test_a_system_transition_refuses_a_role():
    sub = _fresh()
    with pytest.raises(GateError) as e:
        gate.apply(sub, "autodraft", role=Role.CONTRIBUTOR, actor="me")
    assert e.value.forbidden


def test_a_role_driven_transition_requires_a_role():
    sub = _at(S.DRAFTED)
    with pytest.raises(GateError) as e:
        gate.apply(sub, "open_for_review", actor="me")
    assert e.value.forbidden


def test_build_states_are_unreachable_without_the_declared_path():
    queued = _at(S.QUEUED)
    with pytest.raises(GateError):
        gate.apply(queued, "build_live", actor="build")

    built = gate.apply(queued, "build_built", actor="build")
    assert built.state is S.BUILT
    assert gate.apply(built, "build_live", actor="build").state is S.LIVE


def test_apply_appends_history_append_only():
    sub = _at(S.DRAFTED)
    before = len(sub.history)
    moved = gate.apply(sub, "open_for_review", role=Role.CONTRIBUTOR, actor="ana", note="n")
    assert moved.state is S.UNDER_REVIEW
    assert len(moved.history) == before + 1
    assert moved.history[-1].actor == "ana" and moved.history[-1].note == "n"
    assert moved.history[:before] == sub.history
    assert sub.state is S.DRAFTED


def test_the_contributor_still_cannot_reach_the_build_states():
    reachable = gate.contributor_reachable_states()
    assert not ({S.QUEUED, S.BUILT, S.LIVE} & reachable)


def test_a_read_only_poll_does_not_publish(workflow, ingest_config, to_pending):
    """A plain GET must never publish; only a curator's poll promotes."""
    sub = to_pending()
    workflow.act(sub.id, "curator_approve", Role.CURATOR)
    ingest_config.kb.graph_json.write_text(json.dumps({"nodes": [{"id": "a"}], "links": []}))
    workflow.start_build()
    ingest_config.kb.graph_json.write_text(
        json.dumps({"nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a", "target": "b"}]})
    )

    assert workflow.poll_build()["status"] == "AWAITING_BUILD"
    assert workflow.get(sub.id).state is S.QUEUED

    assert workflow.poll_build(promote=True)["status"] == "DONE"
    assert workflow.get(sub.id).state is S.LIVE


def test_reset_requires_the_curator(client):
    assert client.post("/reset", headers={"X-WDB-Role": "contributor", "X-WDB-User": "ana"}).status_code == 403
    assert client.post("/reset", headers={"X-WDB-Role": "curator", "X-WDB-User": "lore"}).status_code == 200


def _fresh() -> Submission:
    return Submission(
        id="sub_test",
        filename="x.csv",
        format="tabular",
        sizeLabel="1 KB",
        initiative="peskas",
        targetPlacement="peskas/x.csv",
        state=S.SUBMITTED,
        provenance=Provenance(
            contributor="ana",
            author="ana",
            captured_at="2026-01-01T00:00:00Z",
            source_url="",
        ),
        history=[],
    )


def _at(state: S) -> Submission:
    return _fresh().model_copy(update={"state": state})
