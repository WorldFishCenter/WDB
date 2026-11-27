"""One knowledge-base root, and an upload that cannot land outside it."""

import ast

import pytest

import wdb_paths
from wdb_ingest import config
from wdb_ingest.models import SubmissionInput
from wdb_ingest.service import InvalidPlacement, validate_placement
from wdb_paths import KnowledgeBase


def test_the_service_uses_wdb_paths_roots():
    """Read side and write side cannot disagree about which KB this is."""
    assert config.KB_ROOT == wdb_paths.KB_ROOT
    assert config.WDB_ROOT == wdb_paths.REPO_ROOT
    assert config.GRAPH_JSON == wdb_paths.GRAPH_JSON


def test_config_does_not_derive_roots_itself():
    """No `Path(__file__).parent.parent` climbing — wdb_paths is the single derivation."""
    tree = ast.parse((wdb_paths.REPO_ROOT / "wdb_ingest" / "config.py").read_text())
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "__file__"]


def test_an_empty_env_override_falls_back_instead_of_becoming_the_cwd():
    kb = KnowledgeBase.from_env({"WDB_KB": ""})
    assert kb.kb_root == kb.repo_root / "knowledge_base"
    assert str(kb.kb_root) != ""


def test_the_passage_index_location_is_single_sourced():
    from mode_b.index import DEFAULT_INDEX_DIR

    assert DEFAULT_INDEX_DIR == str(wdb_paths.INDEX_DIR)


@pytest.mark.parametrize("initiative", ["civ-kb", "not_an_initiative", "", "../peskas"])
def test_an_unknown_initiative_is_refused(initiative):
    with pytest.raises(InvalidPlacement):
        validate_placement(initiative, "notes.md")


@pytest.mark.parametrize("filename", ["../../etc/passwd", "sub/dir/x.csv", "", ".", ".."])
def test_a_path_bearing_filename_is_refused(filename):
    with pytest.raises(InvalidPlacement):
        validate_placement("peskas", filename)


def test_a_real_placement_passes():
    for initiative in config.INITIATIVES:
        validate_placement(initiative, "kenya_validated_trips.csv")


def test_submit_refuses_before_touching_the_filesystem(workflow, ingest_config):
    inp = SubmissionInput(filename="../escape.md", format="doc", sizeLabel="1 KB", initiative="peskas")
    with pytest.raises(InvalidPlacement):
        workflow.submit(inp, b"x", contributor="ana", background=False)

    assert not any(ingest_config.staging_dir.glob("**/*")) if ingest_config.staging_dir.exists() else True
    assert workflow.store.list_submissions() == []


def test_submit_over_http_refuses_with_400(client):
    r = client.post(
        "/submit",
        params={"filename": "notes.md", "format": "doc", "initiative": "civ-kb"},
        content=b"# notes",
        headers={"X-WDB-Role": "contributor", "X-WDB-User": "ana"},
    )
    assert r.status_code == 400
    assert "civ-kb" in r.json()["error"]


def test_the_index_is_kb_rooted_not_package_rooted():
    kb = KnowledgeBase.from_env({"WDB_KB": "/tmp/some-other-kb"})
    assert kb.index_dir == kb.kb_root / ".index"
    assert "mode_b" not in kb.index_dir.parts


def test_the_index_location_is_overridable_on_its_own():
    kb = KnowledgeBase.from_env({"WDB_INDEX": "/tmp/an-explicit-index"})
    assert str(kb.index_dir) == "/tmp/an-explicit-index"


def test_ingest_config_from_kb_ignores_ambient_db_env(tmp_path, monkeypatch):
    monkeypatch.setenv("WDB_INGEST_DB", "/tmp/ambient.db")
    kb = KnowledgeBase.from_root(tmp_path / "kb", repo_root=tmp_path)
    cfg = config.IngestConfig.from_kb(kb)
    assert cfg.db_path == tmp_path / "wdb_ingest" / "_state" / "workflow.db"
    assert isinstance(config.INITIATIVES, tuple)
