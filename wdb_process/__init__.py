"""Processing in the new core (architecture §5): receive, read, describe, cut an item into
passages, then extract its things, match them and store its links. Each step runs once per
content hash and rule version (and model, for a step that calls one), records how it ran on the
item's ``steps``, and can be retried safely. Built next to today's code; the old system goes at
T21."""

from __future__ import annotations

from wdb_store import gate
from wdb_store.models import Item, State
from wdb_store.store import Store

from .describe import DescribeError, Describer, describe
from .embed import Embedder
from .extract import ExtractError
from .passages import passages
from .read import Unreadable, read
from .things import things


def process(store: Store, files, item_id: str, describer: Describer, embedder: Embedder,
            extractor: Describer, matcher: Describer) -> Item:
    """Read, describe, passages, things and links; then the item is ready for its owner. A file
    that cannot be read, described or extracted moves the item to ``failed`` with the reason; any
    other error (a network failure, say) is raised so the queue retries."""
    try:
        read(store, files, item_id)
        describe(store, files, item_id, describer)
        passages(store, files, item_id, embedder)
        item = things(store, files, item_id, extractor, matcher, embedder)
    except (Unreadable, DescribeError, ExtractError) as e:
        return gate.apply(store, item_id, "fail", by=None, note=str(e))
    # A rerun of an item that is already past processing changes nothing about its state.
    return gate.apply(store, item_id, "ready", by=None) if item.state is State.PROCESSING else item
