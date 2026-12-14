"""HTTP-level checks for read-only KnowledgeBase endpoints (`GET /graph`, `GET /source`)."""

import json

from fastapi.testclient import TestClient

from wdb_api.app import create_app
from wdb_paths import KnowledgeBase
from wdb_router.backends import replay_backends


def _make_temp_kb(tmp_path):
    kb_root = tmp_path / "kb"
    out = kb_root / "graphify-out"
    out.mkdir(parents=True)
    (kb_root / "peskas").mkdir()
    (kb_root / "peskas" / "peskas_about.md").write_text("# Peskas\n\nOverview.\n", encoding="utf-8")
    (kb_root / "peskas" / "big.csv").write_text("a,b\n" + ("1,2\n" * 6000), encoding="utf-8")
    (kb_root / "peskas" / "report.pdf").write_bytes(b"%PDF-1.4\n")
    graph_data = {
        "nodes": [
            {"id": "peskas_hub", "label": "Peskas"},
            {"id": "shared_kenya", "label": "Kenya"},
        ],
        "links": [{"source": "peskas_hub", "target": "shared_kenya", "relation": "operates_in"}],
    }
    (out / "graph.json").write_text(json.dumps(graph_data), encoding="utf-8")
    return KnowledgeBase.from_root(kb_root, repo_root=tmp_path)


def test_knowledge_base_snapshot_reads_links_key(tmp_path):
    kb = _make_temp_kb(tmp_path)
    snap = kb.graph_snapshot()
    assert snap is not None
    assert snap["nodes"] == 2
    assert snap["links"] == 1
    assert kb.corpus_initiatives() == {"peskas"}


def test_knowledge_base_from_env_empty_strings_fall_back():
    kb = KnowledgeBase.from_env({"WDB_KB": "", "WDB_REPO": "", "WDB_INDEX": ""})
    assert kb.kb_root == kb.repo_root / "knowledge_base"
    assert kb.index_dir == kb.kb_root / ".index"


def test_get_graph_and_source_endpoints(tmp_path, auth):
    kb = _make_temp_kb(tmp_path)
    with TestClient(create_app(backends_factory=lambda: replay_backends(kb=kb)), headers=auth()) as client:
        # /graph returns parsed JSON directly
        g = client.get("/graph")
        assert g.status_code == 200
        assert len(g.json()["nodes"]) == 2
        assert len(g.json()["links"]) == 1

        # /source returns text files cleanly
        src = client.get("/source", params={"path": "peskas/peskas_about.md"})
        assert src.status_code == 200
        assert src.json()["ext"] == ".md"
        assert "# Peskas" in src.json()["text"]

        # CSV preview is capped at 20 KB
        csv_res = client.get("/source", params={"path": "peskas/big.csv"})
        assert csv_res.status_code == 200
        assert "truncated preview" in csv_res.json()["text"]

        # Path traversal refused (403)
        esc = client.get("/source", params={"path": "../secret.md"})
        assert esc.status_code == 403

        # Binary files refused (415)
        pdf = client.get("/source", params={"path": "peskas/report.pdf"})
        assert pdf.status_code == 415
        assert pdf.json()["viewable"] is False

        # Missing text file returns 404
        missing = client.get("/source", params={"path": "peskas/nope.md"})
        assert missing.status_code == 404


def test_missing_kb_or_graph_returns_503(tmp_path, auth):
    missing_kb = KnowledgeBase.from_root(tmp_path / "does_not_exist", repo_root=tmp_path)
    with TestClient(create_app(backends_factory=lambda: replay_backends(), kb=missing_kb), headers=auth()) as client:
        g = client.get("/graph")
        assert g.status_code == 503
        assert g.json()["kbMissing"] is True
        s = client.get("/source", params={"path": "peskas/peskas_about.md"})
        assert s.status_code == 503
        assert s.json()["kbMissing"] is True

    # Existing KB dir without graph.json also returns 503
    empty_kb_root = tmp_path / "empty_kb"
    empty_kb_root.mkdir()
    empty_kb = KnowledgeBase.from_root(empty_kb_root, repo_root=tmp_path)
    with TestClient(create_app(backends_factory=lambda: replay_backends(), kb=empty_kb), headers=auth()) as client:
        g = client.get("/graph")
        assert g.status_code == 503
        assert g.json()["kbMissing"] is True
