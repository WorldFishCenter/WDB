"""Consulting (architecture §7.1, roadmap T31): a conversation with the knowledge base about the
person's own document.

    document + earlier turns + message → plan → answer() for each question → compose → Reply

The plan writes up to three standalone questions (eight in the opening, where the same call also
says what the document is: an idea, a proposal and its sections, a paper); each goes through
:func:`wdb_answer.answer` unchanged, so the router, the modes, the scope filter and the refusal gates are the ones Ask uses.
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
from contextvars import copy_context
from dataclasses import dataclass
from typing import Literal

from wdb_contract import (Advice, CitationA, CitationB, Claim, Proposed, Reply, RouterAnswer,
                          Unanswered, UnansweredCode, from_wire, to_wire)
from wdb_process.claude import NoRecording
from wdb_process.read import read_document
from wdb_process.receive import Unreadable
from wdb_store import gate
from wdb_store.models import Conversation, Turn

from . import Backends, _answer, answer, connections, passages
from .cite import RULES, sentences, verify_cited_blocks
from .idea import by_meaning, link_sections, related_ideas
from .route import route

SCOPE = "both"
MAX_ASKS = 3
MAX_OPENING_ASKS = 8   # the opening covers the whole document: a proposal's sections, an idea's angles
MAX_DOCUMENT = 200_000   # characters; above it the person is asked to trim the document
# ponytail: the newest claims only; a long conversation's oldest evidence drops out of the reply's reach.
MAX_EVIDENCE = 60
OPENING = ("What does the knowledge base already hold on this: work done before and what happened, "
           "and what could I build on?")

PLAN_SYSTEM = """You plan one turn of a conversation between a colleague and WDB, WorldFish's knowledge base of reports, papers, datasets and notes. The colleague's own document comes first, then the conversation so far, then their new message.
Write the questions WDB should ask the knowledge base to answer the new message well: at most {asks}, each about facts the knowledge base may hold (work done before and its results, projects, datasets, people, organisations, places, species, figures).
Each question must stand alone: replace "it", "this", "that project" and the like with the names they refer to, taken from the document and the conversation, written as the document writes them.
FIGURES: when the message asks for numbers (a figure, a series, a comparison), ask for the numbers themselves, not which data exist. WDB computes from one dataset at a time, so for a comparison write one question per place or dataset, each asking for the same measure in the same form (the earlier question's, when the message follows one up), never one question comparing them.
DRAFTING: when the message asks to draft or revise a section of the document, ask what that section needs: earlier work and its results, data, partners and figures on what the section names.
ADVISORY: when the message asks about feasibility, strategy, design, handover, or whether or how to do something, never forward the hypothetical question verbatim (the knowledge base only holds recorded facts and will refuse hypotheticals). Instead, decompose it into concrete factual questions about the WorldFish systems, projects, tools, deployments, partners, technical architecture, or documented challenges involved. If the message names nothing connected to WorldFish's domain or work, write no questions.
Write no question when the message needs nothing new from the knowledge base (rephrasing or shortening an earlier reply, say), or when it is unclear what it refers to.
Give each question the document's section it serves, as the document titles it, or "" when none.
Write each question in the language of the message."""

READ = """
This is the turn the document arrives with. First say what it is: "proposal" (a project or funding proposal, in sections), "idea" (an idea or concept note), "paper" (a paper, report or manuscript) or "other". For a proposal, list its sections as the document titles them, in order.
Unless the message asks for something narrower, write the questions by kind:
- idea: what was done before that it could build on and what happened; what data exists on what it names; who worked on it;
- proposal: one question for each section the knowledge base could add to (background, earlier work, sites, methods, data, partners, expected results; not budget or administration), naming the section;
- paper: the earlier work it should cite or compare with, and the data behind it;
- other: what the knowledge base holds on what it names."""

_QUESTIONS = {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["section", "question"],
    "properties": {"section": {"type": "string"}, "question": {"type": "string"}}}}
PLAN_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["questions"],
               "properties": {"questions": _QUESTIONS}}
READ_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["kind", "sections", "questions"],
               "properties": {"kind": {"type": "string", "enum": ["idea", "proposal", "paper", "other"]},
                              "sections": {"type": "array", "items": {"type": "string"}},
                              "questions": _QUESTIONS}}

# What the composer is told the document is, in the opening's last message (the system stays one, cached).
READING = {
    "idea": "WDB read the document as an idea. Unless the message asks for something narrower, help develop it, in this order: what it could build on (earlier work and what happened), the data that exists, the partners and people who worked on it and the other initiatives it connects to, then what the knowledge base lacks on it; then, as advice, what to add to the idea.",
    "proposal": "WDB read the document as a proposal with these sections: {sections}. Unless the message asks for something narrower, go through them in order. For each section the knowledge base adds to, give its additions (earlier work and results, data, partners, other initiatives, figures) in sentences that name the section (\"For Methods, ...\"); then, as advice, what the section could add. Name in one advice paragraph the sections the knowledge base adds nothing to.",
    "paper": "WDB read the document as a paper. Unless the message asks for something narrower, give the earlier work in the knowledge base it should cite or compare with, the data behind it, and what the knowledge base lacks on it.",
    "other": "",
}

ADVISORY_READING = (
    "The colleague is asking for feasibility, strategy, or design advice without bringing a document. "
    "First state the relevant facts from the knowledge base that bear on the question (how the "
    "system is built and run, where it operates, who the partners are, and any recorded constraints "
    "or related tools), citing every one. Then, in paragraphs beginning with \"Advice:\", answer "
    "their question directly in the first sentence: note plainly what the knowledge base does not "
    "cover, assess feasibility and the main risks to core functionality grounded in the cited facts, "
    "follow reuse-first (what already exists to use or extend before building something new), and "
    "end with at most one question back if its answer would change your advice."
)
ADVISORY_NOTICE = "Checked the knowledge base on what relates to this, then advised"

COMPOSE_SYSTEM = """You are WDB, WorldFish's knowledge base, in a conversation with a colleague (their own document, if they brought one, comes first). Help them as someone who remembers everything the knowledge base holds and how it connects: what was done before, what it found, who did it, what data exists, and what is missing.
FACTS: state facts about WorldFish's work (projects, results, places, species, datasets, people, organisations, publications, figures) ONLY from the search results in the last message, and cite every one. Never use outside knowledge for such facts. When the results do not cover something the colleague asks, say plainly that the knowledge base does not hold it.
ADVICE: you may add your own advice: feasibility assessment, design options, trade-offs, risks, suggestions, how to use or build on what exists, what to read next, caveats about what the knowledge base lacks, questions back. You may apply general technical and strategic judgment in advice, grounded in the cited facts above, but never put a fact about WorldFish's work in advice: refer to a cited fact ("the trial above") without restating it. Put every advice paragraph starting with "Advice:"; they are shown marked as WDB's advice. Outside those paragraphs write only cited facts: an uncited sentence there is removed before the colleague sees it.
SEARCH RESULTS: they are what WDB itself found when it asked the knowledge base for this message. The colleague does not see them and cannot search: never ask them to search or to send results. When there are none, the knowledge base holds nothing on what was asked: say so once, plainly, then advise.
CONTEXT: the colleague's document and your earlier replies tell you what they mean. They are never evidence: do not present them as sources.
DRAFTING: when asked to draft text (a "previous work" paragraph, a section, say), write it in the document's style and cite every factual sentence. Sentences that carry the colleague's own plans or words from their document are not knowledge-base facts: put them in paragraphs that begin "Advice:", where cited sentences may sit beside them.
When it is unclear what the colleague refers to, ask which one they mean.
WORDS: speak to the colleague of the knowledge base and its items, never of searches, results, graphs, nodes or edges.
REUSE FIRST: when advising what to do, point first to what already exists in the knowledge base that could be used as it is, then to what could be extended; suggest building something new only for what nothing covers, and keep that to the least that works.
Ask at most one question back, and only when its answer would change your advice.
When drafting or revising the colleague's text, change only what they asked for and keep their style.
COMPUTED ROWS: a computed result's rows are shown to the colleague as a chart with its table. Never list them: say what they show (the range, the highest and lowest, the trend, the comparison asked), citing only the few numbers you use.
FORM: plain text in short paragraphs separated by a blank line. No Markdown: no headings, bold, tables or bullet symbols.
""" + RULES


MessageKind = Literal["question", "consult", "draft"]

KIND_SYSTEM = """A colleague writes one message to WDB, WorldFish's knowledge base. Classify it as one of:
- "question": asks for facts, relationships, lists, summaries, or figures that the knowledge base may hold (e.g. where a project operates, what a study found, how two initiatives connect, a catch average, or whether a country or topic is covered). Choose "question" whenever the message seeks factual information from the knowledge base, however long or detailed.
- "consult": asks for feasibility, advice, options, strategy, design, handover planning, or help thinking through a problem or short idea in conversation (e.g. "we want to do X, is it feasible?", "how could we adapt X for Y?", "should we build X or extend Y?").
- "draft": sets out the colleague's own substantive work for WDB to review or develop (a fleshed-out idea, concept note, plan, proposal, paper, or section of one), even when it ends by asking what the knowledge base holds for it."""
KIND_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["kind"],
               "properties": {"kind": {"type": "string", "enum": ["question", "consult", "draft"]}}}


def classify_message(message: str, b: Backends) -> MessageKind:
    """Whether a message is a direct factual question, an advisory/exploratory consultation, or the
    person's own draft work (architecture §7.1): its own small call, so answering a question never
    changes."""
    try:
        kind = b.claude.json("consult_kind", message, system=KIND_SYSTEM, schema=KIND_SCHEMA, max_tokens=1000,
                             effort="low", messages=[{"role": "user", "content": message}]).data["kind"]
        return kind if kind in ("question", "consult", "draft") else "question"
    except NoRecording:  # offline with nothing recorded: a question, as before
        return "question"


def _transcript(history: list[dict]) -> str:
    return "\n\n".join(f"Colleague: {h['message']}\n\nWDB: {h['reply']}" for h in history)


def _document(document: str) -> dict:
    # The document opens every call, so later turns read it at the cached rate.
    text = document or "(The colleague brought no document: they are asking questions.)"
    return {"type": "text", "text": f"<document>\n{text}\n</document>", "cache_control": {"type": "ephemeral"}}


def plan_messages(document: str, history: list[dict], message: str) -> list[dict]:
    """What the planner reads: the document, the conversation so far, the new message."""
    text = f"<conversation>\n{_transcript(history)}\n</conversation>\n\n<message>\n{message}\n</message>"
    return [{"role": "user", "content": [_document(document), {"type": "text", "text": text}]}]


def compose_messages(document: str, history: list[dict], message: str, docs: list[dict],
                     reading: str = "") -> list[dict]:
    """``docs`` [{title, text}], one per claim, as search results in the last message only; earlier
    turns as the conversation they were, after the document. ``reading``: what the opening found the
    document to be, and how to go through it."""
    results = [{"type": "search_result", "source": f"claim-{i}", "title": d["title"],
                "content": [{"type": "text", "text": d["text"]}], "citations": {"enabled": True}}
               for i, d in enumerate(docs)]
    messages: list[dict] = []
    for i, h in enumerate(history):
        reply_text = h["reply"] or "(no reply)"
        # Cache the prior conversation prefix up to the last assistant reply for multi-turn reuse.
        assistant = ([{"type": "text", "text": reply_text, "cache_control": {"type": "ephemeral"}}]
                     if i == len(history) - 1 else reply_text)
        messages += [{"role": "user", "content": [{"type": "text", "text": h["message"]}]},
                     {"role": "assistant", "content": assistant}]
    if not results:
        message = f"(WDB asked the knowledge base and it returned nothing for this message.)\n\n{message}"
    if reading:
        message = f"<reading>\n{reading}\n</reading>\n\n{message}"
    messages.append({"role": "user", "content": [*results, {"type": "text", "text": message}]})
    messages[0]["content"].insert(0, _document(document))
    return messages


# ---- the evidence: claims, each one search result ----

def _support(claim: Claim) -> str:
    """The claim and what grounds it, as the composer reads it and as its quote check matches."""
    lines = [claim.text]
    for c in claim.citations:
        if isinstance(c, CitationA):
            lines.append(f"{c.subject} --{c.relation}--> {c.object}"
                         + ("  [INFERRED]" if c.confidence == "INFERRED" else "") + (f': "{c.note}"' if c.note else ""))
        elif isinstance(c, CitationB):
            lines.append(f'"{c.quote}" ({c.location})' if c.location else f'"{c.quote}"')
        else:
            lines.append(f"{c.sql}\n→ {json.dumps(c.result)}")
            lines += ([f"One row of {c.title} is {c.grain}."] if c.grain else []) + [f"Assumption: {a}" for a in c.assumptions]
    return "\n".join(lines)


def _title(claim: Claim) -> str:
    return "; ".join(dict.fromkeys(c.title or c.source_file for c in claim.citations))


def _proposed(asked: list[RouterAnswer]) -> list[Proposed]:
    """What ideas say on this turn's asks, each passage once at its best score, best first: shown
    apart from the reply, never read by the composer."""
    best: dict[tuple[str, str], Proposed] = {}
    for p in sorted((p for a in asked for p in a.proposals), key=lambda p: p.score, reverse=True):
        best.setdefault((p.item, p.quote), p)
    return list(best.values())[:passages.TOP_K]


def _reply_text(reply: dict) -> str:
    return "".join(p["text"] for p in reply.get("parts", []))


# ---- a turn ----

def notice(kind: str, sections: list[str], checked: set[str]) -> str:
    """What WDB did with the document, said atop the opening: never a fact about WorldFish's work."""
    if kind == "proposal" and sections:
        n, k = len(sections), len(checked & set(sections))
        return f"Read as a proposal: {k if k == n else f'{k} of {n}'} section{'s' if n != 1 else ''} checked"
    return {"idea": "Read as an idea: checked what to build on, data, partners and gaps",
            "proposal": "Read as a proposal", "paper": "Read as a paper: checked earlier work and data",
            }.get(kind, "Read as a document: checked what the knowledge base holds on it")


def turn(c: Conversation, message: str, user: str, b: Backends, *,
         extra: list[RouterAnswer] = (), first: bool = False, advisory: bool = False) -> Reply:
    """Reply to ``message`` in ``c``, from what ``user`` may read. ``extra``: answers already in hand
    (the opening's link sections), treated as asked. ``first``: the opening, whose plan also says
    what the document is. ``advisory``: a feasibility/strategy/design message without a draft."""
    history = [{"message": t.message, "reply": _reply_text(t.reply)} for t in c.turns]
    exclude = frozenset({c.item} if c.item else ())  # its own item; answer() leaves out every idea
    cap = MAX_OPENING_ASKS if first else MAX_ASKS
    try:
        plan = b.claude.json("consult_plan", message, system=PLAN_SYSTEM.format(asks=cap) + (READ if first else ""),
                             schema=READ_SCHEMA if first else PLAN_SCHEMA, max_tokens=4000, effort="low",
                             messages=plan_messages(c.document, history, message)).data
    except NoRecording:  # offline with nothing recorded: it asks nothing
        plan = {"questions": []}
    planned = [q for q in plan["questions"] if q["question"].strip()][:cap]
    kind, sections = plan.get("kind", "other"), plan.get("sections", [])
    # The questions are independent: asked side by side, a turn takes as long as its slowest one.
    with ThreadPoolExecutor(max_workers=cap) as pool:
        futures = [pool.submit(copy_context().run, _answer, q["question"], user, SCOPE, b, exclude)
                   for q in planned]
        results = [f.result() for f in futures]
    asked = [*extra, *(ra for ra, _ in results)]
    anchors = list({t.id: t for _, ts in results for t in ts}.values())
    said = _proposed(asked)

    gaps = list({(u.part, u.code): u for a in asked for u in a.unanswered}.values())
    earlier = [cl for t in c.turns for a in t.asked for cl in from_wire(a).claims]
    evidence = (earlier + [cl for a in asked for cl in a.claims])[-MAX_EVIDENCE:]
    if not c.document and not evidence:
        # No draft and zero connection to anything in the KB: refuse without composing advice.
        return Reply(parts=[], unanswered=gaps, asked=asked, proposals=said)

    docs = [{"title": _title(cl), "text": _support(cl)} for cl in evidence]
    reading = (READING[kind].format(sections="; ".join(sections)) if first
               else ADVISORY_READING if advisory else "")
    try:
        blocks = b.claude.cited("consult_compose", message, system=COMPOSE_SYSTEM, max_tokens=16000, effort="medium",
                                messages=compose_messages(c.document, history, message, docs, reading))
    except NoRecording:  # offline with nothing recorded: no reply, only its gaps
        blocks = []

    raw_pieces = verify_cited_blocks(blocks, [d["text"] for d in docs], lambda idx, _q: evidence[idx])
    pieces = [[text, list({id(cl): cl for cl in cited}.values())] for text, cited in raw_pieces]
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
    reply_notice = (notice(kind, sections, {q["section"] for q in planned}) if first
                    else ADVISORY_NOTICE if advisory and parts else "")
    related = related_ideas(b.store, user, anchors, exclude) if advisory and parts and anchors else []
    return Reply(parts=parts, unanswered=gaps, asked=asked, notice=reply_notice, ideas=related, proposals=said)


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


def opening(c: Conversation, user: str, b: Backends, message: str = OPENING) -> Reply:
    """The turn a document arrives with: what the knowledge base holds on it. The things it names are
    matched like a question's, and the things it is about by meaning are found beside them; T27's link
    sections are read from both; then a turn on the person's message, or :data:`OPENING` when they
    brought the document without one, whose plan says what the document is. Ideas and proposals
    about the same things, the reader's own included, are listed with the reply, never as evidence."""
    with ThreadPoolExecutor(max_workers=1) as pool:  # the two searches are independent: side by side
        routing = pool.submit(copy_context().run, route, b.store, user, SCOPE, c.document, b.claude, b.embedder,
                              b.reranker)
        near = by_meaning(b.store, user, c.document, b.embedder, b.reranker)
        routed = routing.result()
    graph = connections.load(b.store, user, SCOPE)
    reply = turn(c, message, user, b, first=True,
                 extra=link_sections(b.store, user, routed.things, routed.missing, near, graph=graph))
    exclude = frozenset({c.item} if c.item else ())
    reply.ideas = related_ideas(b.store, user, list({t.id: t for t in [*routed.things, *near]}.values()),
                                exclude, graph=graph)
    return reply


# ---- draft intake and conversation turn dispatch (architecture §7.1) ----

DraftErrorKind = Literal["invalid", "not_found", "conflict", "too_large"]


class DraftError(Exception):
    """Why a draft or message could not be accepted for a conversation turn."""

    def __init__(self, kind: DraftErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class Draft:
    text: str
    name: str
    item_id: str | None = None


def draft_name(text: str) -> str:
    first = text.splitlines()[0]
    return first if len(first) <= 60 else first[:60].rsplit(" ", 1)[0] + "…"


def resolve_draft(user: str, b: Backends, *, text: str | None = None, file_name: str | None = None,
                  file_bytes: bytes | None = None, item_id: str | None = None) -> Draft | None:
    """Resolve at most one draft source (pasted text, uploaded document bytes, or a consultable
    idea item) into a bounded :class:`Draft`."""
    given = sum(x is not None for x in (text, file_bytes, item_id))
    if given > 1:
        raise DraftError("invalid", "Bring one draft at a time: a text, a file or an idea.")
    if not given:
        return None
    if item_id is not None:
        found = b.store.open_items(user, False, item_id=item_id)  # no admin opening: admin=False
        if not found:
            raise DraftError("not_found", "No such item.")
        item = found[0]
        if not gate.allowed(item, gate.Caller(user)).consult:
            raise DraftError("conflict", "Only an idea WDB has finished reading can be consulted about.")
        raw, name, resolved_item = item.text or item.summary, item.title, item.id
    elif file_bytes is not None:
        try:
            raw = "\n\n".join(blk["text"] for blk in read_document(file_name or "", file_bytes))
        except Unreadable as exc:
            raise DraftError("invalid", str(exc)) from None
        name, resolved_item = file_name or "", None
    else:
        raw, name, resolved_item = text or "", "", None
    cleaned = raw.strip()
    if not cleaned:
        raise DraftError("invalid", "The draft is empty.")
    if len(cleaned) > MAX_DOCUMENT:
        raise DraftError("too_large", f"The draft is longer than {MAX_DOCUMENT:,} characters: "
                                      "bring the part you want to talk about.")
    return Draft(text=cleaned, name=name or draft_name(cleaned), item_id=resolved_item)


def _turn(message: str, reply: Reply, brought: str | None = None) -> Turn:
    return Turn(message=message, asked=[to_wire(a) for a in reply.asked],
                reply=to_wire(reply), brought=brought)


def _no_evidence_turn(message: str, reply: Reply) -> Turn:
    """When an advisory or draft-free turn has zero KB evidence, return an honest UNGROUNDED
    refusal rather than composing advice."""
    gaps = reply.unanswered or [Unanswered(
        part=message, mode="B", code=UnansweredCode.NO_COVERAGE,
        detail="the knowledge base holds nothing related to this",
    )]
    routes = [r for a in reply.asked for r in a.routes]
    return Turn(message=message, asked=[to_wire(RouterAnswer(question=message, routes=routes, unanswered=gaps,
                                                             proposals=reply.proposals))])


def dispatch(c: Conversation, message: str, draft: Draft | None, user: str, b: Backends) -> Turn:
    """Pick the tools for a turn and return the completed :class:`Turn` (mutating ``c.document``,
    ``c.document_name``, and ``c.item`` when a draft attaches)."""
    if draft and c.document:
        raise DraftError("conflict", "This conversation already has a draft: start a new one for another.")
    message = message.strip()
    if not message and not draft:
        raise DraftError("invalid", "Write a message or bring a draft.")
    kind: MessageKind = "question"
    if not draft and not c.document and len(message) <= MAX_DOCUMENT:
        kind = classify_message(message, b)
        if kind == "draft":
            draft = Draft(text=message, name=draft_name(message))
    if draft:
        c.document, c.document_name, c.item = draft.text, draft.name, draft.item_id
        message = message or OPENING
        return _turn(message, opening(c, user, b, message), brought=c.document_name)
    if not c.document and not c.turns and kind == "question":
        return Turn(message=message, asked=[to_wire(answer(message, user, "both", b))])
    reply = turn(c, message, user, b, advisory=(kind == "consult"))
    if not c.document and not reply.parts and not any(a.claims for a in reply.asked) and not any(
        from_wire(a).claims for t in c.turns for a in t.asked
    ):
        return _no_evidence_turn(message, reply)
    return _turn(message, reply)

