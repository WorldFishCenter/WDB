"""Consulting (architecture §7.1, roadmap T31): a conversation with the knowledge base about the
person's own document.

    document + earlier turns + message → plan → answer() for each question → compose → Reply

The plan writes up to three standalone questions; each goes through :func:`wdb_answer.answer`
unchanged, so the router, the modes, the scope filter and the refusal gates are the ones Ask uses.
The composer writes the reply with the Citations API over those answers' claims, one search result
per claim. A cited span must be in its claim; the reply's claim then carries that claim's own
citations. Whatever survives without a citation is :class:`Advice`. The document and the earlier
replies are context, never search results, so neither is ever cited. Nothing here stores anything:
the API keeps the conversation.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol

from wdb_contract import Advice, Citation, CitationA, CitationB, CitationC, Claim, Reply, RouterAnswer
from wdb_store.models import Conversation

from . import Backends, answer
from .cite import RULES
from .idea import link_sections
from .passages import _flat
from .route import norm, route

DEFAULT_MODEL = "claude-opus-5-5"
SCOPE = "both"
MAX_ASKS = 3
MAX_DOCUMENT = 200_000   # characters; above it the person is asked to trim the document
# ponytail: the newest claims only; a long conversation's oldest evidence drops out of the reply's reach.
MAX_EVIDENCE = 60
OPENING = ("What does the knowledge base already hold on this: work done before and what happened, "
           "and what could I build on?")

PLAN_SYSTEM = """You plan one turn of a conversation between a colleague and WDB, WorldFish's knowledge base of reports, papers, datasets and notes. The colleague's own document comes first, then the conversation so far, then their new message.
Write the questions WDB should ask the knowledge base to answer the new message well: at most three, each about facts the knowledge base may hold (work done before and its results, projects, datasets, people, organisations, places, species, figures).
Each question must stand alone: replace "it", "this", "that project" and the like with the names they refer to, taken from the document and the conversation, written as the document writes them.
Write no question when the message needs nothing new from the knowledge base (rephrasing or shortening an earlier reply, say), or when it is unclear what it refers to.
Write each question in the language of the message."""

PLAN_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["questions"],
    "properties": {"questions": {"type": "array", "items": {"type": "string"}}},
}

COMPOSE_SYSTEM = """You are WDB, WorldFish's knowledge base, in a conversation with a colleague about their own document, which comes first. Help them as someone who remembers everything the knowledge base holds and how it connects: what was done before, what it found, who did it, what data exists, and what is missing.
FACTS: state facts about WorldFish's work (projects, results, places, species, datasets, people, organisations, publications, figures) ONLY from the search results in the last message, and cite every one. Never use outside knowledge for such facts. When the results do not cover something the colleague asks, say plainly that the knowledge base does not hold it.
ADVICE: you may add your own advice: suggestions, how to use or build on what exists, what to read next, caveats about what the knowledge base lacks, questions back. Put it in paragraphs that begin with "Advice:"; they are shown marked as WDB's advice. Outside those paragraphs write only cited facts: an uncited sentence there is removed before the colleague sees it. Never put a fact about WorldFish's work in advice: refer to a cited fact ("the trial above") without restating it.
SEARCH RESULTS: they are what WDB itself found when it asked the knowledge base for this message. The colleague does not see them and cannot search: never ask them to search or to send results. When there are none, the knowledge base holds nothing on what was asked: say so once, plainly, then advise.
CONTEXT: the colleague's document and your earlier replies tell you what they mean. They are never evidence: do not present them as sources.
DRAFTING: when asked to draft text (a "previous work" paragraph, say), write it in the document's style and cite every factual sentence.
When it is unclear what the colleague refers to, ask which one they mean.
WORDS: speak to the colleague of the knowledge base and its items, never of searches, results, graphs, nodes or edges.
REUSE FIRST: when advising what to do, point first to what already exists in the knowledge base that could be used as it is, then to what could be extended; suggest building something new only for what nothing covers, and keep that to the least that works.
Ask at most one question back, and only when its answer would change your advice.
When drafting or revising the colleague's text, change only what they asked for and keep their style.
FORM: plain text in short paragraphs separated by a blank line. No Markdown: no headings, bold, tables or bullet symbols.
""" + RULES


def _transcript(history: list[dict]) -> str:
    return "\n\n".join(f"Colleague: {h['message']}\n\nWDB: {h['reply']}" for h in history)


def _document(document: str) -> dict:
    # The document opens every call, so later turns read it at the cached rate.
    text = document or "(The colleague brought no document: they are asking questions.)"
    return {"type": "text", "text": f"<document>\n{text}\n</document>", "cache_control": {"type": "ephemeral"}}


class Planner(Protocol):
    def __call__(self, model: str, document: str, history: list[dict], message: str) -> list[str]:
        """``history`` [{message, reply}] → the questions to ask the knowledge base (maybe none)."""


class LivePlanner:
    def __init__(self, client=None, effort: str = "low") -> None:
        if client is None:
            import anthropic  # lazily, so the offline path needs no credentials

            client = anthropic.Anthropic()
        self.client, self.effort = client, effort

    def __call__(self, model: str, document: str, history: list[dict], message: str) -> list[str]:
        text = f"<conversation>\n{_transcript(history)}\n</conversation>\n\n<message>\n{message}\n</message>"
        resp = self.client.messages.create(
            model=model, max_tokens=4000, system=PLAN_SYSTEM,
            messages=[{"role": "user", "content": [_document(document), {"type": "text", "text": text}]}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": PLAN_SCHEMA}},
        )
        if resp.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"consult plan stopped early ({resp.stop_reason})")
        return json.loads(next(b.text for b in resp.content if b.type == "text"))["questions"]


class ReplayPlanner:
    """Recorded questions keyed by message; an unrecorded message asks nothing."""

    def __init__(self, recorded: dict[str, list[str]]) -> None:
        self.recorded = {norm(m): q for m, q in recorded.items()}

    def __call__(self, model: str, document: str, history: list[dict], message: str) -> list[str]:
        return self.recorded.get(norm(message), [])


class Composer(Protocol):
    def __call__(self, model: str, document: str, history: list[dict], message: str,
                 docs: list[dict]) -> list[dict]:
        """``docs`` [{title, text}], one per claim → the reply's text blocks, as passages.Writer gives them:
        [{"text", "citations": [{"index": doc index, "cited_text"}]}]."""


class LiveComposer:
    def __init__(self, client=None, effort: str = "medium") -> None:
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self.client, self.effort = client, effort

    def __call__(self, model: str, document: str, history: list[dict], message: str,
                 docs: list[dict]) -> list[dict]:
        results = [{"type": "search_result", "source": f"claim-{i}", "title": d["title"],
                    "content": [{"type": "text", "text": d["text"]}], "citations": {"enabled": True}}
                   for i, d in enumerate(docs)]
        # Earlier turns as the conversation they were; only the last message holds search results.
        messages: list[dict] = []
        for h in history:
            messages += [{"role": "user", "content": [{"type": "text", "text": h["message"]}]},
                         {"role": "assistant", "content": h["reply"] or "(no reply)"}]
        if not results:
            message = f"(WDB asked the knowledge base and it returned nothing for this message.)\n\n{message}"
        messages.append({"role": "user", "content": [*results, {"type": "text", "text": message}]})
        messages[0]["content"].insert(0, _document(document))
        resp = self.client.messages.create(model=model, max_tokens=16000, system=COMPOSE_SYSTEM,
                                           messages=messages, output_config={"effort": self.effort})
        if resp.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"consult reply stopped early ({resp.stop_reason})")
        return [{"text": b.text,
                 "citations": [{"index": c.search_result_index, "cited_text": c.cited_text}
                               for c in (b.citations or []) if c.type == "search_result_location"]}
                for b in resp.content if b.type == "text"]


class ReplayComposer:
    """Recorded replies keyed by message; an unrecorded message gets no reply, only its gaps."""

    def __init__(self, recorded: dict[str, list[dict]]) -> None:
        self.recorded = {norm(m): r for m, r in recorded.items()}

    def __call__(self, model: str, document: str, history: list[dict], message: str,
                 docs: list[dict]) -> list[dict]:
        return self.recorded.get(norm(message), [])


# ---- the evidence: claims, each one search result ----

def citation_from(d: dict) -> Citation:
    """A citation as ``wdb_api.serialize`` writes it (dataclasses.asdict), back as its type."""
    if "locator" in d:
        return CitationA(**d)
    if "sql" in d:
        return CitationC(**d)
    return CitationB(**(d | {"nodes": tuple(d.get("nodes", ()))}))


def claim_from(d: dict) -> Claim:
    return Claim(text=d["text"], mode=d["mode"], citations=tuple(citation_from(c) for c in d["citations"]))


def _support(claim: Claim) -> str:
    """The claim and what grounds it, as the composer reads it and as its quote check matches."""
    lines = [claim.text]
    for c in claim.citations:
        if isinstance(c, CitationA):
            lines.append(c.locator + (f': "{c.note}"' if c.note else ""))
        elif isinstance(c, CitationB):
            lines.append(f'"{c.quote}" ({c.location})' if c.location else f'"{c.quote}"')
        else:
            lines.append(f"{c.sql}\n→ {json.dumps(c.result)}")
    return "\n".join(lines)


def _title(claim: Claim) -> str:
    return "; ".join(dict.fromkeys(c.title or c.source_file for c in claim.citations))


def _reply_text(reply: dict) -> str:
    return "".join(p["text"] for p in reply.get("parts", []))


# ---- a turn ----

def _ideas(b: Backends, user: str, c: Conversation) -> frozenset[str]:
    """Never evidence: every idea (architecture §7) and the item the conversation is about."""
    return frozenset({i.id for i in b.store.items(user, SCOPE, kind="idea")} | ({c.item} if c.item else set()))


def turn(c: Conversation, message: str, user: str, b: Backends, *,
         extra: list[RouterAnswer] = ()) -> Reply:
    """Reply to ``message`` in ``c``, from what ``user`` may read. ``extra``: answers already in hand
    (the opening's link sections), treated as asked."""
    models = b.store.get_setting("models", {})
    history = [{"message": t.message, "reply": _reply_text(t.reply)} for t in c.turns]
    exclude = _ideas(b, user, c)
    questions = b.planner(models.get("consult_plan", DEFAULT_MODEL), c.document, history, message)
    questions = [q for q in questions if q.strip()][:MAX_ASKS]
    # The questions are independent: asked side by side, a turn takes as long as its slowest one.
    with ThreadPoolExecutor(max_workers=MAX_ASKS) as pool:
        asked = [*extra, *pool.map(lambda q: answer(q, user, SCOPE, b, exclude=exclude), questions)]

    earlier = [claim_from(cl) for t in c.turns for a in t.asked for cl in a["claims"]]
    evidence = (earlier + [cl for a in asked for cl in a.claims])[-MAX_EVIDENCE:]
    docs = [{"title": _title(cl), "text": _support(cl)} for cl in evidence]
    blocks = b.composer(models.get("consult_compose", DEFAULT_MODEL), c.document, history, message, docs)

    pieces = []
    for block in blocks:
        cited = list({id(cl): cl for cl in (
            evidence[x["index"]] for x in block["citations"]
            # the quote check: a span not in its claim is never shown as evidence
            if 0 <= x["index"] < len(evidence) and x["cited_text"].strip()
            and _flat(x["cited_text"]) in _flat(docs[x["index"]]["text"]))}.values())
        pieces.append([block["text"], cited])
    parts: list[Claim | Advice] = []
    for text, cited, advice in paragraphs(sentences(pieces)):
        if cited:
            cites = list({repr(ct): ct for cl in cited for ct in cl.citations}.values())
            parts.append(Claim(text=text, citations=tuple(cites),
                               mode="".join(sorted({m for cl in cited for m in cl.mode}))))
        elif not (advice or text.isspace()):
            continue  # uncited and not marked advice: never shown, as Mode B drops uncited text
        elif parts and isinstance(parts[-1], Advice):
            parts[-1] = Advice(parts[-1].text + text)
        else:
            parts.append(Advice(text))
    gaps = list({(u.part, u.code): u for a in asked for u in a.unanswered}.values())
    return Reply(parts=parts, unanswered=gaps, asked=asked)


_ENDED = re.compile(r"(?:[.!?][\"'”’)\]]*|\n)\s*$")       # text that ends its sentence
_END = re.compile(r"[.!?][\"'”’)\]]*(?=\s|$)|\n")         # the end of a sentence


_BREAK = re.compile(r"(\n[ \t]*\n\s*)")
_MARK = re.compile(r"^\s*(?:WDB['’]s\s+)?advice:\s*", re.I)


def paragraphs(pieces: list[list]) -> list[tuple[str, list, bool]]:
    """``[[text, cited]]`` → ``(text, cited, in_advice)`` cut at paragraph breaks. A paragraph is
    advice when it begins "Advice:" (the marker is dropped: the UI marks advice itself)."""
    out, advice, start = [], False, True
    for text, cited in pieces:
        for seg in _BREAK.split(text):
            if not seg:
                continue
            if _BREAK.fullmatch(seg):
                out.append((seg, [], False))
                start = True
                continue
            if start and seg.strip():
                m = _MARK.match(seg)
                advice, start = bool(m), False
                seg = seg[m.end():] if m and not cited else seg
            out.append((seg, cited, advice))
    return out


def sentences(pieces: list[list]) -> list[list]:
    """``[[text, cited]]`` with each claim widened to whole sentences: the Citations API starts a
    cited block where its span starts, so the words leading into it, and the rest of a sentence it
    leaves open, come as uncited blocks. They join the claim (as Mode B's lead-in does); only whole
    uncited sentences stay advice."""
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


def opening(c: Conversation, user: str, b: Backends, message: str = OPENING) -> Reply:
    """The turn a document arrives with: what the knowledge base holds on it. The things it names are
    matched like a question's; T27's link sections are read from them; then a turn on the person's
    message, or :data:`OPENING` when they brought the document without one."""
    routed = route(b.store, user, SCOPE, c.document, b.router, b.embedder, b.reranker)
    return turn(c, message, user, b,
                extra=link_sections(b.store, user, routed.things, routed.missing, _ideas(b, user, c)))

