"""The WorkflowStore contract, run on every store the ``store`` fixture yields."""

from wdb_ingest.config import IngestConfig
from wdb_ingest.models import HistoryEntry, Provenance, Submission
from wdb_ingest.models import WorkflowState as S


def _sub(sub_id: str, owner: str, state: S, at: str) -> Submission:
    return Submission(
        id=sub_id, filename=f"{sub_id}.md", format="doc", sizeLabel="1 KB", initiative="peskas",
        targetPlacement=f"peskas/{sub_id}.md", state=state,
        provenance=Provenance(contributor="Name", author="Name", captured_at=at, source_url="upload://x"),
        history=[HistoryEntry(state=S.SUBMITTED, at=at, actor="Name")], owner=owner,
    )


def test_a_submission_round_trips(store):
    sub = _sub("a", "user_1", S.PENDING, "2026-01-01T00:00:00Z")
    store.upsert(sub)
    assert store.get("a") == sub
    assert store.get("missing") is None


def test_upsert_replaces_and_keeps_the_history(store):
    sub = _sub("a", "user_1", S.UNDER_REVIEW, "2026-01-01T00:00:00Z")
    store.upsert(sub)
    moved = sub.model_copy(update={
        "state": S.PENDING,
        "history": [*sub.history, HistoryEntry(state=S.PENDING, at="2026-01-02T00:00:00Z", actor="Name", note="n")],
    })
    store.upsert(moved)
    assert store.get("a") == moved
    assert len(store.list_submissions()) == 1


def test_list_filters_by_owner_and_state_newest_first(store):
    store.upsert(_sub("old", "user_1", S.PENDING, "2026-01-01T00:00:00Z"))
    store.upsert(_sub("new", "user_1", S.QUEUED, "2026-02-01T00:00:00Z"))
    store.upsert(_sub("other", "user_2", S.PENDING, "2026-03-01T00:00:00Z"))
    assert [s.id for s in store.list_submissions()] == ["other", "new", "old"]
    assert [s.id for s in store.list_submissions(contributor="user_1")] == ["new", "old"]
    assert [s.id for s in store.list_submissions(states=[S.PENDING])] == ["other", "old"]
    assert [s.id for s in store.list_submissions(contributor="user_1", states=[S.QUEUED])] == ["new"]


def test_meta_and_reset(store):
    assert store.meta_get("k") is None
    store.meta_set("k", "1")
    store.meta_set("k", "2")
    assert store.meta_get("k") == "2"
    store.upsert(_sub("a", "user_1", S.PENDING, "2026-01-01T00:00:00Z"))
    store.reset()
    assert store.meta_get("k") is None and store.list_submissions() == []


def test_the_atlas_uri_comes_from_env_and_never_prints():
    cfg = IngestConfig.from_env(env={"WDB_MONGODB_URI": "mongodb+srv://u:secret@x/wdb"})
    assert cfg.mongodb_uri == "mongodb+srv://u:secret@x/wdb"
    assert "secret" not in repr(cfg)
    assert IngestConfig.from_env(env={"WDB_MONGODB_URI": ""}).mongodb_uri is None


def test_building_the_atlas_store_touches_no_network():
    """A wrong or unreachable URI must fail at the first query, not when the app is imported."""
    from wdb_ingest.store import MongoWorkflowStore

    MongoWorkflowStore("mongodb+srv://u:p@no-such-cluster.invalid/wdb")
