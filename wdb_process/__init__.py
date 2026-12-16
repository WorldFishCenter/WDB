"""Processing in the new core (architecture §5): receive, read and describe an item. Each step
runs once per content hash and rule version (and model, for a step that calls one), records how
it ran on the item's ``steps``, and can be retried safely. Built next to today's code; the old
system goes at T21."""

from __future__ import annotations

from wdb_store import gate
from wdb_store.models import Item
from wdb_store.store import Store

from .describe import DescribeError, Describer, describe
from .read import Unreadable, read


def process(store: Store, files, item_id: str, describer: Describer) -> Item:
    """Read, then describe. A file that cannot be read or described moves the item to ``failed``
    with the reason; any other error (a network failure, say) is raised so the queue retries."""
    try:
        read(store, files, item_id)
        return describe(store, files, item_id, describer)
    except (Unreadable, DescribeError) as e:
        return gate.apply(store, item_id, "fail", by=None, note=str(e))
