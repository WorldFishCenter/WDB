"""The pre-constructed backends the router dispatches the three real modes through.

:class:`Backends` bundles the heavy/stateful objects each mode needs (Mode A's reasoner +
graph, Mode B's retriever/synthesizer + graph, Mode C's resolver + catalog) together with the
:class:`~wdb_paths.KnowledgeBase` they were built from, so :func:`wdb_router.composition.compose`
stays pure dispatch + merge, and a caller can swap Replay for Live or inject tracking/test
adapters without touching routing or composition.

Both :func:`replay_backends` and :func:`live_backends` load ``graph.json`` and ``Catalog``
**once** from the given :class:`~wdb_paths.KnowledgeBase` and feed the same graph to Mode A
and Mode B. Model-backed adapters (Anthropic client, Mode B's cross-encoder reranker) sit at
explicit seams accepted as parameters.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from wdb_paths import DEFAULT_KB, KB_ROOT, KnowledgeBase

# Kept as the public name cost_sim already imports; it is the default KB root.
WDB_ROOT = str(KB_ROOT)


def _coerce_kb(
    root: KnowledgeBase | Path | str | None,
    kb: KnowledgeBase | Path | str | None = None,
) -> KnowledgeBase:
    target = kb if kb is not None else root
    if isinstance(target, KnowledgeBase):
        return target
    if target is None or str(target) == str(DEFAULT_KB.kb_root):
        return DEFAULT_KB
    return KnowledgeBase.from_root(target)


@dataclass
class Backends:
    """Everything the router needs to call the three real modes, pre-constructed."""

    # Mode A — graph relationships / enumeration
    a_reasoner: object         # mode_a.reasoner.Reasoner (Live or Replay)
    a_graph: object            # mode_a.extract.Graph
    # Mode B — passage retrieval + cited synthesis
    nodes: list
    links: list
    b_retriever: object        # mode_b.retrieve.Retriever
    b_synth: object            # mode_b.synth.Synthesizer
    known_initiatives: set
    # Mode C — structured query
    catalog: object            # mode_c.catalog.Catalog
    c_resolver: object         # mode_c.resolver.Resolver
    # Knowledge base & mode provenance (replaces global defaults and class-name sniffing)
    kb: KnowledgeBase = field(default_factory=lambda: DEFAULT_KB)
    backend_mode: Literal["live", "replay"] = "replay"

    @property
    def root(self) -> str:
        return str(self.kb.kb_root)


def replay_backends(
    root: KnowledgeBase | Path | str | None = None,
    recorded_passages: dict | None = None,
    recorded_synthesis: dict | None = None,
    recorded_resolutions: dict | None = None,
    recorded_reasoning: dict | None = None,
    *,
    kb: KnowledgeBase | Path | str | None = None,
) -> Backends:
    """Deterministic, offline backends (the suite's + CLI's default).

    Loads ``graph.json`` and ``Catalog`` once from ``kb`` (or ``root``). Tests pass their own
    recorded dicts or a temp :class:`~wdb_paths.KnowledgeBase` to isolate a case.
    """
    from mode_a.extract import Graph
    from mode_a.fixtures import RECORDED as A_RECORDED
    from mode_a.reasoner import ReplayReasoner
    from mode_b.retrieve import ReplayRetriever
    from mode_b.synth import ReplaySynthesizer
    from mode_c.catalog import load_catalog
    from mode_c.resolver import ReplayResolver

    from .fixtures import ALL_PASSAGES, ALL_RESOLUTIONS, ALL_SYNTHESIS

    resolved_kb = _coerce_kb(root, kb)
    nodes, links = resolved_kb.load_graph()
    return Backends(
        a_reasoner=ReplayReasoner(recorded_reasoning or A_RECORDED),
        a_graph=Graph(nodes, links),
        nodes=nodes,
        links=links,
        b_retriever=ReplayRetriever(recorded_passages or ALL_PASSAGES),
        b_synth=ReplaySynthesizer(recorded_synthesis or ALL_SYNTHESIS),
        known_initiatives=resolved_kb.corpus_initiatives(),
        catalog=load_catalog(str(resolved_kb.kb_root)),
        c_resolver=ReplayResolver(recorded_resolutions or ALL_RESOLUTIONS),
        kb=resolved_kb,
        backend_mode="replay",
    )


def live_backends(
    root: KnowledgeBase | Path | str | None = None,
    *,
    kb: KnowledgeBase | Path | str | None = None,
    use_reranker: bool = True,
    reranker: Any | None = None,
    index_dir: str | None = None,
    client_factory: Callable[[str], Any] | None = None,
) -> Backends:
    """Real backends — Mode A's Opus 4.8 reasoner, Mode B's Chroma + reranker, Mode C's
    Opus 4.8 resolver.

    ``client_factory`` (optional) receives the slot name (``"mode_a"``, ``"mode_b"``,
    ``"mode_c"``) and returns an Anthropic-compatible client adapter (e.g. a cost-tracking
    adapter). ``reranker`` (optional) injects Mode B's reranker adapter directly at the seam.
    Without ``ANTHROPIC_API_KEY`` (and with no ``client_factory``) the LLM-dependent arms fall
    back to Replay so key-free paths still run cleanly.
    """
    from mode_a.extract import Graph
    from mode_a.fixtures import RECORDED as A_RECORDED
    from mode_a.reasoner import LiveReasoner, ReplayReasoner
    from mode_b.index import open_collection
    from mode_b.rerank import NullReranker, load_reranker
    from mode_b.retrieve import LiveRetriever
    from mode_c.catalog import load_catalog
    from mode_c.resolver import LiveResolver, ReplayResolver

    resolved_kb = _coerce_kb(root, kb)
    nodes, links = resolved_kb.load_graph()
    catalog = load_catalog(str(resolved_kb.kb_root))
    collection = open_collection(index_dir or str(resolved_kb.index_dir))

    # Construct the reranker adapter here at the composition call site, never hidden inside
    # LiveRetriever.__init__.
    rr = reranker if reranker is not None else (
        load_reranker(strict=False) if use_reranker else NullReranker()
    )
    b_retriever = LiveRetriever(collection, reranker=rr)

    if client_factory is not None or os.environ.get("ANTHROPIC_API_KEY"):
        from mode_b.synth import LiveSynthesizer

        c_a = client_factory("mode_a") if client_factory else None
        c_b = client_factory("mode_b") if client_factory else None
        c_c = client_factory("mode_c") if client_factory else None
        a_reasoner = LiveReasoner(client=c_a)
        b_synth = LiveSynthesizer(client=c_b)
        c_resolver = LiveResolver(catalog, client=c_c)
    else:
        from mode_b.synth import ReplaySynthesizer

        a_reasoner = ReplayReasoner(A_RECORDED)
        b_synth = ReplaySynthesizer({})       # caught cleanly -> NO_RECORDED_REPLAY refusal
        c_resolver = ReplayResolver({})       # refuses unrecorded questions cleanly

    return Backends(
        a_reasoner=a_reasoner,
        a_graph=Graph(nodes, links),
        nodes=nodes,
        links=links,
        b_retriever=b_retriever,
        b_synth=b_synth,
        known_initiatives=resolved_kb.corpus_initiatives(),
        catalog=catalog,
        c_resolver=c_resolver,
        kb=resolved_kb,
        backend_mode="live",
    )
