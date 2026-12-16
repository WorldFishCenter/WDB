"""What every mode shares: how an item is named in a citation, and the rules every answer keeps
(architecture §7: answers speak for the knowledge base; an idea is never evidence)."""

from __future__ import annotations

from pathlib import PurePosixPath

from wdb_store.models import Item

RULES = """Speak for the knowledge base, not the world: a list, a count, or a "which", "all" or "only" answer says it is what the knowledge base records ("the knowledge base records three projects…"), never that nothing else exists.
An item of kind "idea" is someone's proposal, not evidence: never use it to support a factual claim.
Write in the question's language."""


def source_name(item: Item) -> str:
    """The original file's name, else the item's title (a note, an idea, a link)."""
    return PurePosixPath(item.file).name if item.file else item.title


def label(item: Item) -> str:
    """The item as a reader sees it: title, and for a note or idea its kind, author and date."""
    if item.kind in ("note", "idea"):
        who = ", ".join(item.authors) or item.owner_name
        return f"{item.title} ({item.kind}{' by ' + who if who else ''}{', ' + item.date if item.date else ''})"
    return item.title or source_name(item)
