"""Possible duplicates and versioned duplicate-scan caching (architecture §6, T51).

Nothing merges by itself: an admin reviews candidate thing and item pairs, merges real duplicates,
or dismisses false positives ("Not duplicates — keep both"). The Atlas cache stores only domain IDs,
scores and optional LLM reasons (``schema == 3``), never HTTP-serialized dicts; legacy entries
without ``schema == 3`` are treated as a cache miss and recomputed cleanly.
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

from .claude import Claude, ClaudeStopped, NoRecording
from .embed import Embedder
from .things import fold, thing_text

# Possible duplicates (T51):
# - Exact canonical name match (with non-disagreeing codes) enters the candidate shortlist.
# - Alias-only overlap requires ALIAS_ALIKE so homonyms ("Pemba" MZ vs "Pemba Island" TZ at 0.74)
#   and parent/child or method/application alias leaks (0.78) are filtered out early, while sibling
#   country components ("Peskas Kenya data pipeline" vs "Peskas Kenya" at 0.84) still reach review.
# - Meaning-only overlap (no shared name) requires ALIKE (0.93).
ALIKE = 0.93
ALIAS_ALIKE = 0.80
SAME_TEXT = 0.6
SAME_SUMMARY = 0.9
LISTED_STATES = {"private", "pending", "returned", "org"}
THING_VECTORS_CACHE = "thing_vectors.json.gz"
CACHE_KEY = "duplicates"
CACHE_SCHEMA = 3

REVIEW_SYSTEM = """\
You review candidate duplicate entity pairs for WorldFish's knowledge base. Each pair has two \
existing records (A and B) with their category, name, aliases, standard codes, and description.
For each pair, decide whether A and B are genuinely the SAME real-world entity (duplicate=true) \
or two DIFFERENT real-world entities (duplicate=false), and give a short plain-English reason \
(one brief clause, e.g. "Same country deployment (pipeline and dashboard)" or "Different countries: \
Mozambique vs Zanzibar").

Rules:
- Homonyms are NEVER duplicates: two different places or people with the same name in different \
countries or regions (e.g. Pemba in Mozambique vs Pemba Island in Zanzibar) -> duplicate=false.
- A parent/umbrella platform vs one specific country deployment (e.g. global Peskas vs Peskas \
Timor-Leste) -> duplicate=false.
- A general method or concept vs a specific domain application that uses it (e.g. Linear \
programming vs Least-cost feed formulation) -> duplicate=false.
- Distinct technical components of the SAME country-level project deployment (e.g. "Peskas Kenya \
data pipeline" and "Peskas Kenya" dashboard, or a repository name and its project name for the \
same tool like "coasts" and "Peskas Coasts") -> duplicate=true, so the country deployment is one \
record while keeping all its elements and aliases visible.
- The same person, organisation, place, species, or topic under different spellings, languages, \
abbreviations, or code formats -> duplicate=true.
- When unsure whether two records are truly the same entity, set duplicate=false."""

REVIEW_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["decisions"],
    "properties": {"decisions": {"type": "array", "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["pair", "duplicate", "reason"],
        "properties": {
            "pair": {"type": "integer"},
            "duplicate": {"type": "boolean"},
            "reason": {"type": "string"},
        },
    }}},
}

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


def _codes_disagree(a: Thing, b: Thing) -> bool:
    """True when both things hold standard codes and share none (e.g. two different countries)."""
    return bool(a.codes and b.codes and not (set(a.codes) & set(b.codes)))


def _card(t: Thing) -> dict:
    return {"category": t.category, "name": t.name, "aliases": t.aliases,
            "codes": t.codes, "description": t.description}


def _review_things(candidates: list[dict], claude: Claude | None) -> list[dict]:
    """Filter candidate thing pairs with one cached Claude call when available, keeping genuine
    duplicates with a short plain-English reason. Offline / unrecorded falls back to ``candidates``."""
    if not candidates or claude is None:
        return candidates
    payload = [{"pair": i, "a": _card(p["a"]), "b": _card(p["b"])} for i, p in enumerate(candidates)]
    key = hashlib.sha256(
        ",".join(f"{min(p['a'].id, p['b'].id)}:{max(p['a'].id, p['b'].id)}" for p in candidates).encode()
    ).hexdigest()[:16]
    try:
        out = claude.json(
            "duplicates", key, system=REVIEW_SYSTEM, schema=REVIEW_SCHEMA,
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=1)}],
            max_tokens=8000, effort="low", fallback=True,
        ).data
    except (NoRecording, ClaudeStopped):
        return candidates
    decisions = {d["pair"]: d for d in out.get("decisions", []) if isinstance(d.get("pair"), int)}
    kept = []
    for i, p in enumerate(candidates):
        d = decisions.get(i)
        if d is None:
            kept.append(p)
        elif d.get("duplicate"):
            kept.append({**p, "reason": (d.get("reason") or "").strip()})
    return kept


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


def possible_duplicates(store: Store, embedder: Embedder, files=None,
                        claude: Claude | None = None) -> dict:
    """What an admin may want to merge, delete, or dismiss (T51); nothing merges by itself.

    ``things``: pairs that the same readers read (only those can merge), excluding pairs whose
    standard codes disagree, selected by exact canonical name, alias overlap at
    :data:`ALIAS_ALIKE`, or meaning at :data:`ALIKE`, then optionally verified by Claude so
    homonyms and parent/child records are filtered out. Across categories only the same name is
    listed, first and unverified (T56).
    ``items``: pairs whose passages share :data:`SAME_TEXT` of their wording, or whose summaries
    :data:`SAME_SUMMARY` (another version of a report, the PDF and the Word file of one text)."""
    all_things = store.all_things()
    vectors = _thing_vectors(all_things, embedder, files=files)
    groups: dict[tuple, list[tuple[Thing, str, set[str], list[float]]]] = defaultdict(list)
    named: dict[tuple, list[tuple[Thing, str, set[str], list[float]]]] = defaultdict(list)
    for t, v in zip(all_things, vectors):
        canon = fold(t.name)
        entry = (t, canon, {fold(n) for n in (t.name, *t.aliases)} - {""}, _unit(v))
        groups[(t.category, t.readers())].append(entry)
        if canon:
            named[(canon, t.readers())].append(entry)
    # ponytail: every pair of one category, ~0.3 s for 500 things; Atlas Vector Search per thing past ~5,000.
    pairs = [p for group in groups.values() for p in combinations(group, 2)]
    # Across categories only the same name: extraction can file one entity as a project and a dataset (T56).
    pairs += [(x, y) for group in named.values() for x, y in combinations(group, 2)
              if x[0].category != y[0].category]
    things = []
    for (a, ca, na, va), (b, cb, nb, vb) in pairs:
        if _codes_disagree(a, b):
            continue
        same_canonical = bool(ca) and ca == cb
        name = min(na & nb, default=None)
        alike = sum(map(operator.mul, va, vb))
        if same_canonical or (name is not None and alike >= ALIAS_ALIKE) or alike >= ALIKE:
            things.append({"a": a, "b": b, "name": name, "alike": round(alike, 3), "reason": ""})
    things.sort(key=lambda p: (p["name"] is None, -p["alike"]))
    # The review reads another category as another entity, so a name found under two goes to the admin as is.
    across = [p for p in things if p["a"].category != p["b"].category]
    things = across + _review_things([p for p in things if p["a"].category == p["b"].category], claude)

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
    """Return ``(cached_count_or_none, is_fresh, version_key)`` excluding dismissed pairs, without
    running a scan."""
    cached, fresh, key = _fresh_cache(store)
    if cached is None:
        return None, fresh, key
    dismissed = store.dismissed_pair_keys()
    things_n = sum(1 for p in cached["things"] if Store.pair_key("thing", p["a"], p["b"]) not in dismissed)
    items_n = sum(1 for p in cached["items"] if Store.pair_key("item", p["a"], p["b"]) not in dismissed)
    return things_n + items_n, fresh, key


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
    """Resolve stored domain IDs back to current :class:`Thing` and :class:`Item` models,
    excluding pairs an admin dismissed."""
    dismissed = store.dismissed_pair_keys()
    raw_things = [p for p in snap["things"] if Store.pair_key("thing", p["a"], p["b"]) not in dismissed]
    raw_items = [p for p in snap["items"] if Store.pair_key("item", p["a"], p["b"]) not in dismissed]
    thing_ids = list({eid for p in raw_things for eid in (p["a"], p["b"])})
    things_by_id = {t.id: t for t in store.things_by_ids(thing_ids)} if thing_ids else {}
    item_ids = {eid for p in raw_items for eid in (p["a"], p["b"])}
    items_by_id = ({i.id: i for i in store.open_items("", True, brief=True, item_ids=item_ids)}
                   if item_ids else {})
    things = [{"a": things_by_id[p["a"]], "b": things_by_id[p["b"]], "name": p["name"],
               "alike": p["alike"], "reason": p.get("reason", "")}
              for p in raw_things if p["a"] in things_by_id and p["b"] in things_by_id]
    items = [{"a": items_by_id[p["a"]], "b": items_by_id[p["b"]], "text": p["text"], "summary": p["summary"]}
             for p in raw_items if p["a"] in items_by_id and p["b"] in items_by_id]
    return {"things": things, "items": items}


def cached_duplicates(store: Store, embedder: Embedder, files=None,
                      claude: Claude | None = None) -> dict:
    """Return non-dismissed duplicate :class:`Thing` and :class:`Item` pairs for the current
    ``(store_version, rule_version)``, recomputing and persisting domain IDs only on cache miss."""
    cached, fresh, (v, rv) = _fresh_cache(store)
    if fresh and cached is not None:
        return _hydrate(store, cached)
    found = possible_duplicates(store, embedder, files=files, claude=claude)
    snap = {
        "schema": CACHE_SCHEMA,
        "store_version": v,
        "rule_version": rv,
        "things": [{"a": p["a"].id, "b": p["b"].id, "name": p["name"], "alike": p["alike"],
                    "reason": p.get("reason", "")}
                   for p in found["things"]],
        "items": [{"a": p["a"].id, "b": p["b"].id, "text": p["text"], "summary": p["summary"]}
                  for p in found["items"]],
    }
    store.set_cache(CACHE_KEY, snap)
    return _hydrate(store, snap)
