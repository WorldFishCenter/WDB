"""Answering on the new store (architecture §7, task T20):

    question → router → connections · passages · numbers → answer contract → UI

:func:`answer` routes the question, asks exactly the modes the router names, in A→B→C order, and
folds their fragments with :func:`wdb_contract.merge`. A mode's gate decides its refusals; nothing
here back-fills one mode's gap with another's content. Every read goes through the store's scope
filter for ``(user, scope)``. Built next to the old modes, which go at T21.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from wdb_contract import Route, RouterAnswer, merge
from wdb_store.models import Scope
from wdb_store.store import Store

from . import connections, numbers, passages
from .route import route

REASONS = {"A": "connections", "B": "passages", "C": "numbers"}


@dataclass
class Backends:
    """The store, the files and every model-backed step, built at the call site."""
    store: Store
    files: Any
    router: Any       # route.Router
    reasoner: Any     # reasoner.Reasoner
    writer: Any       # passages.Writer
    sql_writer: Any   # numbers.SqlWriter
    embedder: Any     # wdb_process.embed.Embedder
    reranker: Any     # wdb_process.embed.Reranker
    planner: Any = None   # consult.Planner (architecture §7.1)
    composer: Any = None  # consult.Composer


def live_backends(store: Store, files, client_factory: Callable[[str], Any] | None = None) -> Backends:
    """Claude for routing and the three modes (``client_factory(slot)`` may wrap each client, e.g.
    to track cost); Voyage for embedding and reranking."""
    from .reasoner import LiveReasoner
    from wdb_process.embed import VoyageEmbedder, VoyageReranker

    from .consult import LiveComposer, LivePlanner
    from .numbers import LiveSqlWriter
    from .passages import LiveWriter
    from .route import LiveRouter

    client = client_factory or (lambda slot: None)
    model = store.get_setting("models", {}).get("connections", connections.DEFAULT_MODEL)
    return Backends(store, files, LiveRouter(client("route")),
                    LiveReasoner(client("mode_a"), model=model, max_tokens=16000),
                    LiveWriter(client("mode_b")), LiveSqlWriter(client("mode_c")),
                    VoyageEmbedder(), VoyageReranker(),
                    LivePlanner(client("consult_plan")), LiveComposer(client("consult_compose")))


def ideas(store: Store, user: str, scope: Scope) -> frozenset[str]:
    """The ideas ``user`` may read in ``scope``: never evidence for a factual claim (architecture §7)."""
    return frozenset(i.id for i in store.items(user, scope, kind="idea"))


def answer(question: str, user: str, scope: Scope, b: Backends,
           exclude: frozenset[str] = frozenset()) -> RouterAnswer:
    """``exclude``: other items that are never evidence for this answer (a consultation's own item).
    Ideas never are: every mode answers without them."""
    exclude = exclude | ideas(b.store, user, scope)
    routed = route(b.store, user, scope, question, b.router, b.embedder, b.reranker)
    named = ", ".join(t.name for t in routed.things) or "nothing found"
    ra = RouterAnswer(question=question,
                      routes=[Route(mode=m, reason=f"{REASONS[m]}; names: {named}") for m in routed.modes])
    if "A" in routed.modes:
        merge(ra, connections.answer(b.store, user, scope, question, routed.things, b.reasoner, exclude))
    if "B" in routed.modes:
        merge(ra, passages.answer(b.store, user, scope, question, routed.things, routed.missing,
                                  b.embedder, b.reranker, b.writer, exclude=exclude))
    if "C" in routed.modes:
        merge(ra, numbers.answer(b.store, b.files, user, scope, question, b.sql_writer, exclude))
    return ra
