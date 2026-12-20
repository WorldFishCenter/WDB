"""Passage search (architecture §7, Mode B's retrieval): keyword and meaning search in Atlas,
filtered by scope, then reranked. Every read goes through the store's scope filter."""

from __future__ import annotations

from wdb_store.models import Passage, Scope
from wdb_store.store import Store

from .embed import Embedder, Reranker

CANDIDATES = 30


def search(store: Store, user: str, scope: Scope, question: str, embedder: Embedder,
           reranker: Reranker, k: int = 10, exclude: frozenset[str] = frozenset()
           ) -> list[tuple[Passage, float]]:
    """The ``k`` best passages ``user`` may read in ``scope``, with their reranker scores, best first;
    none from the items in ``exclude``."""
    found = [p for p in store.search_passages(user, scope, question, embedder([question], query=True)[0],
                                              CANDIDATES) if p.item not in exclude]
    if not found:
        return []
    # The reranker reads each passage as it was embedded: under its item's title and summary.
    items = {i.id: i for i in store.items(user, scope, brief=True, _id={"$in": list({p.item for p in found})})}
    scores = reranker(question, [f"{items[p.item].title}\n{items[p.item].summary}\n\n{p.text}"
                                 for p in found])
    return sorted(zip(found, scores), key=lambda x: x[1], reverse=True)[:k]
