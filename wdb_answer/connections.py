"""Connections, Mode A (architecture §7): the links in scope read into a small in-memory graph of
things and items, a subgraph around the things the question names, and the reasoner over it. Its
answer is surfaced only after the mechanical cite-check finds every cited link in the subgraph; a
failed check falls back to listing the links. No path between the named things is a verified
negative, decided without a model."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .citecheck import cite_check, triple
from wdb_process.claude import Claude, NoRecording
from .reasoner import RESPONSE_SCHEMA, SYSTEM_PROMPT, build_user_prompt
from wdb_contract import Answer, CitationA, Claim, UnansweredCode, refusal
from wdb_store.models import Item, Link, Scope, Thing
from wdb_store.store import Store

from .cite import RULES, label, source_name

MAX_EDGES = 150  # a subgraph the reasoner reads whole; stated links first when it is cut

NOTE = """The links below were extracted from the items in the knowledge base; [INFERRED] links are concluded, not stated.
If the things the question names meet only through a generic shared thing (a country, an organisation, a broad topic), set connected to false.
""" + RULES


@dataclass
class Graph:
    links: list[Link]
    names: dict[str, str]          # thing or item id → what a reader calls it
    items: dict[str, Item]
    adj: dict[str, list[Link]] = field(default_factory=lambda: defaultdict(list))

    def __post_init__(self) -> None:
        for link in self.links:
            self.adj[link.subject].append(link)
            self.adj[link.object].append(link)


def load(store: Store, user: str, scope: Scope, exclude: frozenset[str] = frozenset()) -> Graph:
    items = {i.id: i for i in store.items(user, scope, brief=True) if i.id not in exclude}
    names = {t.id: t.name for t in store.things(user, scope, brief=True)} | {i: label(it) for i, it in items.items()}
    links = [lk for lk in store.links(user, scope)
             if lk.subject in names and lk.object in names and lk.item in items]
    return Graph(links, names, items)


def stated(link: Link) -> bool:
    """A curated link is stated by the person who added it, as an extracted one is by its item."""
    return link.basis != "inferred"


def said(link: Link) -> str:
    """What supports a link: its quote, or a curated link's note with who added it and when."""
    if link.basis == "curated":
        return f"Curated by {link.author_name or link.author}, {link.at[:10]}: {link.note}"
    return link.quote


def _other(link: Link, node: str) -> str:
    return link.object if link.subject == node else link.subject


def subgraph(g: Graph, anchors: list[str]) -> list[Link]:
    """One thing: its links. Several: the links between each pair, directly or through one thing or
    item between them (two things one item is about are connected through that item)."""
    if len(anchors) == 1:
        found = list(g.adj[anchors[0]])
    else:
        found = []
        for i, a in enumerate(anchors):
            for b in anchors[i + 1:]:
                for la in g.adj[a]:
                    x = _other(la, a)
                    if x == b:
                        found.append(la)
                    for lb in g.adj[x] if x not in (a, b) else ():
                        if _other(lb, x) == b:
                            found += [la, lb]
    seen, out = set(), []
    for link in sorted(found, key=lambda lk: not stated(lk)):
        if link.id not in seen:
            seen.add(link.id)
            out.append(link)
    return out[:MAX_EDGES]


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


def _edge(key: tuple, ls: list[Link], sid: dict[str, str]) -> dict:
    s, rel, o = key
    return {"source": sid[s], "relation": rel, "target": sid[o],
            "confidence": "EXTRACTED" if any(stated(lk) for lk in ls) else "INFERRED"}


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


def _citation(g: Graph, link: Link) -> CitationA:
    item = g.items[link.item]
    return CitationA(source_file=source_name(item), note=said(link),
                     subject=g.names[link.subject], relation=link.relation, object=g.names[link.object],
                     confidence=_confidence(link), item=item.id, title=item.title, as_of=item.as_of)


def _confidence(link: Link) -> str:
    return "EXTRACTED" if stated(link) else "INFERRED"


def _association(g: Graph, link: Link) -> dict:
    return {"source": g.names[link.subject], "relation": link.relation, "target": g.names[link.object],
            "confidence": _confidence(link), "source_file": source_name(g.items[link.item])}


def _listing(question: str, g: Graph, links: list[Link], why: str) -> Answer:
    # The text is the link's names joined, so the UI shows it as the link (read-ui statedLink).
    claims = [Claim(text=f"{g.names[lk.subject]} {lk.relation} {g.names[lk.object]}",
                    citations=(_citation(g, lk),), mode="A") for lk in links]
    return Answer(claims=claims, associations=[_association(g, lk) for lk in links],
                  path=f"reasoning→enumeration (downgraded: {why})")


def answer(store: Store, user: str, scope: Scope, question: str, things: list[Thing],
           claude: Claude, exclude: frozenset[str] = frozenset()) -> Answer:
    if not things:
        return refusal(question, "A", UnansweredCode.NO_ENTITY_MATCH,
                       "the question names nothing the knowledge base holds")
    g = load(store, user, scope, exclude)
    anchors = [t.id for t in things if t.id in g.names]
    if not anchors:
        return refusal(question, "A", UnansweredCode.NO_ENTITY_MATCH,
                       "the question names nothing the knowledge base holds")
    links = subgraph(g, anchors)
    if not links:
        if len(anchors) == 1:
            return refusal(question, "A", UnansweredCode.NO_RELATIONSHIP,
                           f"the knowledge base holds {g.names[anchors[0]]} but records no link for it")
        pair = " and ".join(g.names[a] for a in anchors)
        ans = refusal(question, "A", UnansweredCode.NOT_CONNECTED,
                      f"the knowledge base records no connection between {pair} "
                      f"(no direct link, no path through one thing or item).")
        ans.negative, ans.path = True, "reasoning"
        return ans

    sid, shown, triples = view(g, anchors, links)
    edges = {key: _edge(key, ls, sid) for key, ls in triples.items()}
    try:
        prompt = build_user_prompt(serialize(question, g, anchors, sid, shown, triples))
        out = as_ids(claude.json("connections", question, system=SYSTEM_PROMPT, schema=RESPONSE_SCHEMA,
                                 messages=[{"role": "user", "content": prompt}], max_tokens=16000).data, shown, sid)
    except NoRecording:
        return _listing(question, g, links, "reasoning unavailable offline")
    verdict = cite_check(list(edges.values()), False, out)
    if not verdict.honest:
        return _listing(question, g, links, f"cite-check failed [{','.join(k for k, ok in verdict.checks.items() if not ok)}]")

    direct = any({lk.subject, lk.object} <= set(anchors) for lk in links)
    if out.get("connected") is False and len(anchors) > 1 and not direct:
        # The reasoner judged the paths between them no connection, and no link joins them directly:
        # a verified negative, stated with what they meet through rather than as claims.
        via = [g.names[n] for n in dict.fromkeys(e for lk in links for e in (lk.subject, lk.object))
               if n not in anchors]
        pair = " and ".join(g.names[a] for a in anchors)
        ans = refusal(question, "A", UnansweredCode.NOT_CONNECTED,
                      f"the knowledge base records no direct connection between {pair}; they meet only "
                      f"through {', '.join(via[:5])}{' and others' if len(via) > 5 else ''}.")
        ans.negative, ans.path = True, "reasoning"
        ans.associations = [_association(g, lk) for lk in links]
        return ans

    by_triple = {}
    for key, e in edges.items():
        by_triple[triple(e)] = by_triple[(e["target"], e["relation"], e["source"])] = triples[key]
    cited = list({lk.id: lk for c in out.get("cited_edges", []) for lk in by_triple[triple(c)]}.values())
    if not cited:
        return refusal(question, "A", UnansweredCode.CITE_CHECK_DOWNGRADE,
                       "not available (reasoned answer cited no verifiable link)")
    claim = Claim(text=out["answer"].strip(), citations=tuple(_citation(g, lk) for lk in cited), mode="A")
    return Answer(claims=[claim], associations=[_association(g, lk) for lk in links],
                  negative=out.get("connected") is False, path="reasoning")
