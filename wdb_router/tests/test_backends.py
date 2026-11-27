"""Backend wiring, KB root propagation, embedder lock, and keyless Mode-B refusal."""

import json

import pytest

from mode_b.embed import EmbedModelMismatch
from mode_b.pipeline import answer_question as mode_b_answer
from mode_b.retrieve import LiveRetriever, Passage, ReplayRetriever
from mode_b.synth import ReplaySynthesizer
from wdb_contract import UnansweredCode, Verdict
from wdb_paths import KnowledgeBase
from wdb_router import Route, RoutingDecision, compose, replay_backends


def _temp_kb(tmp_path):
    kb_root = tmp_path / "kb"
    (kb_root / "graphify-out").mkdir(parents=True)
    (kb_root / "peskas").mkdir()
    (kb_root / "peskas" / "demo_context.md").write_text("# Demo\n", encoding="utf-8")
    graph = {
        "nodes": [
            {"id": "peskas_hub", "label": "Peskas", "source_file": "peskas/demo_context.md"},
            {"id": "shared_kenya", "label": "Kenya"},
        ],
        "links": [
            {
                "source": "peskas_hub",
                "target": "shared_kenya",
                "relation": "operates_in",
                "confidence": "EXTRACTED",
                "source_file": "peskas/demo_context.md",
            }
        ],
    }
    (kb_root / "graphify-out" / "graph.json").write_text(json.dumps(graph), encoding="utf-8")
    return KnowledgeBase.from_root(kb_root, repo_root=tmp_path)


def test_replay_backends_loads_graph_from_injected_kb_and_propagates_root(tmp_path):
    kb = _temp_kb(tmp_path)
    q = "Explain Peskas demo"
    p = Passage(
        text="Peskas demo runs in Kenya.",
        source_file="peskas/demo.pdf",
        location="page 1",
        initiative="peskas",
        cos_score=85.0,
        rerank_score=3.5,
    )
    b = replay_backends(
        kb=kb,
        recorded_passages={q: [p]},
        recorded_synthesis={q: "Peskas demo runs in Kenya [1]."},
    )
    assert b.kb == kb
    assert b.backend_mode == "replay"
    assert b.known_initiatives == {"peskas"}
    assert len(b.a_graph.nodes) == 2
    assert b.a_graph.nodes is b.nodes  # single graph load shared across Mode A & Mode B

    # Passing kb as a string path also coerces cleanly to KnowledgeBase.
    b_from_str = replay_backends(kb=str(kb.kb_root))
    assert b_from_str.kb.kb_root == kb.kb_root
    assert len(b_from_str.a_graph.nodes) == 2

    # Mode B resolves companion_note against the injected KB root, not the real repo KB.
    ans = compose(q, RoutingDecision(routes=(Route("B", "test"),)), b)
    assert ans.verdict is Verdict.GROUNDED
    assert ans.claims[0].citations[0].note == "peskas/demo_context.md"


def test_mode_b_keyless_replay_synthesizer_miss_returns_refusal_not_500():
    q = "How does Peskas validate catch?"
    p = Passage(
        text="Validation checks outliers.",
        source_file="peskas/doc.pdf",
        location="page 1",
        initiative="peskas",
        cos_score=80.0,
        rerank_score=4.0,
    )
    ans = mode_b_answer(q, ReplayRetriever({q: [p]}), ReplaySynthesizer({}), [], [])
    assert ans.verdict is Verdict.UNGROUNDED
    assert ans.unanswered[0].code is UnansweredCode.NO_RECORDED_REPLAY


def test_live_retriever_verifies_against_injected_embedder_name():
    class _OtherEmbedder:
        name = "custom/other-embedder"

        def encode(self, texts):
            return [[0.0] for _ in texts]

    class _Coll:
        metadata = {"embed_model": "intfloat/multilingual-e5-base"}

    with pytest.raises(EmbedModelMismatch):
        LiveRetriever(_Coll(), embedder=_OtherEmbedder(), use_reranker=False)
