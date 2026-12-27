"""One turn of a conversation as a reader takes it away (T47): plain text to copy, Markdown or Word
to download. Sources are numbered once, in reading order, and listed at the end; WDB's advice stays
marked as advice; the person's draft is never a source, since it is never cited, and neither is
what proposals say (architecture §7.1).
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from wdb_answer.consult import OPENING
from wdb_contract import (Advice, CitationA, CitationB, Claim, Proposed, RouterAnswer, Verdict, from_wire,
                          source_line)
from wdb_store.models import Turn

ADVICE = "WDB’s advice: "
NOTE = "What ideas and proposals in WDB plan or claim, not checked: nothing above rests on it."
REFUSED_NOTE = "WDB has no checked answer to this. These are plans or claims from past proposals, not checked."
MARKER = re.compile(r"\[(\d+)\](?!\()")
LINE = re.compile(r"(#{1,6})\s+(.*)|([-*+]|\d+[.)])\s+(.*)")  # a Markdown heading or list item

Segment = tuple[str, bool]  # text, and whether it is WDB's advice


@dataclass
class Doc:
    title: str
    blocks: list[tuple[str, str | list[Segment]]] = field(default_factory=list)  # ("h" | "li", text), ("p", segments)
    sources: list[str] = field(default_factory=list)
    _index: dict[tuple, int] = field(default_factory=dict)

    def number(self, cit) -> int:
        """The citation's source number, given on first use; one source cited twice keeps its number."""
        where = (cit.subject, cit.relation, cit.object) if isinstance(cit, CitationA) else \
            (cit.location, cit.quote) if isinstance(cit, CitationB) else (cit.sql,)
        key = (cit.item or cit.source_file, *where)
        if key not in self._index:
            self.sources.append(source_line(cit))
            self._index[key] = len(self.sources)
        return self._index[key]


def _marks(nums: list[int]) -> str:
    nums = list(dict.fromkeys(nums))
    return f" [{', '.join(map(str, nums))}]" if nums else ""


def _gap(u, question: str) -> str:
    """As the window states it: the part, unless it is the whole question, then why."""
    part = u.part if u.part and u.part.strip().lower() != question.strip().lower() else ""
    return f"{part} — {u.detail}" if part else (u.detail or u.text)


def document(turn: Turn) -> Doc:
    title = "What the knowledge base holds on your draft" if turn.brought and turn.message in ("", OPENING) \
        else turn.message
    doc = Doc(title.strip())
    if turn.reply:
        reply = from_wire(turn.reply)
        if reply.notice:
            doc.blocks.append(("p", [(reply.notice + ".", False)]))
        _reply(doc, reply.parts)
        _proposals(doc, reply.proposals, refused=not reply.claims)
        if reply.ideas:  # people's ideas, never sources: no number, nothing above rests on them
            doc.blocks.append(("h", "Ideas and proposals on the same things"))
            doc.blocks.append(("p", [("Ideas, not sources: nothing above rests on them.", False)]))
            doc.blocks.extend(("li", f"{i.title} — {i.by}{' (added by you)' if i.own else ''}, also about "
                                     f"{', '.join(i.shares)}") for i in reply.ideas)
        gaps, question = reply.unanswered, ""
    else:
        answer: RouterAnswer = from_wire(turn.asked[0])
        _answer(doc, answer)
        _proposals(doc, answer.proposals, refused=answer.verdict is Verdict.UNGROUNDED)
        gaps, question = answer.unanswered, answer.question
    if gaps:
        doc.blocks.append(("h", "Not in the knowledge base"))
        doc.blocks.extend(("li", _gap(u, question)) for u in gaps)
    return doc


def _proposals(doc: Doc, proposals: list[Proposed], refused: bool) -> None:
    """What ideas say, as the window shows it: each quoted with its item, never a numbered source."""
    if not proposals:
        return
    doc.blocks.append(("h", "Proposals say (not checked)"))
    doc.blocks.append(("p", [(REFUSED_NOTE if refused else NOTE, False)]))
    for p in proposals:
        quote = " ".join(re.sub(r"^#{1,6}\s+|\*\*|__", "", p.quote, flags=re.M).split())
        doc.blocks.append(("li", f"“{quote}” — " + ", ".join(filter(None, (p.title, ", ".join(p.authors), p.date,
                                                                          p.location)))))


def _reply(doc: Doc, parts: list[Claim | Advice]) -> None:
    """The reply's paragraphs (split at blank lines), each a run of cited text and advice."""
    paras: list[list[Segment]] = [[]]
    for p in parts:
        advice = isinstance(p, Advice)
        marks = "" if advice else _marks([doc.number(c) for c in p.citations])
        pieces = re.split(r"\n[ \t]*\n\s*", p.text)
        last = max((j for j, x in enumerate(pieces) if x.strip()), default=-1)
        for j, piece in enumerate(pieces):
            if j:
                paras.append([])
            if piece.strip():
                paras[-1].append((re.sub(r"\s*$", lambda m: marks + m[0], piece, count=1) if j == last else piece, advice))
    doc.blocks.extend(("p", para) for para in paras if para)


def _answer(doc: Doc, answer: RouterAnswer) -> None:
    """The window's sections in its order: computed, from the documents, how it connects."""
    by = {m: [c for c in answer.claims if c.mode == m] for m in "CBA"}
    if not answer.claims:
        doc.blocks.append(("p", [(_refusal(answer), False)]))
    if by["C"]:
        doc.blocks.append(("h", "Computed from the data"))
        for c in by["C"]:
            doc.blocks.append(("p", [(c.text + _marks([doc.number(x) for x in c.citations]), False)]))
            rows = [r for x in c.citations if len(x.result) > 1 for r in x.result]
            doc.blocks.extend(("li", ", ".join(f"{k.replace('_', ' ')} {_cell(k, v)}" for k, v in r.items())) for r in rows)
    if by["B"]:
        doc.blocks.append(("h", "From the documents"))
        doc.blocks.append(("p", [(_written(doc, by["B"]), False)]))
    if by["A"]:
        doc.blocks.append(("h", "How it connects"))
        doc.blocks.extend(("li", c.text + _marks([doc.number(x) for x in c.citations])) for c in by["A"])


_LABEL = re.compile(r"(^|_)(year|month|quarter|week|date|day|code|id)(_|$)", re.I)  # read-ui formatCell's rule


def _cell(column: str, v) -> str:
    """A result value as the answer page shows it: amounts grouped, periods and codes as written."""
    if v is None:
        return "—"
    return f"{v:,}" if isinstance(v, (int, float)) and not isinstance(v, bool) and not _LABEL.search(column) else str(v)


def _refusal(answer: RouterAnswer) -> str:
    if answer.verdict is Verdict.VERIFIED_NEGATIVE:
        return "Checked: the knowledge graph records no such connection, so the answer is no."
    tables = sorted({c for u in answer.unanswered for c in u.candidates})
    if tables:
        return "This question could mean more than one dataset: " + ", ".join(tables) + ". Ask again and name the one you mean."
    return "The knowledge base doesn’t cover this: no document, dataset or recorded link answers it."


def _written(doc: Doc, claims: list[Claim]) -> str:
    """Mode B's claims as the one text they were written as (the window's ``writtenAnswer``): a
    stretch opening with the stop that closes the one before gives it back, and markers a stretch
    already carries number its own passages."""
    out = ""
    for claim in claims:
        nums = [doc.number(c) for c in claim.citations if isinstance(c, CitationB)]
        text = claim.text
        closing = re.match(r"[.,;:!?)\]”’]+(?!\()", text) if out else None
        if closing:
            out = re.sub(r"((?: \[[\d, ]+\])?)(\s*)$", lambda m: closing[0] + m[1] + m[2], out, count=1)
            text = text[closing.end():]
        if MARKER.search(text):
            text = MARKER.sub(lambda m: f"[{nums[int(m[1]) - 1]}]" if 0 < int(m[1]) <= len(nums) else m[0], text)
        else:
            text = re.sub(r"\s*$", lambda m: _marks(nums) + m[0], text, count=1)
        if out and not out[-1].isspace() and not text[:1].isspace():
            out += "\n\n" if re.match(r"#{1,6}\s", text) else "\n" if re.match(r"([-*+]|\d+[.)])\s", text) else " "
        out += text
    return out


# ---- the three forms ----

def _joined(segments: list[Segment], label: str) -> str:
    """A paragraph's text, with the label at the start of each run of advice."""
    return "".join((label if advice and (i == 0 or not segments[i - 1][1]) else "") + text
                   for i, (text, advice) in enumerate(segments)).strip()


def _add(out: list[str], kind: str, line: str, last: str) -> None:
    """Blocks are a blank line apart; the items of one list are not."""
    if kind == last == "li":
        out[-1] += "\n" + line
    else:
        out.append(line)


def markdown(doc: Doc) -> str:
    out, last = [f"# {doc.title}"], ""
    for kind, x in doc.blocks:
        _add(out, kind, f"## {x}" if kind == "h" else f"- {x}" if kind == "li" else _joined(x, f"**{ADVICE.strip()}** "), last)
        last = kind
    if doc.sources:
        out.append("## Sources")
        out.append("\n".join(f"{i}. {s}" for i, s in enumerate(doc.sources, 1)))
    return "\n\n".join(out) + "\n"


def text(doc: Doc) -> str:
    """Plain text to paste anywhere: the Markdown marks of a written answer dropped."""
    out, last = [doc.title], ""
    for kind, x in doc.blocks:
        if kind == "p":
            x = re.sub(r"^#{1,6}\s+|\*\*|__", "", _joined(x, ADVICE), flags=re.M)
        _add(out, kind, f"- {x}" if kind == "li" else x, last)
        last = kind
    if doc.sources:
        out.append("Sources\n" + "\n".join(f"[{i}] {s}" for i, s in enumerate(doc.sources, 1)))
    return "\n\n".join(out) + "\n"


def docx(doc: Doc) -> bytes:
    """A Word document: the written answer's headings, lists and bold kept; advice in italics."""
    from docx import Document  # imported here: it is slow, and the API imports this module at every cold start

    d = Document()
    d.add_heading(doc.title, 1)
    for kind, x in doc.blocks:
        if kind == "h":
            d.add_heading(x, 2)
        elif kind == "li":
            d.add_paragraph(x, style="List Bullet")
        else:
            _paragraphs(d, x)
    if doc.sources:
        d.add_heading("Sources", 2)
        for i, s in enumerate(doc.sources, 1):
            d.add_paragraph(f"[{i}] {s}")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _paragraphs(d, segments: list[Segment]) -> None:
    p, before = None, False
    for text, advice in segments:
        for j, line in enumerate(text.split("\n")):
            if not line.strip():
                p = None
                continue
            m = LINE.match(line)
            if m or p is None:
                style = "Heading 3" if m and m[1] else None if not m else \
                    "List Bullet" if m[3] in ("-", "*", "+") else "List Number"
                p, line = d.add_paragraph(style=style), (m[2] or m[4]) if m else line
            elif j:
                line = " " + line
            if advice and not before:
                p.add_run(ADVICE).bold = True
            before = advice
            for k, chunk in enumerate(re.split(r"\*\*|__", line)):
                run = p.add_run(chunk)
                run.bold, run.italic = k % 2 == 1, advice
