"""An item's page (architecture §6): what a reader reads of one item, on the web app and in Claude.
Who may open it is decided once, at the item (:func:`wdb_store.scope.item_access`); its links and the
things they name follow the item, read by id: no scope holds a pending item's links for the admin
who reviews it."""

from __future__ import annotations

from dataclasses import dataclass

from .gate import Allowed, Caller, allowed
from .models import Item, Link, Merge, Thing
from .store import Store


@dataclass(frozen=True)
class Page:
    item: Item
    links: list[Link]
    things: list[Thing]  # the things its links name, the item itself aside
    merges: list[Merge]  # empty unless ``can.merges``
    can: Allowed


def item_page(store: Store, by: Caller, item_id: str) -> Page:
    """The page of an item ``by`` may open. ``LookupError`` otherwise, the same for an item that does
    not exist and one ``by`` may not open, so an id never says that a private item exists."""
    found = store.open_items(by.user, by.admin, item_id=item_id)
    if not found:
        raise LookupError("No such item.")
    item = found[0]
    links = store.item_links(item.id)
    can = allowed(item, by)
    things = store.things_by_ids(list({e for lk in links for e in (lk.subject, lk.object)} - {item.id}))
    return Page(item, links, things, store.merges(item.id) if can.merges else [], can)


def public_thing(t: Thing) -> dict:
    # Never owners (who has private items about it) nor the embedding.
    return t.model_dump(mode="json", by_alias=False, include={"id", "category", "name", "aliases",
                                                              "codes", "description", "visibility"})
