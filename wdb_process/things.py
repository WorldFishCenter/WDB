"""Steps 5–6, things and links (architecture §5, D10): extract, then match each thing found
against the things already known, then store the item's links.

Matching on arrival reads only what **the item's owner may read**: a thing with the same standard
code is the same thing, and so is one that already holds the mention's name (T51); otherwise the
closest things by meaning are candidates, and Claude decides "same" or "new". A part and its whole
the item states never become one thing (architecture §4.4). Every merge is logged
with enough to undo it, and a private item's names for an organisation thing wait in the log until
the item is approved. This is the canonical-entity guard as code.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from itertools import combinations

from wdb_store.models import Item, Link, Merge, Thing
from wdb_store.store import Store

from .claude import Claude, ClaudeStopped, NoRecording, model
from .describe import build_prompt
from .embed import Embedder
from .extract import (SCHEMA as EXTRACT_SCHEMA, SYSTEM as EXTRACT_SYSTEM, ExtractError, check, format_blind,
                      part_of, prompt, quoted)
from .read import is_done, record

CANDIDATES = 5

MATCH_SYSTEM = """\
You keep WorldFish's knowledge base at one record per real-world entity. Each mention below was \
just found in a new item; its candidates are things already known that are close in meaning. For \
each mention, say which candidate is the same real-world entity (the same person, organisation, \
place, project, publication, dataset, species or topic, under any name or language), or "" if \
none is. Two different things that are merely alike (two districts, two species of one genus, a \
project and its funder) are not the same, nor are a whole and its part (a platform and one country \
deployment, a deployment and its app or pipeline). When unsure, answer ""."""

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


def name_hits(things: list[Thing], mention: dict) -> list[Thing]:
    """Every thing of the mention's category that holds one of its names (as name or alias) and
    whose standard codes do not disagree with the mention's."""
    keys = {fold(n) for n in (mention["name"], *mention["aliases"])} - {""}
    codes = set(mention["codes"])
    return [t for t in things if t.category == mention["category"]
            and keys & {fold(n) for n in (t.name, *t.aliases)}
            and not (codes and t.codes and not codes & set(t.codes))]


def named(things: list[Thing], mention: dict) -> Thing | None:
    """An unambiguous name match safe to merge without asking Claude.

    - Multiple matching things (homonyms such as Pemba in Mozambique vs Pemba Island in Zanzibar)
      return ``None`` so Claude disambiguates using descriptions.
    - For ``place``, ``person`` and ``project`` mentions without a confirming standard code, an
      alias-only match also returns ``None`` so Claude checks descriptions rather than blind-merging
      homonyms, or a part that holds its whole's name (architecture §4.4).
    """
    hits = name_hits(things, mention)
    if len(hits) != 1:
        return None
    (hit,) = hits
    codes = set(mention["codes"])
    if mention["category"] in ("place", "person", "project") and not (codes & set(hit.codes)):
        if fold(mention["name"]) != fold(hit.name):
            return None
    return hit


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


def things(store: Store, files, item_id: str, claude: Claude, embedder: Embedder,
           *, force: bool = False) -> Item:
    """Extract, match and link an item once per content, rule version and models, or again with
    ``force``; needs passages."""
    item = store.get_item(item_id)
    rv = store.rule_version()
    want = {"content_hash": item.content_hash, "rule_version": rv,
            "model": model(store, "extract"),
            "match_model": model(store, "match"), "embedder": embedder.model}
    if not force and is_done(item, "things", want):
        return item
    if not is_done(item, "passages", {"content_hash": item.content_hash, "rule_version": rv}):
        raise RuntimeError(f"Item {item_id} has no passages under the current rule version.")

    source = prompt(item, build_prompt(files, item))
    try:
        extracted = claude.json("extract", item.content_hash, system=EXTRACT_SYSTEM,
                                messages=[{"role": "user", "content": source}],
                                schema=EXTRACT_SCHEMA, max_tokens=16000, effort="medium",
                                fallback=True)
    except (ClaudeStopped, NoRecording) as exc:
        raise ExtractError(str(exc)) from None
    found, extracted_by = extracted.data, extracted.model
    mentions, relations, dropped = check(found, source)

    # 1. Same standard code, else a name already known → same thing, among what the owner may read.
    # Merges wait until every mention is placed (step 4): mention → (thing, method, model).
    known = store.things(item.owner, "both")
    ids: list[str | None] = [None] * len(mentions)
    merges: dict[int, tuple[Thing, str, str | None]] = {}
    for i, m in enumerate(mentions):
        if m["codes"] and (hit := store.things_by_codes(item.owner, m["codes"])):
            ids[i] = hit[0].id
            merges[i] = (hit[0], "code", None)
        elif by_name := named(known, m):
            ids[i] = by_name.id
            merges[i] = (by_name, "name", None)

    # 2. Otherwise candidates by name-hits (for disambiguating homonyms/aliases) plus meaning,
    # inside what the owner may read, and Claude decides.
    rest = [i for i, t in enumerate(ids) if t is None]
    vectors = dict(zip(rest, embedder([thing_text(mentions[i]) for i in rest], query=False)
                       if rest else []))
    candidates: dict[int, list[Thing]] = {}
    for i in rest:
        by_name = name_hits(known, mentions[i])
        by_vec = store.search_things(item.owner, "both", vectors[i], CANDIDATES)
        merged_cands = list({t.id: t for t in (*by_name, *by_vec)}.values())
        if merged_cands:
            candidates[i] = merged_cands
    same: dict[int, Thing] = {}
    matched_by = None
    if candidates:
        try:
            matched = claude.json("match", item.content_hash, system=MATCH_SYSTEM,
                                  messages=[{"role": "user", "content": match_prompt(mentions, candidates)}],
                                  schema=MATCH_SCHEMA, max_tokens=16000, effort="medium",
                                  fallback=True)
        except (ClaudeStopped, NoRecording) as exc:
            raise ExtractError(str(exc)) from None
        answer, matched_by = matched.data, matched.model
        for d in answer["decisions"]:
            # An id Claude was not offered for this mention counts as "new".
            offered = {c.id: c for c in candidates.get(d["mention"], [])}
            if d["same_as"] in offered:
                same[d["mention"]] = offered[d["same_as"]]

    # 3. Merge or create. A code claimed earlier in this item is the same thing, and so is a name
    # known now (excluding candidates Claude already saw and rejected): read again, as an item read
    # at the same time may have made it while Claude decided.
    # ponytail: two runs creating one name in the same instant still make two; Possible duplicates lists them.
    known = store.things(item.owner, "both")
    new: list[Thing] = []

    def create(i: int) -> str:
        m = mentions[i]
        vector = vectors[i] if i in vectors else embedder([thing_text(m)], query=False)[0]
        t = Thing(rule_version=rv, category=m["category"], name=m["name"], aliases=m["aliases"],
                  codes=m["codes"], description=m["description"], embedding=vector, owners=[item.owner])
        store.add_things([t])
        new.append(t)
        return t.id

    for i in rest:
        m = mentions[i]
        claimed = next((t for t in new if set(t.codes) & set(m["codes"])), None)
        rejected = {c.id for c in candidates.get(i, ())}
        unseen = [t for t in (*known, *new) if t.id not in rejected]
        if i in same:
            ids[i] = same[i].id
            merges[i] = (same[i], "model", matched_by)
        elif claimed:
            ids[i] = claimed.id
            merges[i] = (claimed, "code", None)
        elif by_name := named(unseen, m):
            ids[i] = by_name.id
            merges[i] = (by_name, "name", None)
        else:
            ids[i] = create(i)

    # 4. A part and its whole the item states are never one thing (architecture §4.4): the one merged
    # into the other's thing is a thing of its own, the part when both were merged into a known one.
    for r in relations:
        s, o = r["subject"], r["object"]
        if ids[s] == ids[o] and part_of(r["relation"], mentions[s]["category"], mentions[o]["category"]):
            moved = s if s in merges else o
            del merges[moved]
            ids[moved] = create(moved)
    for i, (thing, method, by) in merges.items():
        _merge(store, item, thing, mentions[i], method, by)

    # 5. Links: the item is about each thing; the things relate as the item states.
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
