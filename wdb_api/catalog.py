"""Catalog browsing, search, overview, map, and linkable-thing queries over the store.

Owns the single accent-folding and ranking rules used by Library, Your items, Search everywhere,
Overview, Map, conversation search, and curated-link pickers.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field

from wdb_process.things import fold
from wdb_store.gate import Caller
from wdb_store.models import Conversation, Item, ItemType, Link, Thing
from wdb_store.store import Store

DAYS = {"week": 7, "month": 30, "older": 30}  # added within, or (older) before, this many days


class Browse(BaseModel):
    """A list's search, filters, order and page: words in the title, summary or the things an
    item names; its type, a place it names, who added it, when it was added."""
    q: str = ""
    type: ItemType | None = None
    place: str = ""  # a thing's id
    owner: str = ""
    since: Literal["any", "week", "month", "older"] = "any"
    sort: Literal["newest", "oldest", "connected"] = "newest"
    offset: int = Field(0, ge=0)
    limit: int = Field(25, ge=1, le=100)


def _added(item: Item) -> str:
    return item.history[0].at


def _hit(words: list[str], *texts: str) -> bool:
    text = fold(" ".join(texts))
    return all(w in text for w in words)


def matches(q: str, *texts: str) -> bool:
    """Every word of ``q`` is in the texts, case and accents aside; an empty ``q`` keeps everything."""
    return _hit(fold(q).split(), *texts)


def rank(words: list[str], name: str) -> tuple[bool, bool, bool]:
    """Sorts best first: the name itself, then a name that starts with the words, then one that
    holds them."""
    folded, said = fold(name), " ".join(words)
    return folded != said, not folded.startswith(said), not _hit(words, name)


class Named:
    """The things each item names, from the links and things ``by`` may read (the scope filter)."""

    def __init__(self, store: Store, by: Caller) -> None:
        self.things = {t.id: t for t in store.things(by.user, "both", brief=True)}
        self.of = {i: ends & self.things.keys() for i, ends in store.named(by.user, "both").items()}

    def names(self, item: Item) -> list[str]:
        return [n for t in self.of.get(item.id, ()) for n in (self.things[t].name, *self.things[t].aliases)]

    def places(self, item: Item, category: str = "place") -> list[Thing]:
        found = [self.things[t] for t in self.of.get(item.id, ()) if self.things[t].category == category]
        return sorted(found, key=lambda t: t.name.casefold())

    def matching(self, items: list[Item], q: str) -> list[Item]:
        words = fold(q).split()
        return [i for i in items if _hit(words, i.title, i.summary, *self.names(i))]


def _counted(counts: Counter) -> list[dict]:
    return sorted(({"value": v, "label": label, "n": n} for (v, label), n in counts.items()),
                  key=lambda c: c["label"].casefold())


def filtered(items: list[Item], named: Named, f: Browse) -> list[Item]:
    """The ``items`` that ``f``'s search and filters keep (its order and page aside)."""
    # ponytail: filters the reader's items in memory (the Library, Search everywhere, the Overview);
    # Atlas Search with $skip/$limit once there are tens of thousands.
    now = datetime.now(timezone.utc)

    def kept(i: Item) -> bool:
        age = now - datetime.fromisoformat(_added(i))
        return ((f.type is None or i.type == f.type) and (not f.owner or i.owner == f.owner)
                and (not f.place or f.place in named.of.get(i.id, ()))
                and (f.since == "any" or (age > timedelta(days=DAYS[f.since])) == (f.since == "older")))

    return [i for i in named.matching(items, f.q) if kept(i)]


@dataclass(frozen=True)
class BrowseEntry:
    item: Item
    places: list[str]
    connections: int


@dataclass(frozen=True)
class BrowsePage:
    entries: list[BrowseEntry]
    total: int
    facets: dict[str, list[dict]]


def browse(items: list[Item], named: Named, f: Browse) -> BrowsePage:
    """One page of ``items`` as ``f`` asks, the total that match, and what each filter can take."""
    found = sorted(filtered(items, named, f), key=_added, reverse=f.sort != "oldest")
    if f.sort == "connected":  # stable: the newest first among equals
        found.sort(key=lambda i: len(named.of.get(i.id, ())), reverse=True)
    places = Counter((t.id, t.name) for i in items for t in named.places(i))
    entries = [BrowseEntry(item=i, places=[t.name for t in named.places(i)],
                           connections=len(named.of.get(i.id, ())))
               for i in found[f.offset:f.offset + f.limit]]
    return BrowsePage(
        entries=entries,
        total=len(found),
        facets={
            "types": _counted(Counter((i.type, i.type) for i in items if i.type)),
            "places": _counted(places),
            "owners": _counted(Counter((i.owner, i.owner_name or i.owner) for i in items)),
        },
    )


def browse_library(store: Store, by: Caller, f: Browse) -> BrowsePage:
    """Every item the caller may read, the organisation's and their own (the scope filter)."""
    return browse(store.items(by.user, "both", brief=True), Named(store, by), f)


def browse_mine(store: Store, by: Caller, f: Browse) -> BrowsePage:
    """The caller's own items, in every state they may open."""
    return browse(store.open_items(by.user, False, brief=True, owner=by.user), Named(store, by), f)


@dataclass(frozen=True)
class SearchResults:
    items: list[Item]
    total_items: int
    things: list[Thing]
    conversations: list[Conversation]


def search_everywhere(store: Store, by: Caller, q: str, limit: int = 5) -> SearchResults:
    """Search items, things, and the caller's conversations; best name match first (:func:`rank`)."""
    words = fold(q).split()
    if not words:
        return SearchResults(items=[], total_items=0, things=[], conversations=[])
    named = Named(store, by)
    items = sorted(named.matching(store.items(by.user, "both", brief=True), q), key=_added, reverse=True)
    items.sort(key=lambda i: rank(words, i.title))
    things = sorted((t for t in named.things.values() if _hit(words, t.name, *t.aliases)),
                    key=lambda t: (*rank(words, t.name), t.name.casefold()))
    talks = [c for c in store.conversations(by.user) if matches(q, c.title, *(t.message for t in c.turns))]
    return SearchResults(items=items[:limit], total_items=len(items),
                         things=things[:limit], conversations=talks[:limit])


def overview(store: Store, by: Caller, f: Browse) -> dict:
    """Counts by type, places, topics, and day added for items matching ``f``."""
    named = Named(store, by)
    items = filtered(store.items(by.user, "both", brief=True), named, f)
    named_by = {c: Counter((t.id, t.name) for i in items for t in named.places(i, c)) for c in ("place", "topic")}
    return {"total": len(items),
            "types": _counted(Counter((i.type, i.type) for i in items if i.type)),
            "places": _counted(named_by["place"]),
            "topics": _counted(named_by["topic"]),
            "added": _counted(Counter((_added(i)[:10],) * 2 for i in items))}


@dataclass(frozen=True)
class GraphData:
    things: list[tuple[Thing, list[str]]]
    links: list[Link]
    items: dict[str, Item]


def graph_data(store: Store, by: Caller) -> GraphData:
    """Every thing and thing-to-thing link the caller may read, with citing items."""
    things = {t.id: t for t in store.things(by.user, "both")}
    items = {i.id: i for i in store.items(by.user, "both", brief=True)}
    mentions: dict[str, set[str]] = {t: set() for t in things}
    for item_id, ends in store.named(by.user, "both").items():
        for end in ends & things.keys() if item_id in items else ():
            mentions[end].add(item_id)
    links = [lk for lk in store.links(by.user, "both", relation={"$nin": ["about"]})
             if lk.item in items and {lk.subject, lk.object} <= things.keys()]
    cited = set().union(*mentions.values()) if mentions else set()
    return GraphData(
        things=[(t, sorted(mentions[t.id])) for t in things.values()],
        links=links,
        items={i: items[i] for i in sorted(cited)},
    )


def linkable_things(store: Store, item: Item, q: str = "", limit: int = 20) -> list[Thing]:
    """Things a curated link on ``item`` may join, matched accent- and punctuation-insensitively."""
    things = store.linkable(item)
    words = fold(q).split()
    if words:
        found = [t for t in things if any(_hit(words, n) for n in (t.name, *t.aliases))]
    else:
        ends = {e for lk in store.item_links(item.id) for e in (lk.subject, lk.object)}
        found = [t for t in things if t.id in ends]
    return sorted(found, key=lambda t: t.name.casefold())[:limit]
