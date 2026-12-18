"""Passages, Mode B (architecture §7): search in scope, a refusal gate, then Claude answers with the
Citations API over the passages as search results, and a mechanical check confirms every quoted span
is in its passage. A claim is a cited stretch of the answer; uncited text joins the claim it leads
into, and an answer with no surviving citation is a refusal."""

from __future__ import annotations

import re
from typing import Protocol

from wdb_contract import Answer, CitationB, Claim, UnansweredCode, refusal
from wdb_process.search import search
from wdb_store.models import Passage, Scope, Thing
from wdb_store.store import Store

from .cite import RULES, label, source_name
from .route import norm

DEFAULT_MODEL = "claude-opus-5-5"
TOP_K = 8
# The best passage's rerank-2.5 score below which retrieval is too thin to answer: on the scorecard
# (2026-12-16) every must-refuse question's best passage scored at most 0.64 and every passage
# question's at least 0.69 (docs/platform-roadmap.md, T20). 72 questions: a coarse calibration.
FLOOR = 0.66

SYSTEM = """You answer one question for WDB, WorldFish's knowledge base, using ONLY the search results given.
Cite every statement you make. If the results do not answer the question, or a part of it, say so plainly for that part; never use outside knowledge and never speculate. Be concise and complete.
""" + RULES


class Writer(Protocol):
    def __call__(self, model: str, question: str, docs: list[dict]) -> list[dict]:
        """``docs`` [{title, text}] → the answer's text blocks:
        [{"text", "citations": [{"index": doc index, "cited_text"}]}]."""


class LiveWriter:
    def __init__(self, client=None, effort: str = "medium") -> None:
        if client is None:
            import anthropic  # lazily, so the offline path needs no credentials

            client = anthropic.Anthropic()
        self.client, self.effort = client, effort

    def __call__(self, model: str, question: str, docs: list[dict]) -> list[dict]:
        content = [{"type": "search_result", "source": f"passage-{i}", "title": d["title"],
                    "content": [{"type": "text", "text": d["text"]}], "citations": {"enabled": True}}
                   for i, d in enumerate(docs)]
        resp = self.client.messages.create(
            model=model, max_tokens=16000, system=SYSTEM,
            messages=[{"role": "user", "content": [*content, {"type": "text", "text": question}]}],
            output_config={"effort": self.effort},
        )
        if resp.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"passage answer stopped early ({resp.stop_reason})")
        return [{"text": b.text,
                 "citations": [{"index": c.search_result_index, "cited_text": c.cited_text}
                               for c in (b.citations or []) if c.type == "search_result_location"]}
                for b in resp.content if b.type == "text"]


class ReplayWriter:
    """Recorded answers keyed by question; an unrecorded question cites nothing, so it refuses."""

    def __init__(self, recorded: dict[str, list[dict]]) -> None:
        self.recorded = {norm(q): r for q, r in recorded.items()}

    def __call__(self, model: str, question: str, docs: list[dict]) -> list[dict]:
        return self.recorded.get(norm(question), [])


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
           embedder, reranker, writer: Writer, exclude: frozenset[str] = frozenset()) -> Answer:
    hits = search(store, user, scope, question, embedder, reranker, k=TOP_K, exclude=exclude)
    if why := gate(store, user, scope, hits, things, missing):
        return refusal(question, "B", *why)

    passages = [p for p, _ in hits]
    items = {i.id: i for i in store.items(user, scope, _id={"$in": list({p.item for p in passages})})}
    docs = [{"title": label(items[p.item]), "text": p.text} for p in passages]
    model = store.get_setting("models", {}).get("passages", DEFAULT_MODEL)

    pieces = []
    for block in writer(model, question, docs):
        cites = []
        for c in block["citations"]:
            p = passages[c["index"]] if 0 <= c["index"] < len(passages) else None
            if p is None or not c["cited_text"].strip() or _flat(c["cited_text"]) not in _flat(p.text):
                continue  # the quote check: a span not in its passage is never shown as evidence
            item = items[p.item]
            cites.append(CitationB(source_file=source_name(item), note="", location=_location(p),
                                   quote=c["cited_text"], nodes=(), item=item.id, title=item.title))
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
