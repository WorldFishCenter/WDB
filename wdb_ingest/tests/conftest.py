"""Fixtures for the ingestion suite — hermetic, zero monkeypatching.

Every test builds an isolated :class:`~wdb_paths.KnowledgeBase` + :class:`IngestConfig` +
:class:`IngestionWorkflow` rooted in ``tmp_path``, on each store: SQLite, and Atlas when
``WDB_MONGODB_URI`` is set (marked ``live``; skipped otherwise, so the default run stays offline).
"""

import os
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

WDB_ROOT = Path(__file__).resolve().parents[2]  # tests -> wdb_ingest -> WDB
if str(WDB_ROOT) not in sys.path:
    sys.path.insert(0, str(WDB_ROOT))

from wdb_ingest.app import create_app  # noqa: E402
from wdb_ingest.config import IngestConfig  # noqa: E402
from wdb_ingest.models import Role, SubmissionInput  # noqa: E402
from wdb_ingest.service import IngestionWorkflow  # noqa: E402
from wdb_ingest.store import MongoWorkflowStore, SqliteWorkflowStore  # noqa: E402
from wdb_paths import KnowledgeBase  # noqa: E402


@pytest.fixture
def ingest_config(tmp_path) -> IngestConfig:
    kb_root = tmp_path / "knowledge_base"
    (kb_root / "graphify-out").mkdir(parents=True)
    kb = KnowledgeBase.from_root(kb_root, repo_root=tmp_path)
    return IngestConfig.from_kb(
        kb,
        state_dir=tmp_path / "_state",
        staging_dir=tmp_path / "_staging",
        db_path=tmp_path / "_state" / "workflow.db",
    )


@pytest.fixture(params=["sqlite", pytest.param("mongo", marks=pytest.mark.live)])
def store(request, ingest_config):
    if request.param == "sqlite":
        yield SqliteWorkflowStore(ingest_config.db_path)
        return
    uri = os.environ.get("WDB_MONGODB_URI")
    if not uri:
        pytest.skip("WDB_MONGODB_URI not set")
    s = MongoWorkflowStore(uri, prefix=f"test_{uuid.uuid4().hex[:8]}_")
    yield s
    s.submissions.drop()
    s.meta.drop()


@pytest.fixture
def workflow(ingest_config, store) -> IngestionWorkflow:
    return IngestionWorkflow(ingest_config, store)


@pytest.fixture
def client(workflow, auth):
    c = TestClient(create_app(lambda: workflow), headers=auth())
    c.__enter__()
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def to_pending(workflow):
    """Drive a fresh doc submission to PENDING (deterministic — doc format, no subprocess)."""

    def _go(initiative: str = "ssf_research", filename: str = "ssf_notes.md"):
        inp = SubmissionInput(filename=filename, format="doc", sizeLabel="2 KB", initiative=initiative)
        sub = workflow.submit(inp, b"# notes\n", contributor="amina", background=False)
        sub = workflow.act(sub.id, "open_for_review", Role.CONTRIBUTOR)
        return workflow.act(sub.id, "approve", Role.CONTRIBUTOR)

    return _go
