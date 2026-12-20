"""Possible duplicates and versioned duplicate-scan caching (architecture §6, T51).

Nothing merges by itself: an admin reviews candidate thing and item pairs. The Atlas cache stores
only domain IDs and scores (``schema == 2``), never HTTP-serialized dicts; legacy entries without
``schema == 2`` are treated as a cache miss and recomputed cleanly.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import operator
import threading
from collections import defaultdict
from itertools import combinations
from typing import Any
from weakref import WeakKeyDictionary

from wdb_store.models import Thing
from wdb_store.store import Store

from .embed import Embedder
from .things import fold, thing_text

# Possible duplicates (T51), set on the live store 2026-12-19: the twin "Peskas Kenya" things are
# 0.97 alike in meaning, two first names 0.94, so 0.93 lists a few to dismiss by eye; sibling
# repositories' READMEs share 0.49 of their wording and templated dataset summaries 0.85.
ALIKE = 0.93
SAME_TEXT = 0.6
SAME_SUMMARY = 0.9
LISTED_STATES = {"private", "pending", "returned", "org"}
THING_VECTORS_CACHE = "thing_vectors.json.gz"
CACHE_KEY = "duplicates"
CACHE_SCHEMA = 2

_LOCK = threading.Lock()
_INFLIGHT: WeakKeyDictionary[Store, set[tuple[Any, int]]] = WeakKeyDictionary()


def _unit(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def _runs(text: str, n: int) -> set[tuple[str, ...]]:
    """The text's runs of ``n`` words, case and accents aside."""
    words = fold(text).split()
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def _shared(a: set, b: set) -> float:
    """How much of the smaller of two sets the other holds: a v2 that adds pages still scores high."""
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def _thing_vectors(all_things: list[Thing], embedder: Embedder, files=None) -> list[list[float]]:
    """Embed ``all_things`` incrementally, reusing cached vectors in ``files`` keyed by
    ``(embedder.model, sha256(thing_text))`` so only new or renamed things hit Voyage."""
    if not all_things:
        return []
    texts = [thing_text(t) for t in all_things]
    if files is None or not (hasattr(files, "read_cache") and hasattr(files, "write_cache")):
        return embedder(texts, query=False)

    cached: dict[str, list[float]] = {}
    try:
        raw = files.read_cache(THING_VECTORS_CACHE)
        if raw:
            loaded = json.loads(gzip.decompress(raw))
            if isinstance(loaded, dict):
                cached = loaded
    except Exception:
        cached = {}

    keys = [f"{embedder.model}:{hashlib.sha256(txt.encode()).hexdigest()[:16]}" for txt in texts]
    missing_idx: list[int] = []
    seen_missing: set[str] = set()
    for i, k in enumerate(keys):
        if k not in cached and k not in seen_missing:
            seen_missing.add(k)
            missing_idx.append(i)
    if missing_idx:
        fresh = embedder([texts[i] for i in missing_idx], query=False)
        for i, vec in zip(missing_idx, fresh):
            cached[keys[i]] = vec
        live_keys = set(keys)
        pruned = {k: v for k, v in cached.items() if k in live_keys}
        try:
            files.write_cache(THING_VECTORS_CACHE, gzip.compress(json.dumps(pruned).encode()))
        except Exception:
            pass
    return [cached[k] for k in keys]


def possible_duplicates(store: Store, embedder: Embedder, files=None) -> dict:
    """What an admin may want to merge or delete (T51); nothing merges by itself.

    ``things``: pairs of one category that the same readers read (only those can merge), with a name
    in common (:func:`fold`) or at least :data:`ALIKE` in meaning. Vectors are cached incrementally
    in ``files`` (when given) keyed by thing text so only new/changed things call Voyage.
    ``items``: pairs whose passages share :data:`SAME_TEXT` of their wording, or whose summaries
    :data:`SAME_SUMMARY` (another version of a report, the PDF and the Word file of one text)."""
    all_things = store.all_things()
    vectors = _thing_vectors(all_things, embedder, files=files)
    groups: dict[tuple, list[tuple[Thing, set[str], list[float]]]] = defaultdict(list)
    for t, v in zip(all_things, vectors):
        groups[(t.category, t.readers())].append((t, {fold(n) for n in (t.name, *t.aliases)} - {""}, _unit(v)))
    things = []
    for group in groups.values():
        # ponytail: every pair of one category, ~0.3 s for 500 things; Atlas Vector Search per thing past ~5,000.
        for (a, na, va), (b, nb, vb) in combinations(group, 2):
            name = min(na & nb, default=None)
            alike = sum(map(operator.mul, va, vb))
            if name or alike >= ALIKE:
                things.append({"a": a, "b": b, "name": name, "alike": round(alike, 3)})
    things.sort(key=lambda p: (p["name"] is None, -p["alike"]))

    items = [i for i in store.open_items("", True, brief=True) if i.state.value in LISTED_STATES]
    text: dict[str, list[str]] = defaultdict(list)
    for p in store.all_passages():
        text[p.item].append(p.text)
    runs = {i.id: (_runs(" ".join(text[i.id]), 5), _runs(i.summary, 3)) for i in items}
    pairs = []
    for a, b in combinations(items, 2):
        shared = _shared(runs[a.id][0], runs[b.id][0])
        summary = _shared(runs[a.id][1], runs[b.id][1])
        if shared >= SAME_TEXT or summary >= SAME_SUMMARY:
            pairs.append({"a": a, "b": b, "text": round(shared, 2), "summary": round(summary, 2)})
    pairs.sort(key=lambda p: -max(p["text"], p["summary"]))
    return {"things": things, "items": pairs}


def _fresh_cache(store: Store) -> tuple[dict | None, bool, tuple[Any, int]]:
    v, rv = store.store_version(), store.rule_version()
    cached = store.get_cache(CACHE_KEY)
    valid = isinstance(cached, dict) and cached.get("schema") == CACHE_SCHEMA
    fresh = bool(valid and cached.get("store_version") == v and cached.get("rule_version") == rv)
    return (cached if valid else None), fresh, (v, rv)


def peek_counts(store: Store) -> tuple[int | None, bool, tuple[Any, int]]:
    """Return ``(cached_count_or_none, is_fresh, version_key)`` without running a scan."""
    cached, fresh, key = _fresh_cache(store)
    count = (len(cached["things"]) + len(cached["items"])) if cached is not None else None
    return count, fresh, key


def claim_refresh(store: Store, key: tuple[Any, int]) -> bool:
    """Single-flight guard per store instance and ``(store_version, rule_version)``."""
    with _LOCK:
        active = _INFLIGHT.setdefault(store, set())
        if key in active:
            return False
        active.add(key)
        return True


def release_refresh(store: Store, key: tuple[Any, int]) -> None:
    with _LOCK:
        if active := _INFLIGHT.get(store):
            active.discard(key)


def _hydrate(store: Store, snap: dict) -> dict:
    """Resolve stored domain IDs back to current :class:`Thing` and :class:`Item` models."""
    thing_ids = list({eid for p in snap["things"] for eid in (p["a"], p["b"])})
    things_by_id = {t.id: t for t in store.things_by_ids(thing_ids)} if thing_ids else {}
    item_ids = {eid for p in snap["items"] for eid in (p["a"], p["b"])}
    items_by_id = ({i.id: i for i in store.open_items("", True, brief=True, _id={"$in": list(item_ids)})}
                   if item_ids else {})
    things = [{"a": things_by_id[p["a"]], "b": things_by_id[p["b"]], "name": p["name"], "alike": p["alike"]}
              for p in snap["things"] if p["a"] in things_by_id and p["b"] in things_by_id]
    items = [{"a": items_by_id[p["a"]], "b": items_by_id[p["b"]], "text": p["text"], "summary": p["summary"]}
             for p in snap["items"] if p["a"] in items_by_id and p["b"] in items_by_id]
    return {"things": things, "items": items}


def cached_duplicates(store: Store, embedder: Embedder, files=None) -> dict:
    """Return duplicate :class:`Thing` and :class:`Item` pairs for the current
    ``(store_version, rule_version)``, recomputing and persisting domain IDs only on cache miss."""
    cached, fresh, (v, rv) = _fresh_cache(store)
    if fresh and cached is not None:
        return _hydrate(store, cached)
    found = possible_duplicates(store, embedder, files=files)
    snap = {
        "schema": CACHE_SCHEMA,
        "store_version": v,
        "rule_version": rv,
        "things": [{"a": p["a"].id, "b": p["b"].id, "name": p["name"], "alike": p["alike"]}
                   for p in found["things"]],
        "items": [{"a": p["a"].id, "b": p["b"].id, "text": p["text"], "summary": p["summary"]}
                  for p in found["items"]],
    }
    store.set_cache(CACHE_KEY, snap)
    return found
