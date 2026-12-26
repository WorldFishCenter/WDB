"""What the knowledge base holds around a text (T27, now a consultation's opening, architecture
§7.1): from the things the text names or is about by meaning (:func:`by_meaning`), read from the
links in the caller's scope without a model, each point citing its items:

* datasets that cover its places and species;
* people and partners linked to what it names;
* other initiatives one or two links away from what it names;
* what the knowledge base does not have: the things it names that no other item mentions, and the
  names it holds no thing for.

An item of kind idea is never evidence (architecture §7), so every idea is left out of every
section; ideas and proposals about the same things, the reader's own included, are listed apart
(:func:`related_ideas`). An empty section is a typed refusal, never filled from another.
"""

from __future__ import annotations

import math
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

from wdb_contract import Answer, Claim, Idea, Route, RouterAnswer, Unanswered, UnansweredCode, merge, refusal
from wdb_store.models import Link, Thing

from . import connections
from .cite import ideas, label
from .route import search_matching_things

SCOPE = "both"
MAX_PEOPLE = 15   # ponytail: the most-connected first; page through the rest if people ask for them
MAX_ITEMS = 3     # items cited per person
MAX_INITIATIVES = 8
# ponytail: an item about more initiatives than this (an overview) says nothing about any one of
# them; a fixed count, measured on one live draft only.
MAX_HUB = 5
WINDOWS = 8       # pieces of a text searched by meaning: one embedding call, one search each

QUESTIONS = {
    "datasets": "Which datasets cover the places and species it names?",
    "people": "Which people and partners worked on what it names?",
    "initiatives": "Which other initiatives connect to what it names, and through what?",
    "gaps": "What does the knowledge base not have on it?",
}


def by_meaning(store, user: str, text: str, embedder, reranker) -> list[Thing]:
    """The things ``text`` is about by meaning, named in it or not: each of :data:`WINDOWS` pieces
    of it searched against the things in scope, kept when the reranker scores them as the router
    keeps a name's nearest thing (:data:`MATCH_FLOOR`)."""
    size = -(-len(text) // WINDOWS) or 1
    pieces = [text[i:i + size] for i in range(0, len(text), size)]
    vectors = embedder(pieces, query=True)

    def _one(pair: tuple[str, list[float]]) -> list[Thing]:
        piece, vector = pair
        return search_matching_things(store, user, SCOPE, piece, vector, reranker)

    found: dict[str, Thing] = {}
    pairs = list(zip(pieces, vectors))
    if len(pairs) <= 1:
        hits = [_one(p) for p in pairs]
    else:
        with ThreadPoolExecutor(max_workers=len(pairs)) as pool:
            futures = [pool.submit(copy_context().run, _one, p) for p in pairs]
            hits = [f.result() for f in futures]
    for group in hits:
        for t in group:
            found.setdefault(t.id, t)
    return list(found.values())


def _section(key: str, mode: str, reason: str, fragment: Answer) -> RouterAnswer:
    return merge(RouterAnswer(question=QUESTIONS[key], routes=[Route(mode=mode, reason=reason)]), fragment)


def _datasets(g: connections.Graph, anchors: list[Thing]) -> Answer:
    q = QUESTIONS["datasets"]
    spots = {t.id: t.name for t in anchors if t.category in ("place", "species")}
    if not spots:
        return refusal(q, "A", UnansweredCode.NO_ENTITY_MATCH, "it names no place or species")
    found: dict[str, list[Link]] = defaultdict(list)
    for lk in g.links:
        if lk.relation == "about" and lk.object in spots and g.items[lk.item].kind == "dataset":
            found[lk.item].append(lk)
    if not found:
        return refusal(q, "A", UnansweredCode.NO_RELATIONSHIP,
                       f"the knowledge base holds no dataset about {', '.join(spots.values())}")
    claims = [Claim(text=f"{label(g.items[i])} covers {', '.join(spots[lk.object] for lk in lks)}",
                    citations=tuple(g.citation(lk) for lk in lks), mode="A")
              for i, lks in found.items()]
    return Answer(claims=claims, associations=[g.association(lk)
                                               for lks in found.values() for lk in lks])


def _people(g: connections.Graph, anchors: list[Thing], who: set[str]) -> Answer:
    """A person or organisation linked to a thing the idea names, or named in an item about one.
    A stated link outranks any number of co-mentions: a few broad items name everyone at once.
    A named thing's parts count as named (architecture §4.4)."""
    ids = set(g.family([t.id for t in anchors]))
    who = who - ids
    direct: dict[str, set[str]] = defaultdict(set)      # person → the idea's things a link joins them to
    named: dict[str, set[str]] = defaultdict(set)       # person → those an item about them also names
    items: dict[str, set[str]] = defaultdict(set)       # person → the items naming them with those
    cites: dict[str, list[Link]] = defaultdict(list)
    about: dict[str, list[Link]] = defaultdict(list)    # item → its about-links
    for lk in g.links:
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
                            citations=tuple(g.citation(lk)
                                            for lk in {lk.id: lk for lk in cites[p]}.values()),
                            mode="A"))
    return Answer(claims=claims, associations=[g.association(lk)
                                               for p in ranked for lk in cites[p]])


def _step(g: connections.Graph, lk: Link) -> str:
    if lk.relation == "about":
        return f"{g.names[lk.subject]} is about {g.names[lk.object]}"
    return f"{g.names[lk.subject]} {lk.relation} {g.names[lk.object]}"


def _initiatives(g: connections.Graph, anchors: list[Thing], projects: set[str]) -> Answer:
    """Projects one or two links from what the text names, not named themselves: the
    connections across initiatives a reader would not find by name. Two links go through one item
    about both, never through a shared thing (a standard, a country: a shape, not a meaning), and
    never through an item about more than :data:`MAX_HUB` projects. The paths start from a named
    thing and its parts, and a named thing's parts and wholes are not other initiatives
    (architecture §4.4)."""
    q = QUESTIONS["initiatives"]
    named = [t.id for t in anchors]
    if not named:
        return refusal(q, "A", UnansweredCode.NO_ENTITY_MATCH, "it names nothing the knowledge base holds")
    whose = {m: a for a, members in connections.families(g, named).items() for m in members}
    ids = set(whose) | set(g.family(named, up=True))
    paths: dict[str, dict[str, tuple[Link, ...]]] = defaultdict(dict)   # initiative → anchor → shortest path
    for m, a in whose.items():
        for la in g.adj[m]:
            x = g.other(la, m)
            if x in projects and x not in ids and len(paths[x].get(a, (la, la))) > 1:
                paths[x][a] = (la,)  # a direct link outranks a path through an item
            if x not in g.items or len({g.other(lk, x) for lk in g.adj[x]} & projects) > MAX_HUB:
                continue
            for lb in g.adj[x]:
                p = g.other(lb, x)
                if p in projects and p not in ids:
                    paths[p].setdefault(a, (la, lb))
    if not paths:
        return refusal(q, "A", UnansweredCode.NO_RELATIONSHIP,
                       "the knowledge base records no other initiative within two links of what it names")
    ranked = sorted(paths, key=lambda p: (-len(paths[p]), min(map(len, paths[p].values())),
                                          g.names[p]))[:MAX_INITIATIVES]
    claims, cited = [], []
    for p in ranked:
        lks = list({lk.id: lk for path in paths[p].values() for lk in path}.values())
        cited += lks
        claims.append(Claim(text="; ".join(dict.fromkeys(_step(g, lk) for lk in lks)),
                            citations=tuple(g.citation(lk) for lk in lks), mode="A"))
    return Answer(claims=claims, associations=[g.association(lk) for lk in cited])


def _gaps(g: connections.Graph, anchors: list[Thing], missing: list[dict]) -> Answer:
    """The things named that only ideas mention, and the names the knowledge base has no thing for."""
    q = QUESTIONS["gaps"]
    if not anchors and not missing:
        return refusal(q, "A", UnansweredCode.NO_ENTITY_MATCH,
                       "WDB found nothing specific it names (a place, species, project, organisation, "
                       "person or dataset), so it cannot say what the knowledge base lacks on it")
    seen = {e for lk in g.links for e in (lk.subject, lk.object)}
    return Answer(unanswered=[
        Unanswered(part=t.name, mode="A", code=UnansweredCode.NO_COVERAGE,
                   detail="the knowledge base holds nothing else about it: only ideas mention it")
        for t in anchors if t.id not in seen] + [
        Unanswered(part=e["as_written"], mode="A", code=UnansweredCode.NO_COVERAGE,
                   detail="the knowledge base holds nothing about it")
        for e in missing])


def link_sections(store, user: str, anchors: list[Thing], missing: list[dict],
                  near: list[Thing] = (), *, graph: connections.Graph | None = None) -> list[RouterAnswer]:
    """Datasets, people, initiatives and gaps for what a text names, read from the links in the
    caller's scope without a model; ideas are never evidence. ``near``: the things it is about by
    meaning without naming them, which widen every section but the gaps."""
    named, anchors = anchors, list({t.id: t for t in [*anchors, *near]}.values())
    g = (graph or connections.load(store, user, SCOPE)).excluding(ideas(store, user, SCOPE))
    all_things = store.things(user, SCOPE, brief=True)
    who = {t.id for t in all_things if t.category in ("person", "organisation")}
    projects = {t.id for t in all_things if t.category == "project"}
    return [
        _section("datasets", "A", "links to the places and species it names", _datasets(g, anchors)),
        _section("people", "A", "links to the things it names", _people(g, anchors, who)),
        _section("initiatives", "A", "projects one or two links from the things it names",
                 _initiatives(g, anchors, projects)),
        _section("gaps", "A", "the things it names that no other item mentions", _gaps(g, named, missing)),
    ]


def related_ideas(store, user: str, anchors: list[Thing], exclude: frozenset[str] = frozenset(),
                  *, graph: connections.Graph | None = None) -> list[Idea]:
    """Every idea and proposal in scope about the things the text names, in one ranking, the reader's
    own marked: each thing it shares with the text counts 1/log(1 + n), n the items in scope naming
    that thing (Adamic-Adar), so a thing nearly every item names counts little and a rare one a lot,
    and one person's many proposals on a common thing push no one out. None is cut: the caller pages.
    Shown as ideas, never evidence (architecture §7), each credited to its authors, else to who added
    it. ``exclude``: the idea being consulted about."""
    names = {t.id: t.name for t in anchors}
    g = graph or connections.load(store, user, SCOPE)
    naming: dict[str, set[str]] = defaultdict(set)   # a thing the text names → the items naming it
    for lk in g.links:
        for e in {lk.subject, lk.object} & names.keys():
            naming[e].add(lk.item)
    shares: dict[str, set[str]] = defaultdict(set)   # idea → the text's things it names
    for e, its in naming.items():
        for i in its:
            if g.items[i].kind == "idea" and i not in exclude:
                shares[i].add(e)
    score = {i: math.fsum(1 / math.log(1 + len(naming[e])) for e in es) for i, es in shares.items()}
    return [Idea(item=it.id, title=it.title, by=", ".join(it.authors) or it.owner_name or "a colleague",
                 shares=tuple(sorted({names[e] for e in shares[it.id]})), own=it.owner == user)
            for it in (g.items[i] for i in sorted(shares, key=lambda i: (-score[i], g.items[i].title)))]
