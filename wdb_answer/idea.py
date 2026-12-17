"""Check my idea (roadmap T27, architecture §7): what the knowledge base offers to make an idea real.

The idea's own links (``idea —about→ thing``, found when it was processed) name what it is about;
each section reads from there, in the caller's scope, and cites its items:

* work done before, and what happened: passages (Mode B), asked about the idea;
* datasets that cover its places and species: the links, no model;
* people and partners who worked on it: the links, no model;
* what the knowledge base does not have: the things it names that no other item mentions.

An item of kind idea is never evidence (architecture §7), so every idea is left out of every
section. An empty section is a typed refusal, never filled from another.
"""

from __future__ import annotations

from collections import defaultdict

from wdb_contract import Answer, Claim, Route, RouterAnswer, Unanswered, UnansweredCode, merge, refusal
from wdb_store.models import Item, Link, Thing

from . import Backends, connections, passages
from .cite import label

SCOPE = "both"
MAX_PEOPLE = 15   # ponytail: the most-connected first; page through the rest if people ask for them
MAX_ITEMS = 3     # items cited per person

QUESTIONS = {
    "before": "What work has been done before on this idea, and what happened?",
    "datasets": "Which datasets cover the places and species this idea names?",
    "people": "Which people and partners worked on what this idea names?",
    "gaps": "What does the knowledge base not have on this idea?",
}


def _section(key: str, mode: str, reason: str, fragment: Answer) -> RouterAnswer:
    return merge(RouterAnswer(question=QUESTIONS[key], routes=[Route(mode=mode, reason=reason)]), fragment)


def _datasets(g: connections.Graph, links: list[Link], anchors: list[Thing]) -> Answer:
    q = QUESTIONS["datasets"]
    spots = {t.id: t.name for t in anchors if t.category in ("place", "species")}
    if not spots:
        return refusal(q, "A", UnansweredCode.NO_ENTITY_MATCH, "the idea names no place or species")
    found: dict[str, list[Link]] = defaultdict(list)
    for lk in links:
        if lk.relation == "about" and lk.object in spots and g.items[lk.item].kind == "dataset":
            found[lk.item].append(lk)
    if not found:
        return refusal(q, "A", UnansweredCode.NO_RELATIONSHIP,
                       f"the knowledge base holds no dataset about {', '.join(spots.values())}")
    claims = [Claim(text=f"{label(g.items[i])} covers {', '.join(spots[lk.object] for lk in lks)}",
                    citations=tuple(connections._citation(g, lk) for lk in lks), mode="A")
              for i, lks in found.items()]
    return Answer(claims=claims, associations=[connections._association(g, lk)
                                               for lks in found.values() for lk in lks])


def _people(g: connections.Graph, links: list[Link], anchors: list[Thing], who: set[str]) -> Answer:
    """A person or organisation linked to a thing the idea names, or named in an item about one.
    A stated link outranks any number of co-mentions: a few broad items name everyone at once."""
    ids = {t.id for t in anchors}
    who = who - ids
    direct: dict[str, set[str]] = defaultdict(set)      # person → the idea's things a link joins them to
    named: dict[str, set[str]] = defaultdict(set)       # person → those an item about them also names
    items: dict[str, set[str]] = defaultdict(set)       # person → the items naming them with those
    cites: dict[str, list[Link]] = defaultdict(list)
    about: dict[str, list[Link]] = defaultdict(list)    # item → its about-links
    for lk in links:
        if lk.relation == "about":
            about[lk.item].append(lk)
        elif {lk.subject, lk.object} & ids and {lk.subject, lk.object} & who:
            p, a = (lk.subject, lk.object) if lk.subject in who else (lk.object, lk.subject)
            direct[p].add(a)
            cites[p].append(lk)
    for item, lks in about.items():
        met = [lk for lk in lks if lk.object in ids]
        if not met:
            continue
        for lk in (lk for lk in lks if lk.object in who):
            named[lk.object] |= {m.object for m in met}
            items[lk.object].add(item)
            if len(items[lk.object]) <= MAX_ITEMS:
                cites[lk.object] += [lk, met[0]]
    people = direct.keys() | named.keys()
    if not people:
        names = ", ".join(t.name for t in anchors)
        return refusal(QUESTIONS["people"], "A", UnansweredCode.NO_RELATIONSHIP,
                       f"the knowledge base records no person or organisation linked to {names}")
    ranked = sorted(people, key=lambda p: (-len(direct[p]), -len(direct[p] | named[p]), -len(items[p]),
                                           g.names[p]))[:MAX_PEOPLE]
    claims = []
    for p in ranked:
        parts = list(dict.fromkeys(f"{g.names[lk.subject]} {lk.relation} {g.names[lk.object]}"
                                   for lk in cites[p] if lk.relation != "about"))
        if n := len(items[p]):
            parts.append(f"{'' if parts else g.names[p] + ' is '}named in {n} item{'s' if n != 1 else ''} "
                         f"about {', '.join(sorted(g.names[a] for a in named[p]))}")
        claims.append(Claim(text="; ".join(parts),
                            citations=tuple(connections._citation(g, lk)
                                            for lk in {lk.id: lk for lk in cites[p]}.values()),
                            mode="A"))
    return Answer(claims=claims, associations=[connections._association(g, lk)
                                               for p in ranked for lk in cites[p]])


def _gaps(links: list[Link], anchors: list[Thing], missing: list[dict]) -> Answer:
    """The things named that only ideas mention, and the names the knowledge base has no thing for."""
    q = QUESTIONS["gaps"]
    if not anchors and not missing:
        return refusal(q, "A", UnansweredCode.NO_ENTITY_MATCH,
                       "WDB found nothing specific the idea names (a place, species, project, organisation, "
                       "person or dataset), so it cannot say what the knowledge base lacks on it")
    seen = {e for lk in links for e in (lk.subject, lk.object)}
    return Answer(unanswered=[
        Unanswered(part=t.name, mode="A", code=UnansweredCode.NO_COVERAGE,
                   detail="the knowledge base holds nothing else about it: only ideas mention it")
        for t in anchors if t.id not in seen] + [
        Unanswered(part=e["as_written"], mode="A", code=UnansweredCode.NO_COVERAGE,
                   detail="the knowledge base holds nothing about it")
        for e in missing])


def link_sections(store, user: str, anchors: list[Thing], missing: list[dict],
                  ideas: frozenset[str]) -> list[RouterAnswer]:
    """Datasets, people and gaps for what a text names, read from the links in the caller's scope
    without a model; the items in ``ideas`` are never evidence."""
    g = connections.load(store, user, SCOPE)
    links = [lk for lk in g.links if lk.item not in ideas]
    who = {t.id for t in store.things(user, SCOPE, category={"$in": ["person", "organisation"]})}
    return [
        _section("datasets", "A", "links to the places and species it names", _datasets(g, links, anchors)),
        _section("people", "A", "links to the things it names", _people(g, links, anchors, who)),
        _section("gaps", "A", "the things it names that no other item mentions", _gaps(links, anchors, missing)),
    ]


def check(idea: Item, user: str, b: Backends) -> list[RouterAnswer]:
    """The four sections for ``idea``, from what ``user`` may read: before, datasets, people, gaps."""
    store = b.store
    ideas = frozenset({i.id for i in store.items(user, SCOPE, kind="idea")} | {idea.id})
    named = [lk.object for lk in store.item_links(idea.id) if lk.relation == "about"]
    anchors = store.things(user, SCOPE, _id={"$in": named})

    q = f"{QUESTIONS['before']}\n\n{idea.title}\n{idea.summary or idea.text or ''}".strip()
    before = passages.answer(store, user, SCOPE, q, anchors, [], b.embedder, b.reranker, b.writer,
                             exclude=ideas)
    before = Answer(claims=before.claims, unanswered=[
        Unanswered(part=QUESTIONS["before"], mode=u.mode, code=u.code, detail=u.detail)
        for u in before.unanswered])
    return [_section("before", "B", "passages, ideas left out", before),
            *link_sections(store, user, anchors, [], ideas)]
