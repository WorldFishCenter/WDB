"""Answering on the new store (architecture §7, task T20):

    question → router → connections · passages · numbers → answer contract → UI

:func:`answer` routes the question, asks exactly the modes the router names, in A→B→C order, and
folds their fragments with :func:`wdb_contract.merge`. A mode's gate decides its refusals; nothing
here back-fills one mode's gap with another's content. Every read goes through the store's scope
filter for ``(user, scope)``. Built next to the old modes, which go at T21.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass
from typing import Any

from wdb_contract import Route, RouterAnswer, merge
from wdb_process.claude import Claude, LiveClaude
from wdb_store.models import Scope, Thing
from wdb_store.store import Store

from . import connections, numbers, passages
from .route import route

REASONS = {"A": "connections", "B": "passages", "C": "numbers"}


@dataclass
class Backends:
    """The store, the files and every model-backed step, built once at the call site: WDB's one
    setup, for answering and for adding items."""
    store: Store
    files: Any
    claude: Claude    # every processing and answering job's Claude call (wdb_process.claude)
    embedder: Any     # wdb_process.embed.Embedder: answering and processing share it
    reranker: Any     # wdb_process.embed.Reranker
    # Deployed: puts a task for an item on Cloud Tasks, "process" or "refresh" (wdb_api.wiring).
    queue: Callable[..., None] | None = None
    # Live: Claude on one person's own API key (wdb_api.claude_key, T58); ``claude`` is then None.
    claude_for: Callable[[str], Claude] | None = None


def live_backends(store: Store, files, client_factory: Callable[[str], Any] | None = None,
                  cost_log: Any = None) -> Backends:
    """Claude for answering and processing (``client_factory(job)`` may wrap each job's client, e.g.
    to track cost); Voyage for embedding and reranking."""
    from wdb_process.embed import VoyageEmbedder, VoyageReranker

    return Backends(store, files, LiveClaude(store, client_factory),
                    VoyageEmbedder(cost_log=cost_log), VoyageReranker(cost_log=cost_log))


def ideas(store: Store, user: str, scope: Scope) -> frozenset[str]:
    """The ideas ``user`` may read in ``scope``: never evidence for a factual claim (architecture §7)."""
    return frozenset(i.id for i in store.items(user, scope, brief=True, kind="idea"))


def _answer(question: str, user: str, scope: Scope, b: Backends,
            exclude: frozenset[str] = frozenset()) -> tuple[RouterAnswer, list[Thing]]:
    """Run :func:`answer` and also return the matched :class:`Thing` anchors (for callers such as
    consulting that surface related colleagues' ideas without re-routing)."""
    exclude = exclude | ideas(b.store, user, scope)
    routed = route(b.store, user, scope, question, b.claude, b.embedder, b.reranker)
    named = ", ".join(t.name for t in routed.things) or "nothing found"
    ra = RouterAnswer(question=question,
                      routes=[Route(mode=m, reason=f"{REASONS[m]}; names: {named}") for m in routed.modes])
    jobs: list[Callable[[], Any]] = []
    if "A" in routed.modes:
        jobs.append(lambda: connections.answer(b.store, user, scope, question, routed.things, b.claude, exclude))
    if "B" in routed.modes:
        jobs.append(lambda: passages.answer(b.store, user, scope, question, routed.things, routed.missing,
                                            b.embedder, b.reranker, b.claude, exclude=exclude))
    if "C" in routed.modes:
        jobs.append(lambda: numbers.answer(b.store, b.files, user, scope, question, b.claude, exclude))
    if len(jobs) <= 1:
        for run in jobs:
            merge(ra, run())
    else:
        # Run selected modes side by side, then fold in A→B→C order so the answer stays deterministic.
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            futures = [pool.submit(copy_context().run, run) for run in jobs]
            for f in futures:
                merge(ra, f.result())
    return ra, routed.things


def answer(question: str, user: str, scope: Scope, b: Backends,
           exclude: frozenset[str] = frozenset()) -> RouterAnswer:
    """``exclude``: other items that are never evidence for this answer (a consultation's own item).
    Ideas never are: every mode answers without them."""
    return _answer(question, user, scope, b, exclude)[0]
