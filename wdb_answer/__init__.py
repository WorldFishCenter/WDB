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
from wdb_store.models import Scope
from wdb_store.store import Store

from . import connections, numbers, passages
from .claude import Claude, LiveClaude
from .route import route

REASONS = {"A": "connections", "B": "passages", "C": "numbers"}


@dataclass
class Backends:
    """The store, the files and every model-backed step, built once at the call site: WDB's one
    setup, for answering and for adding items."""
    store: Store
    files: Any
    claude: Claude    # every answering job's Claude call (wdb_answer.claude)
    embedder: Any     # wdb_process.embed.Embedder: answering and processing share it
    reranker: Any     # wdb_process.embed.Reranker
    # Processing an added item (wdb_process.process); answering never reads these.
    describer: Any = None   # wdb_process.describe.Describer
    extractor: Any = None   # the same Protocol (wdb_process.extract)
    matcher: Any = None     # the same Protocol (wdb_process.things)
    # Deployed: puts a task for an item on Cloud Tasks, "process" or "refresh" (wdb_api.items).
    queue: Callable[..., None] | None = None


def live_backends(store: Store, files, client_factory: Callable[[str], Any] | None = None,
                  cost_log: Any = None) -> Backends:
    """Claude for answering and processing (``client_factory(job)`` may wrap each job's client, e.g.
    to track cost); Voyage for embedding and reranking."""
    from wdb_process.describe import LiveDescriber
    from wdb_process.embed import VoyageEmbedder, VoyageReranker
    from wdb_process.extract import LiveExtractor
    from wdb_process.things import LiveMatcher

    client = client_factory or (lambda job: None)
    return Backends(store, files, LiveClaude(store, client_factory),
                    VoyageEmbedder(cost_log=cost_log), VoyageReranker(cost_log=cost_log),
                    LiveDescriber(client("describe")), LiveExtractor(client("extract")), LiveMatcher(client("match")))


def ideas(store: Store, user: str, scope: Scope) -> frozenset[str]:
    """The ideas ``user`` may read in ``scope``: never evidence for a factual claim (architecture §7)."""
    return frozenset(i.id for i in store.items(user, scope, brief=True, kind="idea"))


def answer(question: str, user: str, scope: Scope, b: Backends,
           exclude: frozenset[str] = frozenset()) -> RouterAnswer:
    """``exclude``: other items that are never evidence for this answer (a consultation's own item).
    Ideas never are: every mode answers without them."""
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
    return ra
