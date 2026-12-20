"""Steps 5–6, things and links (architecture §5, D10): extract, then match each thing found
against the things already known, then store the item's links.

Matching on arrival reads only what **the item's owner may read**: a thing with the same standard
code is the same thing, and so is one that already holds the mention's name (T51); otherwise the
closest things by meaning are candidates, and Claude decides "same" or "new". Every merge is logged
with enough to undo it, and a private item's names for an organisation thing wait in the log until
the item is approved. This is the canonical-entity guard as code.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import operator
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from itertools import combinations

from wdb_store.models import Item, Link, Merge, Thing
from wdb_store.store import Store

from .describe import LiveDescriber, ReplayDescriber
from .embed import Embedder
from .extract import DEFAULT_MODEL, ExtractError, check, format_blind, prompt, quoted
from .read import is_done, record

CANDIDATES = 5

MATCH_SYSTEM = """\
You keep WorldFish's knowledge base at one record per real-world entity. Each mention below was \
just found in a new item; its candidates are things already known that are close in meaning. For \
each mention, say which candidate is the same real-world entity (the same person, organisation, \
place, project, publication, dataset, species or topic, under any name or language), or "" if \
none is. Two different things that are merely alike (two districts, two species of one genus, a \
project and its funder) are not the same. When unsure, answer ""."""

MATCH_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["decisions"],
    "properties": {"decisions": {"type": "array", "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["mention", "same_as"],
        "properties": {"mention": {"type": "integer"}, "same_as": {"type": "string"}},
    }}},
}


class LiveMatcher(LiveDescriber):
    system, schema, error = MATCH_SYSTEM, MATCH_SCHEMA, ExtractError


class ReplayMatcher(ReplayDescriber):
    error, what = ExtractError, "match"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def thing_text(t: dict | Thing) -> str:
    """What is embedded for a thing: name, category, other names, description."""
    t = t if isinstance(t, dict) else t.model_dump()
    aliases = f"\nAlso: {', '.join(t['aliases'])}" if t["aliases"] else ""
    return f"{t['name']} ({t['category']}){aliases}\n{t['description']}"


def _card(t: dict | Thing) -> dict:
    t = t if isinstance(t, dict) else t.model_dump()
    return {k: t[k] for k in ("category", "name", "aliases", "codes", "description")}


def fold(name: str) -> str:
    """A name with case, accents, punctuation and spacing aside: "peskas.mocambique" is "Peskas Moçambique"."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", plain.casefold()))


def named(things: list[Thing], mention: dict) -> Thing | None:
    """The thing of the mention's category that holds one of its names, as name or alias, unless
    their codes disagree; its own name before an alias, an organisation thing first."""
    keys = {fold(n) for n in (mention["name"], *mention["aliases"])}
    codes = set(mention["codes"])
    hits = [t for t in things if t.category == mention["category"]
            and keys & {fold(n) for n in (t.name, *t.aliases)}
            and not (codes and t.codes and not codes & set(t.codes))]
    return min(hits, key=lambda t: (fold(t.name) not in keys, t.visibility != "org"), default=None)


def match_prompt(mentions: list[dict], candidates: dict[int, list[Thing]]) -> str:
    return json.dumps([{"mention": i, **_card(mentions[i]),
                        "candidates": [{"id": c.id, **_card(c)} for c in cands]}
                       for i, cands in candidates.items()], ensure_ascii=False, indent=1)


def _merge(store: Store, item: Item, thing: Thing, mention: dict, method: str,
           model: str | None) -> None:
    """Fold a mention into ``thing``: its other names and any code no other thing the owner reads
    holds. The store decides whether they join the thing now or at the item's approval."""
    known = {n.casefold() for n in (thing.name, *thing.aliases)}
    aliases = list(dict.fromkeys(n for n in (mention["name"], *mention["aliases"])
                                 if n.casefold() not in known))
    free = [c for c in mention["codes"] if c not in thing.codes
            and all(t.id == thing.id for t in store.things_by_codes(item.owner, [c]))]
    store.merge_thing(Merge(item=item.id, thing=thing.id, mention=mention, method=method, model=model,
                            rule_version=store.rule_version(), at=_now(), aliases=aliases, codes=free))


def things(store: Store, files, item_id: str, extractor, matcher, embedder: Embedder) -> Item:
    """Extract, match and link an item once per content, rule version and models; needs passages."""
    item = store.get_item(item_id)
    models = store.get_setting("models", {})
    rv = store.rule_version()
    want = {"content_hash": item.content_hash, "rule_version": rv,
            "model": models.get("extract", DEFAULT_MODEL),
            "match_model": models.get("match", DEFAULT_MODEL), "embedder": embedder.model}
    if is_done(item, "things", want):
        return item
    if not is_done(item, "passages", {"content_hash": item.content_hash, "rule_version": rv}):
        raise RuntimeError(f"Item {item_id} has no passages under the current rule version.")

    source = prompt(files, item)
    found, extracted_by = extractor(want["model"], item.content_hash, source)
    mentions, relations, dropped = check(found, source)

    # 1. Same standard code, else a name already known → same thing, among what the owner may read.
    known = store.things(item.owner, "both")
    ids: list[str | None] = [None] * len(mentions)
    for i, m in enumerate(mentions):
        if m["codes"] and (hit := store.things_by_codes(item.owner, m["codes"])):
            ids[i] = hit[0].id
            _merge(store, item, hit[0], m, "code", None)
        elif by_name := named(known, m):
            ids[i] = by_name.id
            _merge(store, item, by_name, m, "name", None)

    # 2. Otherwise candidates by meaning, inside what the owner may read, and Claude decides.
    rest = [i for i, t in enumerate(ids) if t is None]
    vectors = dict(zip(rest, embedder([thing_text(mentions[i]) for i in rest], query=False)
                       if rest else []))
    candidates = {i: c for i in rest
                  if (c := store.search_things(item.owner, "both", vectors[i], CANDIDATES))}
    same: dict[int, Thing] = {}
    matched_by = None
    if candidates:
        answer, matched_by = matcher(want["match_model"], item.content_hash,
                                     match_prompt(mentions, candidates))
        for d in answer["decisions"]:
            # An id Claude was not offered for this mention counts as "new".
            offered = {c.id: c for c in candidates.get(d["mention"], [])}
            if d["same_as"] in offered:
                same[d["mention"]] = offered[d["same_as"]]

    # 3. Merge or create. A code claimed earlier in this item is the same thing, and so is a name
    # known now: read again, as an item read at the same time may have made it while Claude decided.
    # ponytail: two runs creating one name in the same instant still make two; Possible duplicates lists them.
    known = store.things(item.owner, "both")
    new: list[Thing] = []
    for i in rest:
        m = mentions[i]
        claimed = next((t for t in new if set(t.codes) & set(m["codes"])), None)
        if i in same:
            ids[i] = same[i].id
            _merge(store, item, same[i], m, "model", matched_by)
        elif claimed:
            ids[i] = claimed.id
            _merge(store, item, claimed, m, "code", None)
        elif by_name := named(known + new, m):
            ids[i] = by_name.id
            _merge(store, item, by_name, m, "name", None)
        else:
            t = Thing(rule_version=rv, category=m["category"], name=m["name"], aliases=m["aliases"],
                      codes=m["codes"], description=m["description"], embedding=vectors[i],
                      owners=[item.owner])
            store.add_things([t])
            new.append(t)
            ids[i] = t.id

    # 4. Links: the item is about each thing; the things relate as the item states.
    passages = store.item_passages(item.id)

    def passage(quote: str) -> str | None:
        return next((p.id for p in passages if quoted(quote, p.text)), None)

    links, about = [], set()
    for i, m in enumerate(mentions):
        if ids[i] not in about:
            about.add(ids[i])
            links.append(Link(rule_version=rv, subject=item.id, relation="about", object=ids[i],
                              quote=m["quote"], passage=passage(m["quote"]), basis="extracted",
                              model=extracted_by))
    for r in relations:
        if ids[r["subject"]] != ids[r["object"]]:
            links.append(Link(rule_version=rv, subject=ids[r["subject"]], relation=r["relation"],
                              object=ids[r["object"]], quote=r["quote"], passage=passage(r["quote"]),
                              basis=r["basis"], model=extracted_by))
    store.replace_links(item.id, links)
    return record(store, item, "things", {**want, "served_by": extracted_by,
                                          "matched_by": matched_by, "dropped": dropped}, {})


def undo_merge(store: Store, embedder: Embedder, merge_id: str, by: str) -> Thing:
    """An admin says a mention is not the thing it was merged into (architecture §5.6): it becomes
    a thing of its own, the names and codes the merge added leave the old thing, and the item's
    links move to the new one. An admin's merge of two things (T51) puts the other thing back.
    Returns the thing that is back on its own."""
    merge = store.get_merge(merge_id)
    if merge is None or merge.undone:
        raise LookupError(f"No merge {merge_id!r} to undo.")
    if merge.method == "admin":
        store.unmerge_things(merge, by, _now())
        return Thing.model_validate(merge.mention)
    if merge.aliases is None:
        raise ValueError("This merge was logged before WDB recorded what it added, so it cannot be "
                         "undone safely; reprocess the item instead.")
    item = store.get_item(merge.item)
    m = merge.mention
    # A code the old thing keeps, or another thing the owner reads holds, stays there: one per code.
    added = set(merge.codes) if merge.applied else set()
    codes = [c for c in m["codes"] if all(t.id == merge.thing and c in added
                                          for t in store.things_by_codes(item.owner, [c]))]
    thing = Thing(rule_version=merge.rule_version, category=m["category"], name=m["name"],
                  aliases=m["aliases"], codes=codes, description=m["description"],
                  embedding=embedder([thing_text(m)], query=False)[0], owners=[item.owner],
                  visibility="org" if item.visibility == "org" else "private")
    store.undo_merge(merge, thing, by, _now())
    return thing


# Possible duplicates (T51), set on the live store 2026-12-19: the twin "Peskas Kenya" things are
# 0.97 alike in meaning, two first names 0.94, so 0.93 lists a few to dismiss by eye; sibling
# repositories' READMEs share 0.49 of their wording and templated dataset summaries 0.85.
ALIKE = 0.93
SAME_TEXT = 0.6
SAME_SUMMARY = 0.9
LISTED_STATES = {"private", "pending", "returned", "org"}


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


THING_VECTORS_CACHE = "thing_vectors.json.gz"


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
        # Prune vectors for things that no longer exist or changed text.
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


def connection_checks(store: Store) -> dict:
    """The D10 switch-over checks over the current rule version (architecture §11): codes one
    reader sees on two things (want 0; two users' private brains may each hold one), things that
    connect two or more items (want more than the old graph's 33), and stored links that break the
    format-blind rule (want 0)."""
    all_things = store.all_things()
    holders: dict[str, list[Thing]] = defaultdict(list)
    for t in all_things:
        for c in t.codes:
            holders[c].append(t)

    def together(a: Thing, b: Thing) -> bool:
        return "org" in (a.visibility, b.visibility) or bool(set(a.owners) & set(b.owners))
    topics = {t.id for t in all_things if t.category == "topic"
              and any(format_blind(n, relation=False) for n in (t.name, *t.aliases))}
    items_of: dict[str, set[str]] = defaultdict(set)
    shape = 0
    for link in store.all_links():
        ends = {link.object} if link.relation == "about" else {link.subject, link.object}
        for end in ends:
            items_of[end].add(link.item)
        if (link.relation != "about" and format_blind(link.relation, relation=True)) or ends & topics:
            shape += 1
    return {"shared_codes": sum(any(together(a, b) for a, b in combinations(ts, 2))
                                for ts in holders.values()),
            "things_connecting_items": sum(len(v) >= 2 for v in items_of.values()),
            "shape_links": shape}
