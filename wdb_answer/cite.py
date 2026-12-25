"""What every mode shares: how an item is named in a citation, the rules every answer keeps
(honesty, architecture §7, and the owner's style, roadmap T31c), and mechanical verification +
sentence widening for Citations API blocks."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any, TypeVar

from wdb_store.models import Item, Scope
from wdb_store.store import Store

T = TypeVar("T")

# How an answer reads: the owner's guidelines, a plain file like a CLAUDE.md (roadmap T31c). Its
# <!-- comments --> are for the people editing it and are not sent.
STYLE = re.sub(r"<!--.*?-->", "", (Path(__file__).parent / "GUIDELINES.md").read_text(), flags=re.S).strip()

HONESTY = """Speak for the knowledge base, not the world: a list, a count, or a "which", "all" or "only" answer says it is what the knowledge base records ("the knowledge base records three projects…"), never that nothing else exists.
An item of kind "idea" is someone's proposal, not evidence: never use it to support a factual claim.
Write in the question's language."""

RULES = HONESTY + "\n" + STYLE


def ideas(store: Store, user: str, scope: Scope) -> frozenset[str]:
    """The ideas ``user`` may read in ``scope``: never evidence for a factual claim (architecture §7)."""
    return frozenset(i.id for i in store.items(user, scope, brief=True, kind="idea"))

_ENDED = re.compile(r"(?:[.!?][\"'”’)\]]*|\n)\s*$")       # text that ends its sentence
_END = re.compile(r"[.!?][\"'”’)\]]*(?=\s|$)|\n")         # the end of a sentence


def source_name(item: Item) -> str:
    """The original file's name, else the item's title (a note, an idea, a link)."""
    return PurePosixPath(item.file).name if item.file else item.title


def label(item: Item) -> str:
    """The item as a reader sees it: title, and for a note or idea its kind, author and date."""
    if item.kind in ("note", "idea"):
        who = ", ".join(item.authors) or item.owner_name
        return f"{item.title} ({item.kind}{' by ' + who if who else ''}{', ' + item.date if item.date else ''})"
    return item.title or source_name(item)


def flat(s: str) -> str:
    return " ".join(s.split()).casefold()


def quoted_in(quote: str, source: str) -> bool:
    """True when ``quote`` is non-empty and appears verbatim in ``source`` (whitespace/case aside)."""
    q = flat(quote)
    return bool(q) and q in flat(source)


def verify_cited_blocks(
    blocks: list[dict[str, Any]],
    source_texts: list[str],
    build: Callable[[int, str], T],
) -> list[list[Any]]:
    """Verify every Citations API span against ``source_texts[index]``; drop any unquoted span and
    return ``[[block_text, verified_citations]]`` ready for :func:`sentences`."""
    pieces: list[list[Any]] = []
    for block in blocks:
        cites: list[T] = []
        for c in block["citations"]:
            idx, quote = c["index"], c["cited_text"]
            if 0 <= idx < len(source_texts) and quoted_in(quote, source_texts[idx]):
                cites.append(build(idx, quote))
        pieces.append([block["text"], cites])
    return pieces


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
