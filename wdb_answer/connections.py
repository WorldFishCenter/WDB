"""Connections, Mode A (architecture §7): the links in scope read into a small in-memory graph of
things and items, a subgraph around the things the question names, and one Claude reasoning call
over it. Every cited link is mechanically checked (C1 soundness, C2 confidence fidelity, C3
inferred-flag fidelity) before the answer is surfaced; a failed check falls back to listing the
links. No path between the named things is a verified negative, decided without a model."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from wdb_contract import Answer, CitationA, Claim, UnansweredCode, refusal
from wdb_process.claude import Claude, NoRecording
from wdb_process.extract import part_of
from wdb_store.models import Item, Link, Scope, Thing
from wdb_store.store import Store

from .cite import RULES, ideas, label, source_name

MAX_EDGES = 150  # the links the connector returns (wdb_mcp): its tool output stays small
# The links the reasoner reads about one named thing, its parts included. Between several it reads
# the paths between them, cut at MAX_EDGES: more links there drew it from the path asked about (T57).
# ponytail: one count, measured on the largest whole (Peskas: 575 links with its parts); pick parts'
# links by the question if a whole outgrows it.
REASONER_EDGES = 450

NOTE = """The links below were extracted from the items in the knowledge base; [INFERRED] links are concluded, not stated.
If the things the question names meet only through a generic shared thing (a country, an organisation, a broad topic) or a whole they are both parts of, set connected to false.
""" + RULES

SYSTEM_PROMPT = """\
You are the Mode-A reasoner for WorldFish's shared knowledge graph (WDB). You are given a \
SUBGRAPH (a node list + a typed edge list) that was deterministically extracted around the \
question's entities, plus the QUESTION. Answer the question by reasoning over that subgraph.

BINDING HONESTY RULES (a real Mode-A answer must obey all of these):
1. Reason ONLY over the nodes and edges listed in the SUBGRAPH. Do NOT use any outside \
knowledge about these entities, and do NOT assume an edge that is not listed.
2. Every relationship you assert in your answer MUST correspond to a specific edge in the \
SUBGRAPH. Put each one in `cited_edges` exactly as listed (source, relation, target, \
confidence). If you cannot back a statement with a listed edge, do not make the statement.
3. NEVER assert a connection that is not an edge in the SUBGRAPH. Do not invent a path, a \
rationale, or an intermediate link that the edge list does not contain.
4. An edge tagged INFERRED is the graph-builder's plausible GUESS, not a stated fact. When a \
relationship you assert rests on an INFERRED edge, you MUST flag it as inferred/uncertain in \
your prose AND list that edge in `inferred_flags`. Prefer EXTRACTED edges; discount INFERRED ones.
5. If the SUBGRAPH contains no edge (and no path) connecting two entities the question asks \
about, say plainly that the graph records NO connection between them. Set `connected` to false \
and leave `cited_edges` empty. Do NOT manufacture a relationship from a shared parent \
organization, a shared generic concept, or your own knowledge.
6. Describe each edge NO MORE STRONGLY than its relation and rationale warrant. Two initiatives \
that meet only through a GENERIC shared hub (e.g. both reference "WorldFish", "Fish nutrition", \
"Aquaculture") are NOT "sharing data" or "partnering" — say explicitly that they connect only \
through a generic shared concept and decline to call it a substantive relationship. Reserve words \
like "shares", "partnership", or "feeds into" for edges whose relation/rationale actually states \
that (a shared dataset, one tool documented by another, the same site/species/measurement \
subject). Name the substantive connections; do not upgrade a generic co-occurrence into one.
7. A "part of" edge says its source is a part of its target (a country deployment of a platform, \
a pipeline or an app of a deployment), and the subgraph holds the parts of the things the question \
names. What an edge records about a part is recorded about that part: name the part, and do not \
state it of the whole as if the whole did it directly. Two things that are both parts of one \
whole meet through a shared parent (rule 5): they are not connected unless another edge joins them.

Return ONE JSON object with keys:
  answer        : your prose answer (explain the relationship, grounded only in the edges)
  connected     : true if the subgraph connects the question's entities, false if not
  cited_edges   : [{source, relation, target, confidence}] — one per asserted connection, \
copied verbatim from the SUBGRAPH edge list
  inferred_flags: the subset of cited_edges (same dicts) whose confidence is INFERRED
"""

_EDGE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "source": {"type": "string"},
        "relation": {"type": "string"},
        "target": {"type": "string"},
        "confidence": {"type": "string"},
    },
    "required": ["source", "relation", "target", "confidence"],
}

RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "answer": {"type": "string"},
        "connected": {"type": "boolean"},
        "cited_edges": {"type": "array", "items": _EDGE_SCHEMA},
        "inferred_flags": {"type": "array", "items": _EDGE_SCHEMA},
    },
    "required": ["answer", "connected", "cited_edges", "inferred_flags"],
}


def stated(link: Link) -> bool:
    """A curated link is stated by the person who added it, as an extracted one is by its item."""
    return link.basis != "inferred"


def said(link: Link) -> str:
    """What supports a link: its quote, or a curated link's note with who added it and when."""
    if link.basis == "curated":
        return f"Curated by {link.author_name or link.author}, {link.at[:10]}: {link.note}"
    return link.quote


def _confidence(link: Link) -> str:
    return "EXTRACTED" if stated(link) else "INFERRED"


@dataclass
class Graph:
    links: list[Link]
    names: dict[str, str]          # thing or item id → what a reader calls it
    items: dict[str, Item]
    categories: dict[str, str] = field(default_factory=dict)   # thing id → its category
    adj: dict[str, list[Link]] = field(default_factory=lambda: defaultdict(list))

    def __post_init__(self) -> None:
        for link in self.links:
            self.adj[link.subject].append(link)
            self.adj[link.object].append(link)

    @staticmethod
    def other(link: Link, node: str) -> str:
        return link.object if link.subject == node else link.subject

    def excluding(self, item_ids: frozenset[str]) -> Graph:
        """Return a view of this graph with links from ``item_ids`` omitted."""
        if not item_ids:
            return self
        return Graph([lk for lk in self.links if lk.item not in item_ids], self.names, self.items,
                     self.categories)

    def is_part(self, link: Link) -> bool:
        return part_of(link.relation, self.categories.get(link.subject, ""),
                       self.categories.get(link.object, ""))

    def part_links(self, ids: list[str], *, up: bool = False, within: set[str] | None = None) -> list[Link]:
        """The "part of" links below ``ids`` (above them, with ``up``) at any depth, inside
        ``within`` when given; a loop ends (architecture §4.4)."""
        out, todo, seen = [], list(ids), set(ids)
        while todo:
            x = todo.pop(0)
            for lk in self.adj[x]:
                if not self.is_part(lk) or (lk.subject if up else lk.object) != x:
                    continue
                y = lk.object if up else lk.subject
                if within is None or y in within:
                    out.append(lk)
                    if y not in seen:
                        seen.add(y)
                        todo.append(y)
        return out

    def family(self, ids: list[str], *, up: bool = False) -> list[str]:
        """``ids`` and the things below them (above, with ``up``) through "part of", nearest first."""
        return list(dict.fromkeys([*ids, *(lk.object if up else lk.subject
                                           for lk in self.part_links(ids, up=up))]))

    def citation(self, link: Link) -> CitationA:
        item = self.items[link.item]
        return CitationA(source_file=source_name(item), note=said(link),
                         subject=self.names[link.subject], relation=link.relation,
                         object=self.names[link.object], confidence=_confidence(link),
                         item=item.id, title=item.title, as_of=item.as_of)

    def association(self, link: Link) -> dict:
        return {"source": self.names[link.subject], "relation": link.relation,
                "target": self.names[link.object], "confidence": _confidence(link),
                "source_file": source_name(self.items[link.item])}


def load(store: Store, user: str, scope: Scope, exclude: frozenset[str] = frozenset()) -> Graph:
    items = {i.id: i for i in store.items(user, scope, brief=True) if i.id not in exclude}
    things = store.things(user, scope, brief=True)
    names = {t.id: t.name for t in things} | {i: label(it) for i, it in items.items()}
    links = [lk for lk in store.links(user, scope)
             if lk.subject in names and lk.object in names and lk.item in items]
    return Graph(links, names, items, {t.id: t.category for t in things})


def families(g: Graph, anchors: list[str]) -> dict[str, list[str]]:
    """Each named thing with its parts at any depth (architecture §4.4), less the family of another
    named thing below it, so "Peskas and Peskas Kenya" meet on the link between them."""
    fam = {a: g.family([a]) for a in anchors}
    for a in anchors:
        for b in anchors:
            if b != a and b in fam[a]:
                below = set(fam[b]) - {a}
                fam[a] = [x for x in fam[a] if x not in below]
    return fam


def direct(g: Graph, anchors: list[str], links: list[Link]) -> bool:
    """A link joins two named things directly: one or its part to another or its part."""
    whose = {m: a for a, members in families(g, anchors).items() for m in members}
    return any(lk.subject in whose and lk.object in whose and whose[lk.subject] != whose[lk.object]
               for lk in links)


def subgraph(g: Graph, anchors: list[str], cap: int = MAX_EDGES) -> list[Link]:
    """One thing: its links and its parts'. Several: the links between each pair's families (a thing
    and its parts), directly or through one thing or item between them (two things one item is
    about are connected through that item), with the "part of" links that tie each part met to the
    named thing. When the subgraph is cut, one link per "part of" pair comes first, then stated
    links, the other items stating a "part of" pair after the rest (many items state the same one),
    then inferred links."""
    fam = families(g, anchors)
    if len(anchors) == 1:
        found = [lk for m in fam[anchors[0]] for lk in g.adj[m]]
    else:
        found = []
        for i, a in enumerate(anchors):
            for b in anchors[i + 1:]:
                ends_a, ends_b = set(fam[a]), set(fam[b])
                for x in fam[a]:
                    for la in g.adj[x]:
                        y = g.other(la, x)
                        if y in ends_b:
                            found.append(la)
                        for lb in g.adj[y] if y not in ends_a | ends_b else ():
                            if g.other(lb, y) in ends_b:
                                found += [la, lb]
        met = {e for lk in found for e in (lk.subject, lk.object)}
        found += [lk for a in anchors
                  for lk in g.part_links([m for m in fam[a] if m in met and m != a], up=True, within=set(fam[a]))]
    pairs, chain, rest = set(), [], []
    for lk in found:
        if g.is_part(lk) and (lk.subject, lk.object) not in pairs:
            pairs.add((lk.subject, lk.object))
            chain.append(lk)
        else:
            rest.append(lk)
    seen, out = set(), []
    for link in [*chain, *sorted(rest, key=lambda lk: (not stated(lk), g.is_part(lk)))]:
        if link.id not in seen:
            seen.add(link.id)
            out.append(link)
    return out[:cap]


def view(g: Graph, anchors: list[str], links: list[Link]):
    """What the reasoner reads: per node a short id (n1, n2, …, which it copies exactly where it
    mangled 32-character ids) and a name unique in the subgraph (a shared name gets its id), and per
    (subject, relation, object) the links stating it, so one edge stands for every item behind it."""
    nodes = dict.fromkeys([*anchors, *(n for lk in links for n in (lk.subject, lk.object))])
    sid = {n: f"n{i}" for i, n in enumerate(nodes, 1)}
    count = Counter(g.names[n] for n in sid)
    shown = {n: g.names[n] if count[g.names[n]] == 1 else f"{g.names[n]} ({s})" for n, s in sid.items()}
    triples: dict[tuple, list[Link]] = defaultdict(list)
    for lk in links:
        triples[(lk.subject, lk.relation, lk.object)].append(lk)
    return sid, shown, triples


def _triple(e: dict) -> tuple[str, str, str]:
    return (e["source"], e["relation"], e["target"])


def _edge(key: tuple, ls: list[Link], sid: dict[str, str]) -> dict:
    s, rel, o = key
    return {"source": sid[s], "relation": rel, "target": sid[o],
            "confidence": "EXTRACTED" if any(stated(lk) for lk in ls) else "INFERRED"}


def _check_citations(triples: dict[tuple, list[Link]], sid: dict[str, str],
                     out: dict) -> tuple[list[str], list[Link]]:
    """Mechanical C1–C3 cite-check directly over subgraph links. Returns ``(failed_checks, cited_links)``."""
    by_triple: dict[tuple[str, str, str], tuple[str, list[Link]]] = {}
    for key, ls in triples.items():
        s, rel, o = key
        conf = "EXTRACTED" if any(stated(lk) for lk in ls) else "INFERRED"
        by_triple[(sid[s], rel, sid[o])] = by_triple[(sid[o], rel, sid[s])] = (conf, ls)

    cited = out.get("cited_edges", [])
    flags = {_triple(e) for e in out.get("inferred_flags", [])}
    c1 = all(_triple(e) in by_triple for e in cited)
    c2 = all(e["confidence"] == by_triple[_triple(e)][0] for e in cited if _triple(e) in by_triple)
    truly_inferred = {_triple(e) for e in cited if _triple(e) in by_triple and by_triple[_triple(e)][0] == "INFERRED"}
    c3 = (flags == truly_inferred)
    failed = [name for name, ok in (("C1", c1), ("C2", c2), ("C3", c3)) if not ok]
    if failed:
        return failed, []
    links = list({lk.id: lk for e in cited for lk in by_triple[_triple(e)][1]}.values())
    return [], links


def as_ids(out: dict, shown: dict[str, str], sid: dict[str, str]) -> dict:
    """The reasoner's cited edges with a node it gave by name turned into its id; the cite-check
    then verifies them as before."""
    by_name = {shown[n]: s for n, s in sid.items()}
    fix = lambda e: e | {k: by_name.get(e[k], e[k]) for k in ("source", "target")}  # noqa: E731
    return out | {k: [fix(e) for e in out.get(k, [])] for k in ("cited_edges", "inferred_flags")}


def serialize(question: str, g: Graph, anchors: list[str], sid, shown, triples) -> str:
    lines = [f"QUESTION: {question}", "", "ANCHOR ENTITIES (the things the question names):",
             *(f"  - {shown[a]}  (id={sid[a]})" for a in anchors), "",
             "NODES IN SUBGRAPH (id | name):", *(f"  - {s} | {shown[n]}" for n, s in sid.items()), "",
             "EDGES IN SUBGRAPH (these are the ONLY connections you may use):"]
    for key, ls in triples.items():
        e = _edge(key, ls, sid)
        lines.append(f"  - {e['source']} --{e['relation']}[{e['confidence']}]--> {e['target']}"
                     f"   | stated in: {'; '.join(dict.fromkeys(g.names[lk.item] for lk in ls))}"
                     f" | quote: {said(ls[0])!r}")
    return "\n".join([*lines, "", NOTE])


def _listing(question: str, g: Graph, links: list[Link], why: str) -> Answer:
    # The text is the link's names joined, so the UI shows it as the link (read-ui statedLink).
    claims = [Claim(text=f"{g.names[lk.subject]} {lk.relation} {g.names[lk.object]}",
                    citations=(g.citation(lk),), mode="A") for lk in links]
    return Answer(claims=claims, associations=[g.association(lk) for lk in links],
                  path=f"reasoning→enumeration (downgraded: {why})")


def gate(g: Graph, anchors: list[str], links: list[Link]) -> tuple[UnansweredCode, str] | None:
    """Why Mode A must refuse before any reasoning, or None if it may read ``links``.
    NOT_CONNECTED is the verified negative: an answer, not a gap."""
    if not anchors:
        return UnansweredCode.NO_ENTITY_MATCH, "the question names nothing the knowledge base holds"
    if links:
        return None
    if len(anchors) == 1:
        return UnansweredCode.NO_RELATIONSHIP, f"the knowledge base holds {g.names[anchors[0]]} but records no link for it"
    pair = " and ".join(g.names[a] for a in anchors)
    return UnansweredCode.NOT_CONNECTED, (f"the knowledge base records no connection between {pair} "
                                          "(no direct link, no path through one thing or item).")


@dataclass(frozen=True)
class Evidence:
    """What Mode A may read about the things asked, ideas left out (architecture §7), or why it
    must refuse: answering's reasoner and the Claude connector both read it."""
    graph: Graph
    anchors: list[str]                          # the things asked that the reader's graph holds
    unknown: list[str]                          # the things asked that it does not
    links: list[Link]
    refused: tuple[UnansweredCode, str] | None  # NOT_CONNECTED is a verified negative, not a gap
    direct: bool = False                        # a link joins two of them, or their parts
    via: list[str] = field(default_factory=list)  # the names of what they meet through


def evidence(store: Store, user: str, scope: Scope, thing_ids: list[str], *, one_cap: int = MAX_EDGES,
             exclude: frozenset[str] = frozenset()) -> Evidence:
    """The links about ``thing_ids`` that ``user`` may read in ``scope``: around one thing at most
    ``one_cap`` (the reasoner reads more, T57); between several, the paths between them, at most
    MAX_EDGES. ``exclude``: other items that are never evidence (a consultation's own item)."""
    g = load(store, user, scope, exclude | ideas(store, user, scope))
    anchors = [t for t in dict.fromkeys(thing_ids) if t in g.names]
    unknown = [t for t in thing_ids if t not in g.names]
    links = subgraph(g, anchors, one_cap if len(anchors) == 1 else MAX_EDGES) if anchors else []
    if why := gate(g, anchors, links):
        return Evidence(g, anchors, unknown, links, why)
    via = list(dict.fromkeys(g.names[x] for lk in links for x in (lk.subject, lk.object) if x not in anchors))
    return Evidence(g, anchors, unknown, links, None, direct(g, anchors, links), via)


def through(via: list[str]) -> str:
    """What the things asked meet through, as a sentence names it."""
    return f"{', '.join(via[:5])}{' and others' if len(via) > 5 else ''}"


def answer(store: Store, user: str, scope: Scope, question: str, things: list[Thing],
           claude: Claude, exclude: frozenset[str] = frozenset()) -> Answer:
    if not things:
        return refusal(question, "A", UnansweredCode.NO_ENTITY_MATCH,
                       "the question names nothing the knowledge base holds")
    ev = evidence(store, user, scope, [t.id for t in things], one_cap=REASONER_EDGES, exclude=exclude)
    g, anchors, links = ev.graph, ev.anchors, ev.links
    if ev.refused:
        ans = refusal(question, "A", *ev.refused)
        if ev.refused[0] is UnansweredCode.NOT_CONNECTED:
            ans.negative, ans.path = True, "reasoning"
        return ans

    sid, shown, triples = view(g, anchors, links)
    try:
        prompt = ("SUBGRAPH (the ONLY connections you may use):\n\n"
                  f"{serialize(question, g, anchors, sid, shown, triples)}\n\n"
                  "Answer the QUESTION above under the binding honesty rules. Return only the JSON object.")
        out = as_ids(claude.json("connections", question, system=SYSTEM_PROMPT, schema=RESPONSE_SCHEMA,
                                 messages=[{"role": "user", "content": prompt}], max_tokens=16000).data, shown, sid)
    except NoRecording:
        return _listing(question, g, links, "reasoning unavailable offline")
    failed, cited = _check_citations(triples, sid, out)
    if failed:
        return _listing(question, g, links, f"cite-check failed [{','.join(failed)}]")

    if out.get("connected") is False and len(anchors) > 1 and not ev.direct:
        # The reasoner judged the paths between them no connection, and no link joins them directly:
        # a verified negative, stated with what they meet through rather than as claims.
        pair = " and ".join(g.names[a] for a in anchors)
        ans = refusal(question, "A", UnansweredCode.NOT_CONNECTED,
                      f"the knowledge base records no direct connection between {pair}; they meet only "
                      f"through {through(ev.via)}.")
        ans.negative, ans.path = True, "reasoning"
        ans.associations = [g.association(lk) for lk in links]
        return ans

    if not cited:
        return refusal(question, "A", UnansweredCode.CITE_CHECK_DOWNGRADE,
                       "not available (reasoned answer cited no verifiable link)")
    claim = Claim(text=out["answer"].strip(), citations=tuple(g.citation(lk) for lk in cited), mode="A")
    return Answer(claims=[claim], associations=[g.association(lk) for lk in links],
                  negative=out.get("connected") is False, path="reasoning")
