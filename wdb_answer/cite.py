"""What every mode shares: how an item is named in a citation, and the rules every answer keeps:
honesty (architecture §7: answers speak for the knowledge base; an idea is never evidence) and the
owner's style (roadmap T31c)."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

from wdb_store.models import Item

# How an answer reads: the owner's guidelines, a plain file like a CLAUDE.md (roadmap T31c). Its
# <!-- comments --> are for the people editing it and are not sent.
STYLE = re.sub(r"<!--.*?-->", "", (Path(__file__).parent / "GUIDELINES.md").read_text(), flags=re.S).strip()

HONESTY = """Speak for the knowledge base, not the world: a list, a count, or a "which", "all" or "only" answer says it is what the knowledge base records ("the knowledge base records three projects…"), never that nothing else exists.
An item of kind "idea" is someone's proposal, not evidence: never use it to support a factual claim.
Write in the question's language."""

RULES = HONESTY + "\n" + STYLE


def source_name(item: Item) -> str:
    """The original file's name, else the item's title (a note, an idea, a link)."""
    return PurePosixPath(item.file).name if item.file else item.title


def label(item: Item) -> str:
    """The item as a reader sees it: title, and for a note or idea its kind, author and date."""
    if item.kind in ("note", "idea"):
        who = ", ".join(item.authors) or item.owner_name
        return f"{item.title} ({item.kind}{' by ' + who if who else ''}{', ' + item.date if item.date else ''})"
    return item.title or source_name(item)
