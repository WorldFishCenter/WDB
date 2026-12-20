"""Passages, Mode B (architecture §7): search in scope, a refusal gate, then Claude answers with the
Citations API over the passages as search results, and a mechanical check confirms every quoted span
is in its passage. A claim is a cited stretch of the answer; uncited text joins the claim it leads
into, and an answer with no surviving citation is a refusal."""

from __future__ import annotations

import re

from wdb_contract import Answer, CitationB, Claim, UnansweredCode, refusal
from wdb_process.search import search
from wdb_store.models import Passage, Scope, Thing
from wdb_store.store import Store

from .cite import RULES, label, source_name
from wdb_process.claude import Claude, NoRecording
TOP_K = 8
# The best passage's rerank-2.5 score below which retrieval is too thin to answer: on the scorecard
# (2026-12-16) every must-refuse question's best passage scored at most 0.64 and every passage
# question's at least 0.69 (docs/platform-roadmap.md, T20). 72 questions: a coarse calibration.
FLOOR = 0.66

SYSTEM = """You answer one question for WDB, WorldFish's knowledge base, using ONLY the search results given.
Cite every statement you make. If the results do not answer the question, or a part of it, say so plainly for that part; never use outside knowledge and never speculate. Be concise and complete.
""" + RULES


def _flat(s: str) -> str:
    return " ".join(s.split()).casefold()


def _location(p: Passage) -> str:
    return ", ".join(f"{k} {v}" for k, v in p.location.items())


def gate(store: Store, user: str, scope: Scope, hits: list[tuple[Passage, float]], things: list[Thing],
         missing: list[dict]) -> tuple[UnansweredCode, str] | None:
    """Why to refuse, or None: nothing found; the best passage below :data:`FLOOR`; the question
    names something the knowledge base lacks and no passage mentions; or no passage is from an item
    about the things it names."""
    if not hits:
        return UnansweredCode.NO_PASSAGE, "no passage found for this question"
    if hits[0][1] < FLOOR:
        return UnansweredCode.THIN_RETRIEVAL, (f"the best passage scores {hits[0][1]:.2f}, below the "
                                               f"floor {FLOOR:.2f}: too thin to answer")
    text = " ".join(_flat(p.text) for p, _ in hits)
    absent = [e["as_written"] for e in missing
              if not any(n and _flat(n) in text for n in (e["as_written"], e["english"]))]
    if absent:
        return UnansweredCode.NO_COVERAGE, f"the knowledge base holds nothing on {', '.join(absent)}"
    if things:
        ids = [t.id for t in things]
        about = {lk.item for lk in store.links(user, scope, **{"$or": [{"subject": {"$in": ids}},
                                                                     {"object": {"$in": ids}}]})}
        # A passage naming the thing counts too, so a link extraction missed cannot refuse it.
        names = {_flat(n) for t in things for n in (t.name, *t.aliases) if n.strip()}
        named = any(any(n in _flat(p.text) for n in names) for p, _ in hits)
        if not named and not about & {p.item for p, _ in hits}:
            names = ", ".join(t.name for t in things)
            return UnansweredCode.NO_COVERAGE, f"no passage found is from an item about {names}"
    return None


def answer(store: Store, user: str, scope: Scope, question: str, things: list[Thing], missing: list[dict],
           embedder, reranker, claude: Claude, exclude: frozenset[str] = frozenset()) -> Answer:
    hits = search(store, user, scope, question, embedder, reranker, k=TOP_K, exclude=exclude)
    if why := gate(store, user, scope, hits, things, missing):
        return refusal(question, "B", *why)

    passages = [p for p, _ in hits]
    items = {i.id: i for i in store.items(user, scope, brief=True, _id={"$in": list({p.item for p in passages})})}
    results = [{"type": "search_result", "source": f"passage-{i}", "title": label(items[p.item]),
                "content": [{"type": "text", "text": p.text}], "citations": {"enabled": True}}
               for i, p in enumerate(passages)]
    try:
        blocks = claude.cited("passages", question, system=SYSTEM, max_tokens=16000, effort="medium",
                              messages=[{"role": "user", "content": [*results, {"type": "text", "text": question}]}])
    except NoRecording:  # offline with nothing recorded: nothing is cited, so it refuses
        blocks = []

    pieces = []
    for block in blocks:
        cites = []
        for c in block["citations"]:
            p = passages[c["index"]] if 0 <= c["index"] < len(passages) else None
            if p is None or not c["cited_text"].strip() or _flat(c["cited_text"]) not in _flat(p.text):
                continue  # the quote check: a span not in its passage is never shown as evidence
            item = items[p.item]
            cites.append(CitationB(source_file=source_name(item), note="", location=_location(p),
                                   quote=c["cited_text"], nodes=(), item=item.id, title=item.title,
                                   as_of=item.as_of))
        pieces.append([block["text"], cites])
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
                       "the answer cited no passage that could be checked")
    return Answer(claims=claims)


_ENDED = re.compile(r"(?:[.!?][\"'”’)\]]*|\n)\s*$")       # text that ends its sentence
_END = re.compile(r"[.!?][\"'”’)\]]*(?=\s|$)|\n")         # the end of a sentence


def sentences(pieces: list[list]) -> list[list]:
    """``[[text, cited]]`` with each claim widened to whole sentences: the Citations API starts a
    cited block where its span starts, so the words leading into it, and the rest of a sentence it
    leaves open, come as uncited blocks. They join the claim (as Mode B's lead-in does); only whole
    uncited sentences stay apart."""
    out = [list(p) for p in pieces]
    for i, piece in enumerate(out):
        text, cited = piece
        if cited:
            continue
        prev = out[i - 1] if i and out[i - 1][1] else None
        if prev is not None and not _ENDED.search(prev[0]):
            m = _END.search(text)
            cut = m.end() if m else len(text)
            prev[0], text = prev[0] + text[:cut], text[cut:]
        nxt = out[i + 1] if i + 1 < len(out) and out[i + 1][1] else None
        if nxt is not None and text and not _ENDED.search(text):
            cut = max((m.end() for m in _END.finditer(text)), default=0)
            text, nxt[0] = text[:cut], text[cut:] + nxt[0]
        piece[0] = text
    return out
