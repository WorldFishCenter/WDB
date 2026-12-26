"""Processing in the new core (architecture §5): receive, read, describe, cut an item into
passages, then extract its things, match them and store its links. Each step runs once per
content hash and rule version (and model, for a step that calls one), records how it ran on the
item's ``steps``, and can be retried safely. Built next to today's code; the old system goes at
T21."""

from __future__ import annotations

import logging

from wdb_store import gate
from wdb_store.models import Item, State
from wdb_store.store import Store

from .claude import Claude
from .describe import DescribeError, describe
from .embed import Embedder
from .extract import ExtractError
from .passages import passages
from .read import Unreadable, read
from .things import things

log = logging.getLogger(__name__)

# A timeout, a conflict or a rate limit passes; the Anthropic SDK retries the same ones.
PASSING = {408, 409, 429}
GAVE_UP = ("WDB could not finish reading it after several tries. Try again later; if it fails "
           "again, ask an admin.")


def key_refused(e: Exception) -> str | None:
    """The note when Claude refused a person's own API key (T58): wrong, or out of credit. None for
    anything else, Voyage's refusals included (its key is WDB's)."""
    if not type(e).__module__.startswith("anthropic"):
        return None
    status = getattr(e, "status_code", None)
    if status in (401, 403):
        return ("Claude refused your API key. Check it in your account menu (top right, Claude API key), "
                "then try again.")
    if status in (400, 402) and "credit" in str(e).lower():
        return "Claude refused your API key: its credit has run out. Add credit in the Claude Console, then try again."
    return None


def refused(e: Exception) -> str | None:
    """The note for an error a retry cannot fix: WDB's AI service (Anthropic or Voyage) refused the
    call with a 4xx. None for anything else, which may pass."""
    status = getattr(e, "status_code", None)
    if not isinstance(status, int) or not 400 <= status < 500 or status in PASSING:
        return None
    if note := key_refused(e):
        return note
    if status == 402 or "credit" in str(e).lower():
        return "WDB's AI service refused: its credit has run out. Try again later."
    if status in (401, 403):
        return "WDB's AI service refused its key. Ask an admin to fix it, then try again."
    return f"WDB's AI service refused to read it (error {status}). Ask an admin."


def process(store: Store, files, item_id: str, claude: Claude, embedder: Embedder,
            *, last: bool = False) -> Item | None:
    """Read, describe, passages, things and links; then the item is ready for its owner. A file
    that cannot be read, described or extracted, or a call WDB's AI service refuses, moves the item
    to ``failed`` with the reason. Any other error (a timeout, say) is raised so the queue retries,
    unless this is the ``last`` try: then the item fails too, so it is never left being read."""
    item = store.get_item(item_id)
    if item is None or item.state is State.DELETED:  # deleted, or erased, while it waited
        return item
    try:
        read(store, files, item_id)
        describe(store, files, item_id, claude)
        passages(store, files, item_id, embedder)
        item = things(store, files, item_id, claude, embedder)
    except (Unreadable, DescribeError, ExtractError) as e:
        return gate.apply(store, item_id, "fail", by=None, note=str(e))
    except Exception as e:
        note = refused(e) or (GAVE_UP if last else None)
        if note is None:
            raise
        log.warning("Item %s failed: %r", item_id, e)
        return gate.apply(store, item_id, "fail", by=None, note=note)
    # A rerun of an item that is already past processing changes nothing about its state.
    return gate.apply(store, item_id, "ready", by=None) if item.state is State.PROCESSING else item
