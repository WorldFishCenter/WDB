"""Passages, Mode B (architecture §7): keyword and meaning search in scope, reranking, a refusal
gate, then Claude answers with the Citations API over the passages as search results, and a
mechanical check confirms every quoted span is in its passage. A claim is a cited stretch of the
answer; uncited text joins the claim it leads into, and an answer with no surviving citation is a
refusal. Apart, with or without a refusal, what ideas and proposals say on the question, quoted and
never cited."""

from __future__ import annotations

from dataclasses import dataclass

from wdb_contract import Answer, CitationB, Claim, Proposed, UnansweredCode, refusal
from wdb_process.claude import Claude, NoRecording
from wdb_process.embed import Embedder, Reranker
from wdb_process.extract import PART_OF, part_of
from wdb_store.models import Item, Passage, Scope, Thing
from wdb_store.store import Store

from .cite import RULES, flat, label, sentences, source_name, verify_cited_blocks

CANDIDATES = 30
TOP_K = 8
# The best passage's rerank-2.5 score below which retrieval is too thin to answer: on the scorecard
# (2026-12-16) every must-refuse question's best passage scored at most 0.64 and every passage
# question's at least 0.69 (docs/platform-roadmap.md, T20). 72 questions: a coarse calibration.
FLOOR = 0.66

SYSTEM = """You answer one question for WDB, WorldFish's knowledge base, using ONLY the search results given.
Cite every statement you make. If the results do not answer the question, or a part of it, say so plainly for that part; never use outside knowledge and never speculate. Be concise and complete.
""" + RULES


def search(store: Store, user: str, scope: Scope, question: str, embedder: Embedder,
           reranker: Reranker, k: int = 10, exclude: frozenset[str] = frozenset(), *, ideas: bool = False
           ) -> tuple[list[tuple[Passage, float]], dict[str, Item]]:
    """The ``k`` best passages ``user`` may read in ``scope``, of every item but ideas, or with
    ``ideas`` of ideas alone, with their reranker scores (best first) and the brief :class:`Item`
    records already fetched for reranking so callers never run a duplicate items query."""
    vector = embedder([question], query=True)[0]
    found = [p for p in store.search_passages(user, scope, question, vector, CANDIDATES, ideas=ideas)
             if p.item not in exclude]
    if not found:
        return [], {}
    # The reranker reads each passage as it was embedded: under its item's title and summary.
    items = {i.id: i for i in store.items(user, scope, brief=True, item_ids={p.item for p in found})}
    scores = reranker(question, [f"{items[p.item].title}\n{items[p.item].summary}\n\n{p.text}"
                                 for p in found])
    top = sorted(zip(found, scores), key=lambda x: x[1], reverse=True)[:k]
    return top, items


def with_parts(store: Store, user: str, scope: Scope, ids: list[str]) -> list[str]:
    """``ids`` and the things below them through "part of" in scope, at any depth (architecture
    §4.4): one narrow read per level, never the whole graph."""
    seen, frontier = dict.fromkeys(ids), set(ids)
    while frontier:
        lks = [lk for lk in store.links(user, scope, touching_things=sorted(frontier))
               if lk.relation == PART_OF and lk.object in frontier]
        cat = {t.id: t.category for t in store.things(user, scope, brief=True, thing_ids={lk.subject for lk in lks}
                                                      | {lk.object for lk in lks})}
        frontier = {lk.subject for lk in lks if lk.subject not in seen
                    and part_of(lk.relation, cat.get(lk.subject, ""), cat.get(lk.object, ""))}
        seen.update(dict.fromkeys(sorted(frontier)))
    return list(seen)


def location(p: Passage) -> str:
    return ", ".join(f"{k} {v}" for k, v in p.location.items()) if p.location else ""


def gate(store: Store, user: str, scope: Scope, hits: list[tuple[Passage, float]],
         things: list[Thing], missing: list[dict],
         items: dict[str, Item] | None = None) -> tuple[UnansweredCode, str] | None:
    """Why Mode B must refuse, or None if it may answer."""
    if not hits:
        return UnansweredCode.NO_PASSAGE, "no passage in the knowledge base matched"
    best = hits[0][1]
    if best < FLOOR:
        return UnansweredCode.THIN_RETRIEVAL, (f"best passage scored {best:.2f}, below the "
                                               f"floor {FLOOR:.2f}: too thin to answer")
    # Match what the reranker read: each passage together with its item's title and summary.
    text = " ".join(
        flat(f"{items[p.item].title} {items[p.item].summary} {p.text}" if items and p.item in items else p.text)
        for p, _ in hits
    )
    absent = [e["as_written"] for e in missing
              if not any(n and flat(n) in text for n in (e["as_written"], e["english"]))]
    if absent:
        return UnansweredCode.NO_COVERAGE, f"the knowledge base holds nothing on {', '.join(absent)}"
    if things:
        # An item about one of a named thing's parts is about it too (architecture §4.4).
        ids = with_parts(store, user, scope, [t.id for t in things])
        about = {lk.item for lk in store.links(user, scope, touching_things=ids)}
        # A passage naming the thing counts too, so a link extraction missed cannot refuse it.
        names = {flat(n) for t in things for n in (t.name, *t.aliases) if n.strip()}
        named = any(any(n in flat(p.text) for n in names) for p, _ in hits)
        if not named and not about & {p.item for p, _ in hits}:
            names = ", ".join(t.name for t in things)
            return UnansweredCode.NO_COVERAGE, f"no passage found is from an item about {names}"
    return None


@dataclass(frozen=True)
class Evidence:
    """The passages Mode B may answer from, ideas left out (architecture §7), or why it must refuse:
    answering and the Claude connector both read it."""
    hits: list[tuple[Passage, float]]           # best first, with their reranker scores
    items: dict[str, Item]                      # the brief items they are from
    refused: tuple[UnansweredCode, str] | None


def evidence(store: Store, user: str, scope: Scope, question: str, things: list[Thing], missing: list[dict],
             embedder: Embedder, reranker: Reranker, exclude: frozenset[str] = frozenset()) -> Evidence:
    """The best passages for ``question`` that ``user`` may read in ``scope``. ``things`` and
    ``missing``: what the question names, found and not, which the coverage check needs.
    ``exclude``: other items that are never evidence (a consultation's own item)."""
    hits, items = search(store, user, scope, question, embedder, reranker, k=TOP_K, exclude=exclude)
    return Evidence(hits, items, gate(store, user, scope, hits, things, missing, items))


def proposals(store: Store, user: str, scope: Scope, question: str, embedder: Embedder, reranker: Reranker,
              exclude: frozenset[str] = frozenset()) -> tuple[list[tuple[Passage, float]], dict[str, Item]]:
    """The best passages of the ideas and proposals ``user`` may read in ``scope``, each above
    :data:`FLOOR`, from a search of their own: what they plan or claim, never evidence (architecture
    §7). Answering and the Claude connector both read it."""
    hits, items = search(store, user, scope, question, embedder, reranker, k=TOP_K, exclude=exclude, ideas=True)
    return [(p, s) for p, s in hits if s >= FLOOR], items


def answer(store: Store, user: str, scope: Scope, question: str, things: list[Thing], missing: list[dict],
           embedder, reranker, claude: Claude, exclude: frozenset[str] = frozenset()) -> Answer:
    ev = evidence(store, user, scope, question, things, missing, embedder, reranker, exclude)
    ideas, of = proposals(store, user, scope, question, embedder, reranker, exclude)
    said = [Proposed(item=p.item, title=of[p.item].title, authors=tuple(of[p.item].authors),
                     date=of[p.item].date or "", quote=p.text, location=location(p), score=round(s, 3))
            for p, s in ideas]
    if ev.refused:
        return refusal(question, "B", *ev.refused, proposals=said)

    hits, items = ev.hits, ev.items
    passages = [p for p, _ in hits]
    results = [{"type": "search_result", "source": f"passage-{i}", "title": label(items[p.item]),
                "content": [{"type": "text", "text": p.text}], "citations": {"enabled": True}}
               for i, p in enumerate(passages)]
    try:
        blocks = claude.cited("passages", question, system=SYSTEM, max_tokens=16000, effort="medium",
                              messages=[{"role": "user", "content": [*results, {"type": "text", "text": question}]}])
    except NoRecording:  # offline with nothing recorded: nothing is cited, so it refuses
        blocks = []

    def _cite(idx: int, quote: str) -> CitationB:
        p = passages[idx]
        item = items[p.item]
        return CitationB(source_file=source_name(item), note="", location=location(p),
                         quote=quote, nodes=(), item=item.id, title=item.title, as_of=item.as_of)

    pieces = verify_cited_blocks(blocks, [p.text for p in passages], _cite)
    # Untrimmed, so the claims join back into the one text the reader shows.
    claims, lead = [], ""
    for text, cites in sentences(pieces):
        if cites:
            claims.append(Claim(text=lead + text, citations=tuple(cites), mode="B"))
            lead = ""
        else:
            lead += text
    if not claims:
        return refusal(question, "B", UnansweredCode.NO_CITABLE_PASSAGE,
                       "the answer cited no passage that could be checked", proposals=said)
    return Answer(claims=claims, proposals=said)
