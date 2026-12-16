"""Steps 5–6, things and links (architecture §5, D10): extract, then match each thing found
against the things already known, then store the item's links.

Matching on arrival reads only what **the item's owner may read**: a thing with the same standard
code is the same thing; otherwise the closest things by meaning are candidates, and Claude decides
"same" or "new". Every merge is logged with enough to undo it, and a private item's names for an
organisation thing wait in the log until the item is approved. This is the canonical-entity guard
as code.
"""

from __future__ import annotations

import json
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

    # 1. Same standard code → same thing, among what the owner may read.
    ids: list[str | None] = [None] * len(mentions)
    for i, m in enumerate(mentions):
        if m["codes"] and (hit := store.things_by_codes(item.owner, m["codes"])):
            ids[i] = hit[0].id
            _merge(store, item, hit[0], m, "code", None)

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

    # 3. Merge or create. A code claimed earlier in this item is the same thing.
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
    links move to the new one. Returns the new thing."""
    merge = store.get_merge(merge_id)
    if merge is None or merge.undone:
        raise LookupError(f"No merge {merge_id!r} to undo.")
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
