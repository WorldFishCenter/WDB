"""End-to-end ingestion workflow checks through the IngestionWorkflow interface."""

import json

import pytest

from wdb_ingest.drafting import SubprocessDrafter
from wdb_ingest.gate import GateError
from wdb_ingest.models import Role, SubmissionInput
from wdb_ingest.models import WorkflowState as S
from wdb_ingest.service import IngestionWorkflow, InvalidPlacement


def test_happy_path_to_live(workflow, ingest_config, to_pending):
    sub = to_pending()
    assert sub.state == S.PENDING
    assert sub.draft and sub.draft.template == "B"

    # the gate is server-enforced: a contributor cannot sign off
    with pytest.raises(GateError) as e:
        workflow.act(sub.id, "curator_approve", Role.CONTRIBUTOR)
    assert e.value.forbidden

    sub = workflow.act(sub.id, "curator_approve", Role.CURATOR)
    assert sub.state == S.QUEUED

    # the hard handoff wrote the file + companion note into the KB's initiative folder
    assert (ingest_config.kb.kb_root / "ssf_research" / "ssf_notes.md").exists()
    note = ingest_config.kb.kb_root / "ssf_research" / "ssf_notes_context.md"
    assert note.exists()
    assert "## Summary" in note.read_text()

    # build handoff: snapshot baseline (real NetworkX 'links' schema), hand off, confirm → LIVE
    ingest_config.kb.graph_json.write_text(json.dumps({"nodes": [{"id": "a"}], "links": []}))
    bs = workflow.start_build()
    assert bs["status"] == "AWAITING_BUILD"
    assert bs["command"] == "/graphify knowledge_base --update"
    assert bs["model"] == "claude-opus-4-8"

    done = workflow.confirm_build()
    assert done["status"] == "DONE"
    assert workflow.get(sub.id).state == S.LIVE


def test_reject_and_resubmit(workflow, to_pending):
    sub = to_pending()
    sub = workflow.act(sub.id, "reject", Role.CURATOR, reason="reshape to one tidy table")
    assert sub.state == S.REJECTED
    assert sub.rejection_reason == "reshape to one tidy table"

    sub = workflow.act(sub.id, "resubmit", Role.CONTRIBUTOR)
    assert sub.state == S.PENDING
    assert sub.rejection_reason is None


def test_build_autodetects_real_graph_links_change(workflow, ingest_config, to_pending):
    """Real graph.json uses 'links', not 'edges' — adding only a link must trigger detection."""
    sub = to_pending()
    workflow.act(sub.id, "curator_approve", Role.CURATOR)
    graph_path = ingest_config.kb.graph_json
    graph_path.write_text(json.dumps({"nodes": [{"id": "a"}, {"id": "b"}], "links": []}))
    bs = workflow.start_build()
    assert bs["baseline"]["links"] == 0

    # Simulate a build that adds a link while keeping node count identical
    graph_path.write_text(
        json.dumps({"nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a", "target": "b"}]})
    )
    st = workflow.poll_build(promote=True)
    assert st["status"] == "DONE"
    assert st["result"]["links"] == 1
    assert workflow.get(sub.id).state == S.LIVE


def test_build_noop_when_queue_empty(workflow):
    assert workflow.start_build()["status"] == "IDLE"


def test_curator_override_marks_edited(workflow, to_pending):
    sub = to_pending()
    edited = sub.draft.model_copy(update={"summary": "Curator-tightened summary."})
    sub = workflow.edit_draft(sub.id, edited, Role.CURATOR, actor="curator")
    assert sub.curator_edited is True
    assert sub.draft.summary == "Curator-tightened summary."


def test_tabular_drafter_adapter_produces_template_a_and_markdown(ingest_config, store):
    """Injected enricher_runner adapter lets Template-A drafting + markdown run offline."""
    fake_report = {
        "valid": True,
        "n_rows": 6,
        "n_cols": 2,
        "columns": [
            {"column": "county", "kind": "categorical", "n_distinct": 2, "values": ["Kwale", "Lamu"]},
            {"column": "yield_kg", "kind": "numeric", "min": 10.5, "max": 51.7, "n_missing": 1},
        ],
    }
    drafter = SubprocessDrafter(ingest_config, enricher_runner=lambda _path: fake_report)
    wf = IngestionWorkflow(ingest_config, store, drafter=drafter)
    inp = SubmissionInput(filename="kenya_yield.csv", format="tabular", sizeLabel="1 KB", initiative="peskas")
    sub = wf.submit(inp, b"county,yield_kg\nKwale,10.5\n", contributor="amina", background=False)

    assert sub.state == S.DRAFTED
    assert sub.draft is not None
    assert sub.draft.template == "A"
    assert sub.draft.filename == "kenya_yield_dict.md"
    assert len(sub.draft.columns or []) == 2

    md = wf.preview_note(sub.draft, sub.provenance)
    assert "## Grain" in md
    assert "## Columns" in md
    assert "- county:" in md and "Kwale, Lamu" in md
    assert "- yield_kg:" in md and "range 10.5–51.7 (1 missing)" in md
    assert "## Notes / caveats" in md


def test_edit_draft_refuses_path_traversal_filename(workflow, to_pending):
    """Closing the write seam: a crafted draft.filename cannot escape KB_ROOT."""
    sub = to_pending()
    bad_draft = sub.draft.model_copy(update={"filename": "../../escape.md"})
    with pytest.raises(InvalidPlacement):
        workflow.edit_draft(sub.id, bad_draft, Role.CURATOR, actor="curator")
