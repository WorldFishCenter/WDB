"""The Claude seam: the model is read per job on every call, an early stop is refused, citations come
back as blocks, and with nothing recorded each mode takes its own offline path."""

from types import SimpleNamespace as NS

import pytest

from wdb_answer import answer
from wdb_answer.fixtures import memory_backends, memory_kb
from wdb_contract import UnansweredCode
from wdb_process.claude import LiveClaude
from wdb_store.store import MemoryStore


def _client(sent, stop="end_turn", text='{"ok": true}', citations=()):
    class Client:
        class messages:
            @staticmethod
            def create(**kw):
                sent.append(kw)
                return NS(stop_reason=stop, content=[NS(type="text", text=text, citations=list(citations))])
    return Client


def test_a_changed_model_setting_takes_effect_at_the_next_call():
    store, sent, jobs = MemoryStore(), [], []
    claude = LiveClaude(store, lambda job: jobs.append(job) or _client(sent))
    ask = dict(system="s", messages=[{"role": "user", "content": "q"}], schema={}, max_tokens=10)
    assert claude.json("connections", "q", **ask).data == {"ok": True}
    store.set_setting("models", {"connections": "claude-opus-5-5"})
    claude.json("connections", "q", **ask)
    claude.json("route", "q", **ask)
    assert [kw["model"] for kw in sent] == ["claude-sonnet-5-5", "claude-opus-5-5", "claude-opus-5-5"]
    assert jobs == ["connections", "connections", "route"]  # the job names its cost line
    assert "effort" not in sent[0]["output_config"]


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_an_early_stop_is_an_error_never_a_partial_answer(stop):
    claude = LiveClaude(MemoryStore(), lambda job: _client([], stop=stop))
    with pytest.raises(RuntimeError, match="passages stopped early"):
        claude.cited("passages", "q", system="s", messages=[], max_tokens=10)


def test_a_jobs_fixed_instructions_are_a_cache_breakpoint_and_a_given_one_is_kept():
    sent = []
    claude = LiveClaude(MemoryStore(), lambda job: _client(sent))
    claude.json("route", "q", system="Route it.", messages=[], schema={}, max_tokens=10)
    numbers = [{"type": "text", "text": "S and catalog", "cache_control": {"type": "ephemeral"}}]
    claude.json("numbers", "q", system=numbers, messages=[], schema={}, max_tokens=10)
    assert sent[0]["system"] == [{"type": "text", "text": "Route it.", "cache_control": {"type": "ephemeral"}}]
    assert sent[1]["system"] is numbers


def test_cited_blocks_keep_only_search_result_citations():
    cite = NS(type="search_result_location", search_result_index=2, cited_text="x")
    other = NS(type="char_location", search_result_index=0, cited_text="y")
    sent = []
    claude = LiveClaude(MemoryStore(), lambda job: _client(sent, text="Cited.", citations=[cite, other]))
    blocks = claude.cited("passages", "q", system="s", messages=[], max_tokens=10, effort="medium")
    assert blocks == [{"text": "Cited.", "citations": [{"index": 2, "cited_text": "x"}]}]
    assert sent[0]["output_config"] == {"effort": "medium"}


def test_with_nothing_recorded_each_mode_takes_its_offline_path():
    q = "How does Peskas record catch in Mozambique?"
    b = memory_backends(memory_kb(), routes={q: {"modes": ["A", "B", "C"], "entities": [
        {"as_written": "Peskas", "english": "Peskas", "code": "", "category": "project"}]}})
    ans = answer(q, "ana", "org", b)
    assert ans.path.startswith("reasoning→enumeration") and {c.mode for c in ans.claims} == {"A"}
    assert {u.mode: u.code for u in ans.unanswered} == {"B": UnansweredCode.NO_CITABLE_PASSAGE,
                                                       "C": UnansweredCode.NO_TABLE_RESOLVED}
    jobs = [job for job, _, _ in b.claude.calls]
    assert jobs[0] == "route" and set(jobs[1:]) == {"connections", "passages", "numbers"}


def test_route_batches_unmatched_entities_into_one_embedder_call():
    from wdb_answer.route import match

    store, _ = memory_kb()
    batches: list[list[str]] = []

    class CountingEmbedder:
        model = "counting"
        dimensions = 2

        def __call__(self, texts, *, query):
            batches.append(list(texts))
            return [[1.0, 0.0] for _ in texts]

    entities = [
        {"as_written": "Alpha", "english": "Alpha", "code": "", "category": "project"},
        {"as_written": "Beta", "english": "Beta", "code": "", "category": "place"},
    ]
    match(store, "ana", "org", entities, CountingEmbedder(), lambda q, docs: [0.0 for _ in docs])
    assert batches == [["Alpha", "Beta"]]


def test_numbers_caches_parquet_reads_by_item_and_content_hash():
    from wdb_answer.numbers import _read_parquet
    from wdb_store.models import Item

    reads = 0

    class CountingFiles:
        def read(self, item_id, name):
            nonlocal reads
            reads += 1
            return b"parquet-bytes"

    files = CountingFiles()
    item = Item(id="a" * 32, owner="ana", content_hash="sha256:v1")
    assert _read_parquet(files, item) == b"parquet-bytes"
    assert _read_parquet(files, item) == b"parquet-bytes"
    assert reads == 1
    # A revised version with a new content hash reads fresh bytes.
    item_v2 = item.model_copy(update={"content_hash": "sha256:v2"})
    assert _read_parquet(files, item_v2) == b"parquet-bytes"
    assert reads == 2
