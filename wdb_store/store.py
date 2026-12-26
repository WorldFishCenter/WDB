"""The store behind one interface: :class:`MemoryStore` for unit tests, :class:`MongoStore` for Atlas.

:class:`Store` holds every rule (stamping owner and visibility, the scope filter, the rule version,
the visibility cascade); a backend supplies only the primitives below, over plain documents.
"""

from __future__ import annotations

import copy
import math
import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from typing import Any, TypeVar

from pymongo import ASCENDING, MongoClient
from pymongo.operations import IndexModel, SearchIndexModel
from pymongo.server_api import ServerApi

from .conversations import Conversations
from .models import Conversation, Feedback, Item, Link, Merge, Passage, Rated, Scope, State, Thing, Turn, _Record
from .scope import item_access, scope_filter

R = TypeVar("R", bound=_Record)
T = TypeVar("T")
RRF_K = 60  # reciprocal rank fusion's usual constant
COLLECTIONS = ("items", "passages", "things", "links", "removed_links", "merges", "settings",
               "conversations", "dismissed_duplicates", "claude_keys")
RULE_VERSION = 1  # until settings names another
FOUND = {"basis": {"$in": ["extracted", "inferred"]}}  # links processing found, not curated ones
LISTED = ("text", "table", "steps", "versions")  # the bulk of an item: its page reads them, a list does not
MEMO_MAX = 256  # bounded per-instance memo entries for the current store version


def _doc(record: _Record) -> dict:
    return record.model_dump(mode="json")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class VersionedMemo:
    """Per-instance bounded LRU memo that clears automatically whenever the store version moves."""

    def __init__(self, max_entries: int = MEMO_MAX) -> None:
        self._max = max_entries
        self._lock = threading.Lock()
        self._at: Any = object()
        self._kept: OrderedDict[Any, Any] = OrderedDict()

    def get_or_load(self, version: Any, key: Any, load: Any) -> Any:
        with self._lock:
            if version != self._at:
                self._kept = OrderedDict()
                self._at = version
            if (version, key) in self._kept:
                self._kept.move_to_end((version, key))
                return self._kept[(version, key)]
        value = load()
        with self._lock:
            if version == self._at:
                self._kept[(version, key)] = value
                self._kept.move_to_end((version, key))
                while len(self._kept) > self._max:
                    self._kept.popitem(last=False)
        return value


class Store:
    def __init__(self) -> None:
        self._memo_store = VersionedMemo(MEMO_MAX)
        self._conversations = Conversations(self)

    # ---- the primitives a backend implements ----
    def _insert(self, coll: str, docs: list[dict], session: Any = None) -> None: ...
    # ``skip``: fields left out of what is returned.
    def _find(self, coll: str, query: dict, session: Any = None, *, skip: tuple[str, ...] = ()) -> list[dict]: ...
    def _replace(self, coll: str, doc: dict, session: Any = None) -> None: ...  # upsert by _id
    def _update(self, coll: str, query: dict, update: dict, session: Any = None) -> None: ...
    def _delete(self, coll: str, query: dict, session: Any = None) -> None: ...
    # Unversioned raw collection primitives (used by Conversations; never bump store_version or memo).
    def _raw_insert(self, coll: str, docs: list[dict]) -> None: ...
    def _raw_find(self, coll: str, query: dict, *, skip: tuple[str, ...] = ()) -> list[dict]: ...
    def _raw_update(self, coll: str, query: dict, update: dict) -> None: ...
    def _raw_delete(self, coll: str, query: dict) -> None: ...
    # Ranked search over ``<coll>_vector`` / ``<coll>_text``; ``query`` is a scope-filter query.
    def _vector_search(self, coll: str, vector: list[float], query: dict, k: int) -> list[dict]: ...
    def _text_search(self, coll: str, text: str, query: dict, k: int) -> list[dict]: ...
    def _run_tx(self, fn: Callable[[Any], T]) -> T:
        return fn(None)
    # The store's version: every knowledge-graph write moves it, so what was read under it is current.
    def _version(self) -> Any: ...
    def store_version(self) -> Any:
        return self._version()
    # Cached derived values (e.g. duplicate scan) stored without moving the store version.
    def get_cache(self, key: str) -> Any: ...
    def set_cache(self, key: str, value: Any) -> None: ...
    # Per item, the ids its links name; ``query`` is a scope-filter query.
    def _link_ends(self, query: dict) -> dict[str, set[str]]: ...

    def _memo(self, key: Any, read: Any) -> Any:
        """``read()`` once per version of the store. ``key`` is the whole query, the scope filter's
        user included, so one reader is never given what another may read."""
        return self._memo_store.get_or_load(self._version(), key, read)

    # ---- settings ----
    def get_setting(self, key: str, default: Any = None) -> Any:
        docs = self._find("settings", {"_id": key})
        return docs[0]["value"] if docs else default

    def set_setting(self, key: str, value: Any) -> None:
        self._replace("settings", {"_id": key, "value": value})

    def rule_version(self) -> int:
        return self.get_setting("rule_version", RULE_VERSION)

    # ---- writes ----
    def add_item(self, item: Item) -> None:
        """Insert a new item (from :func:`gate.receive`); it starts hidden, in PROCESSING."""
        if item.state is not State.PROCESSING or item.visibility != "hidden":
            raise ValueError("A new item starts in processing, hidden; gate.apply moves it.")
        self._insert("items", [_doc(item)])

    def get_item(self, item_id: str) -> Item | None:
        """System read by id (the gate, processing). User reads go through :meth:`items`."""
        docs = self._find("items", {"_id": item_id})
        return Item.model_validate(docs[0]) if docs else None

    def items_by_hash(self, content_hash: str) -> list[Item]:
        """System read for the duplicate check at receive; the caller decides what the user may see."""
        return [Item.model_validate(d) for d in self._find("items", {"content_hash": content_hash})]

    def update_item(self, item_id: str, fields: dict) -> None:
        """Save what processing derived. State, visibility and owner move only through the gate. A
        new kind reaches the item's passages in the same transaction: their search filters on it."""
        if fields.keys() & {"_id", "id", "owner", "state", "visibility", "history"}:
            raise ValueError("Only gate.apply moves an item.")
        if "kind" not in fields:
            self._update("items", {"_id": item_id}, {"$set": fields})
            return
        def _do(s: Any) -> None:
            self._update("items", {"_id": item_id}, {"$set": fields}, s)
            self._update("passages", {"item": item_id}, {"$set": {"kind": fields["kind"]}}, s)
        self._run_tx(_do)

    def stamp_passage_kinds(self) -> int:
        """Give every passage its item's kind, once, for those stored before passages carried it
        (T66), and return how many items' passages were stamped. One write per kind."""
        by_kind: dict[str | None, list[str]] = {}
        for d in self._find("items", {}, skip=(*LISTED, "history")):
            by_kind.setdefault(d.get("kind"), []).append(d["_id"])
        for kind, ids in by_kind.items():
            self._update("passages", {"item": {"$in": ids}}, {"$set": {"kind": kind}})
        return sum(map(len, by_kind.values()))

    def add_passages(self, item_id: str, passages: list[Passage]) -> None:
        self._insert("passages", self._stamped(item_id, passages))

    def replace_passages(self, item_id: str, passages: list[Passage]) -> None:
        """An item's passages under the current rule version, replacing any from an earlier run."""
        rv = self.rule_version()
        docs = self._stamped(item_id, passages)
        def _do(s: Any) -> None:
            self._delete("passages", {"item": item_id, "rule_version": rv}, s)
            self._insert("passages", docs, s)
        self._run_tx(_do)

    def add_things(self, things: list[Thing]) -> None:
        self._insert("things", [_doc(t) for t in things])

    def add_links(self, item_id: str, links: list[Link]) -> None:
        """Insert an item's links; the things they name gain its owner as a reader."""
        self._insert_links(self._stamped(item_id, links))

    def replace_links(self, item_id: str, links: list[Link]) -> None:
        """An item's links under the current rule version, replacing any from an earlier run."""
        rv = self.rule_version()
        docs = self._stamped(item_id, links)
        def _do(s: Any) -> None:
            self._delete("links", {"$and": [{"item": item_id}, {"rule_version": rv}, FOUND]}, s)
            self._delete("removed_links", {"$and": [{"item": item_id}, FOUND]}, s)  # read again: nothing to undo
            self._insert_links(docs, s)
        self._run_tx(_do)

    def linkable(self, item: Item) -> list[Thing]:
        """The things a curated link on ``item`` may join: those every reader of the item may read, so
        a link never shows one reader another's private thing, nor publishes a private one."""
        return self.things(item.owner, "org" if item.visibility == "org" else "both")

    def put_curated_link(self, item_id: str, link: Link) -> None:
        """Add a person's link to an item, or replace the curated link with its id (T24). It is
        stamped and published like a link processing found. ``ValueError`` when it is not curated or
        joins a thing not every reader of the item may read."""
        if link.basis != "curated":
            raise ValueError("Only a curated link is put by hand.")
        item = self.get_item(item_id)
        if item is None or not {link.subject, link.object} <= {t.id for t in self.linkable(item)}:
            raise ValueError("Pick things everyone who reads this item may read.")
        docs = self._stamped(item_id, [link])
        def _do(s: Any) -> None:
            self._delete("links", {"$and": [{"_id": link.id}, {"item": item_id}, {"basis": "curated"}]}, s)
            self._insert_links(docs, s)
        self._run_tx(_do)

    def _insert_links(self, docs: list[dict], session: Any = None) -> None:
        self._insert("links", docs, session)
        if not docs:
            return
        named = {"_id": {"$in": list({d[end] for d in docs for end in ("subject", "object")})}}
        self._update("things", named, {"$addToSet": {"owners": docs[0]["owner"]}}, session)
        if docs[0]["visibility"] == "org":
            self._publish(docs[0]["item"], session)

    def merge_thing(self, merge: Merge) -> None:
        """Log a merge. The mention's names and codes join the thing now only if everyone who reads
        the thing may read the item; otherwise they wait for the item's approval (:meth:`_publish`)."""
        def _do(s: Any) -> None:
            item, = self._find("items", {"_id": merge.item}, s)
            thing, = self._find("things", {"_id": merge.thing}, s)
            now = item["visibility"] == "org" or (thing["visibility"] == "private"
                                                  and set(thing["owners"]) <= {item["owner"]})
            if now:
                self._add_names(merge.thing, merge.aliases, merge.codes, s)
            self._insert("merges", [_doc(merge.model_copy(update={"applied": now}))], s)
        self._run_tx(_do)

    def _add_names(self, thing_id: str, aliases: list[str], codes: list[str], s: Any) -> None:
        # A code another organisation thing holds stays off: the organisation holds one per code.
        taken = {c for t in self._find("things", {"$and": [{"codes": {"$in": codes}},
                                                           {"visibility": "org"}]}, s)
                 if t["_id"] != thing_id for c in t["codes"]}
        self._update("things", {"_id": thing_id}, {"$addToSet": {
            "aliases": {"$each": aliases}, "codes": {"$each": [c for c in codes if c not in taken]}}}, s)

    def _publish(self, item_id: str, s: Any) -> None:
        """An organisation item makes the things it names organisation things, and the names its
        merges held back join them. A private thing whose code an organisation thing already holds
        is folded into that one instead: its links and merges move there and its private names stay
        behind, so the organisation holds one thing per code and no private name reaches it."""
        ends = {l[e] for l in self._find("links", {"item": item_id}, s) for e in ("subject", "object")}
        for t in self._find("things", {"$and": [{"_id": {"$in": list(ends)}},
                                                {"visibility": "private"}]}, s):
            held = t["codes"] and self._find("things", {"$and": [
                {"codes": {"$in": t["codes"]}}, {"visibility": "org"},
                {"rule_version": t["rule_version"]}]}, s)
            if held:
                self._fold(t, held[0]["_id"], item_id, s)
            else:
                # ponytail: a thing stays org after its last org item retires; a reprocess resets it.
                self._update("things", {"_id": t["_id"]}, {"$set": {"visibility": "org"}}, s)
        for m in self._find("merges", {"$and": [{"item": item_id}, {"applied": False},
                                                {"undone": None}]}, s):
            self._add_names(m["thing"], m["aliases"], m["codes"], s)
            self._update("merges", {"_id": m["_id"]}, {"$set": {"applied": True}}, s)

    def _fold(self, thing: dict, into: str, item_id: str, s: Any) -> None:
        for end in ("subject", "object"):
            self._update("links", {end: thing["_id"]}, {"$set": {end: into}}, s)
        self._update("merges", {"thing": thing["_id"]}, {"$set": {"thing": into}}, s)
        self._update("things", {"_id": into}, {"$addToSet": {"owners": {"$each": thing["owners"]}}}, s)
        self._delete("things", {"_id": thing["_id"]}, s)
        mention = {k: thing[k] for k in ("category", "name", "aliases", "codes", "description")}
        self._insert("merges", [_doc(Merge(item=item_id, thing=into, mention=mention, method="code",
                                           rule_version=thing["rule_version"], at=_now(),
                                           aliases=[], codes=[]))], s)

    # ---- unscoped reads, for processing, reports and admin tools; a user's request reads by id only
    # about an item it has opened (wdb_store.page), whose links and things follow the item ----
    def item_passages(self, item_id: str) -> list[Passage]:
        query = {"$and": [{"item": item_id}, {"rule_version": self.rule_version()}]}
        return [Passage.model_validate(d) for d in self._find("passages", query)]

    def all_things(self) -> list[Thing]:
        """Without the vectors, as every read but the searches: they are most of a thing's bytes."""
        query = {"rule_version": self.rule_version()}
        return [Thing.model_validate(d) for d in self._find("things", query, skip=("embedding",))]

    def all_passages(self) -> list[Passage]:
        query = {"rule_version": self.rule_version()}
        return [Passage.model_validate(d) for d in self._find("passages", query, skip=("embedding",))]

    def all_links(self) -> list[Link]:
        return [Link.model_validate(d) for d in self._find("links", {"rule_version": self.rule_version()})]

    def item_links(self, item_id: str) -> list[Link]:
        query = {"$and": [{"item": item_id}, {"rule_version": self.rule_version()}]}
        return [Link.model_validate(d) for d in self._find("links", query)]

    def linked_items(self) -> list[str]:
        """The ids of the items read from a link and still in use: what the weekly check asks again."""
        query = {"$and": [{"state": {"$in": ["private", "pending", "returned", "org"]}}, {"url": {"$nin": [None]}}]}
        return [d["_id"] for d in self._find("items", query, skip=("text", "table", "steps", "versions", "history"))]

    def things_by_ids(self, ids: list[str]) -> list[Thing]:
        return [Thing.model_validate(d) for d in self._find("things", {"_id": {"$in": ids}})]

    def get_merge(self, merge_id: str) -> Merge | None:
        docs = self._find("merges", {"_id": merge_id})
        return Merge.model_validate(docs[0]) if docs else None

    def remove_link(self, item_id: str, link_id: str) -> bool:
        """An admin removes a wrong link of an item at review (owner decision §9.6), or whoever may
        edit the item removes a curated one. It is kept aside, so :meth:`restore_link` can undo it."""
        query = {"$and": [{"_id": link_id}, {"item": item_id}]}
        def _do(s: Any) -> bool:
            docs = self._find("links", query, s)
            if not docs:
                return False
            self._replace("removed_links", docs[0], s)
            self._delete("links", query, s)
            return True
        return self._run_tx(_do)

    def removed_links(self, item_id: str) -> list[Link]:
        return [Link.model_validate(d) for d in self._find("removed_links", {"item": item_id})]

    def removed_link(self, item_id: str, link_id: str) -> Link | None:
        docs = self._find("removed_links", {"$and": [{"_id": link_id}, {"item": item_id}]})
        return Link.model_validate(docs[0]) if docs else None

    def restore_link(self, item_id: str, link_id: str) -> bool:
        """Put a removed link back, seen by whoever reads the item now. ``ValueError`` when a thing it
        names is gone, or, for a curated link, is no longer one every reader of the item may read."""
        link = self.removed_link(item_id, link_id)
        if link is None:
            return False
        ends = {link.subject, link.object} - {item_id}
        if link.basis == "curated":
            known = {t.id for t in self.linkable(self.get_item(item_id))}
        else:
            known = {t.id for t in self.things_by_ids(list(ends))}
        if not ends <= known:
            raise ValueError("A thing it names is no longer there for everyone who reads this item.")
        docs = self._stamped(item_id, [link])
        def _do(s: Any) -> None:
            self._delete("removed_links", {"_id": link_id}, s)
            self._insert_links(docs, s)
        self._run_tx(_do)
        return True

    def undo_merge(self, merge: Merge, thing: Thing, by: str, at: str) -> None:
        """The mention was not that thing: it becomes ``thing``, the names and codes the merge added
        leave the old one, and the item's links move to the new one, in one transaction."""
        def _do(s: Any) -> None:
            if merge.applied:
                self._update("things", {"_id": merge.thing}, {"$pull": {
                    "aliases": {"$in": merge.aliases}, "codes": {"$in": merge.codes}}}, s)
            self._insert("things", [_doc(thing)], s)
            for end in ("subject", "object"):
                # A curated link names the thing its author chose: it stays.
                self._update("links", {"$and": [{"item": merge.item}, {end: merge.thing}, FOUND]},
                             {"$set": {end: thing.id}}, s)
            self._update("merges", {"_id": merge.id}, {"$set": {"undone": {"by": by, "at": at}}}, s)
        self._run_tx(_do)

    def merges(self, item_id: str) -> list[Merge]:
        """An item's merges that stand (not undone)."""
        query = {"$and": [{"item": item_id}, {"undone": None}]}
        return [Merge.model_validate(d) for d in self._find("merges", query)]

    def merge_things(self, keep_id: str, gone_id: str, by: str) -> Merge:
        """An admin says two things are one (T51): the other one's links, merges, names, codes and
        readers move to the kept one and it goes, in one transaction, logged for
        :meth:`unmerge_things`. A link between the two is set aside: a thing does not relate to
        itself. ``LookupError`` unless both are there; ``ValueError`` unless the same readers read
        both, under one rule version."""
        def _do(s: Any) -> Merge:
            found = {d["_id"]: d for d in self._find("things", {"_id": {"$in": [keep_id, gone_id]}}, s)}
            if keep_id == gone_id or len(found) != 2:
                raise LookupError("Pick two things that are there.")
            keep, gone = Thing.model_validate(found[keep_id]), Thing.model_validate(found[gone_id])
            if (keep.rule_version, keep.readers()) != (gone.rule_version, gone.readers()):
                raise ValueError("Not everyone who reads one of these reads the other, so merging them "
                                 "would show someone a name they may not read.")
            known = {n.casefold() for n in (keep.name, *keep.aliases)}
            aliases = [n for n in dict.fromkeys((gone.name, *gone.aliases)) if n.casefold() not in known]
            codes = [c for c in gone.codes if c not in keep.codes]
            between = {"$or": [{"$and": [{"subject": keep_id}, {"object": gone_id}]},
                               {"$and": [{"subject": gone_id}, {"object": keep_id}]}]}
            aside = self._find("links", between, s)
            for d in aside:
                self._replace("removed_links", d, s)
            self._delete("links", between, s)
            moved = {"owners": [o for o in gone.owners if o not in keep.owners],
                     "set_aside": [d["_id"] for d in aside]}
            for coll, field in (("links", "subject"), ("links", "object"), ("removed_links", "subject"),
                                ("removed_links", "object"), ("merges", "thing")):
                moved[f"{coll}.{field}"] = [d["_id"] for d in self._find(coll, {field: gone_id}, s)]
                self._update(coll, {field: gone_id}, {"$set": {field: keep_id}}, s)
            self._delete("things", {"_id": gone_id}, s)  # first: the organisation holds a code once
            self._update("things", {"_id": keep_id}, {"$addToSet": {
                "aliases": {"$each": aliases}, "codes": {"$each": codes}, "owners": {"$each": moved["owners"]}}}, s)
            merge = Merge(thing=keep_id, mention=found[gone_id], method="admin", by=by,
                          rule_version=gone.rule_version, at=_now(), aliases=aliases, codes=codes, moved=moved)
            self._insert("merges", [_doc(merge)], s)
            return merge
        return self._run_tx(_do)

    def unmerge_things(self, merge: Merge, by: str, at: str) -> None:
        """Undo an admin's merge of two things: the one merged away comes back as it was, under its
        own id, with what the merge moved; what reached the kept thing since stays there."""
        gone, moved = merge.mention["_id"], merge.moved
        def _do(s: Any) -> None:
            self._update("things", {"_id": merge.thing}, {"$pull": {
                "aliases": {"$in": merge.aliases}, "codes": {"$in": merge.codes},
                "owners": {"$in": moved["owners"]}}}, s)
            self._insert("things", [merge.mention], s)
            for key, ids in moved.items():
                if "." in key:
                    coll, field = key.split(".")
                    self._update(coll, {"_id": {"$in": ids}}, {"$set": {field: gone}}, s)
            back = {"_id": {"$in": moved["set_aside"]}}
            self._insert("links", self._find("removed_links", back, s), s)
            self._delete("removed_links", back, s)
            self._update("merges", {"_id": merge.id}, {"$set": {"undone": {"by": by, "at": at}}}, s)
        self._run_tx(_do)

    def thing_merges(self) -> list[Merge]:
        """Admins' merges of two things that stand, newest first (T51)."""
        found = self._find("merges", {"$and": [{"method": "admin"}, {"undone": None}]})
        return sorted((Merge.model_validate(d) for d in found), key=lambda m: m.at, reverse=True)

    # ---- dismissed duplicate pairs (never bump store_version: filtering happens at read time) ----

    @staticmethod
    def pair_key(kind: str, a_id: str, b_id: str) -> str:
        lo, hi = sorted((a_id, b_id))
        return f"{kind}:{lo}:{hi}"

    def dismiss_duplicate(self, kind: str, a_id: str, b_id: str, by: str) -> dict:
        """An admin says two things or items are NOT duplicates: kept out of /duplicates and
        /admin/counts without re-running the duplicate scan."""
        if kind not in ("thing", "item"):
            raise ValueError("kind must be 'thing' or 'item'.")
        if not a_id or not b_id or a_id == b_id:
            raise ValueError("Pick two distinct records to dismiss.")
        lo, hi = sorted((a_id, b_id))
        doc_id = f"{kind}:{lo}:{hi}"
        doc = {"_id": doc_id, "kind": kind, "a": lo, "b": hi, "by": by, "at": _now()}
        self._raw_delete("dismissed_duplicates", {"_id": doc_id})
        self._raw_insert("dismissed_duplicates", [doc])
        return doc

    def undismiss_duplicate(self, dismissal_id: str) -> None:
        """Restore a dismissed duplicate pair so it appears in /duplicates again."""
        if not self._raw_find("dismissed_duplicates", {"_id": dismissal_id}):
            raise LookupError(f"No dismissed pair {dismissal_id!r}.")
        self._raw_delete("dismissed_duplicates", {"_id": dismissal_id})

    def dismissed_duplicates(self) -> list[dict]:
        """All dismissed duplicate pairs, newest first."""
        return sorted(self._raw_find("dismissed_duplicates", {}), key=lambda d: d["at"], reverse=True)

    def dismissed_pair_keys(self) -> set[str]:
        return {d["_id"] for d in self._raw_find("dismissed_duplicates", {})}

    def thing_item_counts(self, thing_ids: Iterable[str]) -> dict[str, int]:
        """How many items mention each thing under the current rule version."""
        wanted = set(thing_ids)
        if not wanted:
            return {}
        rv = self.rule_version()
        links = self._find("links", {"$and": [{"rule_version": rv},
                                              {"$or": [{"subject": {"$in": list(wanted)}},
                                                       {"object": {"$in": list(wanted)}}]}]})
        items: dict[str, set[str]] = {tid: set() for tid in wanted}
        for lk in links:
            for end in (lk["subject"], lk["object"]):
                if end in items:
                    items[end].add(lk["item"])
        return {tid: len(its) for tid, its in items.items()}

    def remove_thing_alias(self, thing_id: str, alias: str) -> Thing:
        """Admin: remove a misplaced alias from a thing. Moves store_version so cached duplicate
        scans recompute without the removed alias."""
        found = self._find("things", {"_id": thing_id})
        if not found:
            raise LookupError("No such thing.")
        thing = Thing.model_validate(found[0])
        if alias not in thing.aliases:
            raise ValueError("That alias is not on this thing.")
        self._update("things", {"_id": thing_id}, {"$pull": {"aliases": alias}})
        return Thing.model_validate(self._find("things", {"_id": thing_id})[0])

    def erase_item(self, item_id: str) -> None:
        """Remove a deleted item for good, in one transaction: it, its passages, links and merges,
        and the things no other item names. A thing another item names stays, without the names
        this item's merges gave it and without this owner as a reader if none of theirs names it."""
        def _do(s: Any) -> None:
            item, = self._find("items", {"_id": item_id}, s)
            if item["state"] != State.DELETED.value:
                raise ValueError("Only a deleted item is erased.")
            links = self._find("links", {"item": item_id}, s)
            merges = self._find("merges", {"item": item_id}, s)
            named = list({lk[e] for lk in links for e in ("subject", "object")} | {m["thing"] for m in merges})
            others = [lk for lk in self._find("links", {"$or": [{"subject": {"$in": named}},
                                                                {"object": {"$in": named}}]}, s)
                      if lk["item"] != item_id]
            kept = {lk[e] for lk in others for e in ("subject", "object")} | {
                m["thing"] for m in self._find("merges", {"thing": {"$in": named}}, s) if m["item"] not in (item_id, "")}
            for m in merges:
                if m["thing"] in kept and m["applied"] and not m["undone"] and m["aliases"] is not None:
                    self._update("things", {"_id": m["thing"]}, {"$pull": {
                        "aliases": {"$in": m["aliases"]}, "codes": {"$in": m["codes"]}}}, s)
            still = {lk[e] for lk in others if lk["owner"] == item["owner"] for e in ("subject", "object")}
            self._update("things", {"_id": {"$in": list(kept - still)}}, {"$pull": {"owners": item["owner"]}}, s)
            self._delete("things", {"_id": {"$in": [t for t in named if t not in kept]}}, s)
            for coll in ("passages", "links", "removed_links", "merges"):
                self._delete(coll, {"item": item_id}, s)
            self._delete("items", {"_id": item_id}, s)
        self._run_tx(_do)

    def unnamed_things(self, session: Any = None, *, skip: tuple[str, ...] = ()) -> list[dict]:
        """The things no link, set-aside link or merge names (T56): reading an item again can leave
        some behind, which questions and new mentions still find."""
        named = {d[end] for coll in ("links", "removed_links")
                 for d in self._find(coll, {}, session, skip=("quote",)) for end in ("subject", "object")}
        named |= {d["thing"] for d in self._find("merges", {}, session, skip=("mention",))}
        return self._find("things", {"_id": {"$nin": list(named)}}, session, skip=skip)

    def drop_unnamed_things(self, ids: list[str]) -> list[str]:
        """Delete those of ``ids`` that nothing names yet, in one transaction, and return them.
        ``ValueError`` while an item is read: its new things have no links until it is done."""
        def _do(s: Any) -> list[str]:
            if self._find("items", {"state": State.PROCESSING.value}, s, skip=("text", "table", "steps")):
                raise ValueError("An item is being read: delete once it is done.")
            wanted = set(ids)
            gone = [d["_id"] for d in self.unnamed_things(s, skip=("embedding",)) if d["_id"] in wanted]
            self._delete("things", {"_id": {"$in": gone}}, s)
            return gone
        return self._run_tx(_do)

    def next_rule_version(self) -> int:
        """Start making every thing again (architecture §4.4), in one transaction, and return the new
        rule version. Passages, curated links and the items' records of the steps before things move
        to it; things and the links processing found stay in the old version, which no read sees, so
        reading the items again makes them afresh. Merges undo things of the old version only, so
        they are deleted. ``ValueError`` while an item is read."""
        def _do(s: Any) -> int:
            if self._find("items", {"state": State.PROCESSING.value}, s, skip=("text", "table", "steps")):
                raise ValueError("An item is being read: start once it is done.")
            old = self.rule_version()
            new = old + 1
            self._update("passages", {"rule_version": old}, {"$set": {"rule_version": new}}, s)
            self._update("links", {"$and": [{"rule_version": old}, {"basis": "curated"}]},
                         {"$set": {"rule_version": new}}, s)
            for d in self._find("items", {}, s, skip=("text", "table")):
                steps = {k: v | {"rule_version": new} if k != "things" and v.get("rule_version") == old else v
                         for k, v in (d.get("steps") or {}).items()}
                self._update("items", {"_id": d["_id"]}, {"$set": {"steps": steps}}, s)
            self._delete("merges", {"rule_version": old}, s)
            self._replace("settings", {"_id": "rule_version", "value": new}, s)
            return new
        return self._run_tx(_do)

    def save_move(self, item: Item) -> None:
        """Save a moved item and copy its visibility onto its passages and links, in one
        transaction; an organisation item makes the things it names organisation things.
        Only :func:`gate.apply` calls this."""
        def _do(s: Any) -> None:
            self._replace("items", _doc(item), s)
            own = {"item": item.id}
            for coll in ("passages", "links"):
                self._update(coll, own, {"$set": {"visibility": item.visibility}}, s)
            if item.visibility == "org":
                self._publish(item.id, s)
        self._run_tx(_do)

    def _stamped(self, item_id: str, records: list[R]) -> list[dict]:
        item = self.get_item(item_id)
        if item is None:
            raise LookupError(f"No item {item_id!r}")
        stamp = {"item": item.id, "owner": item.owner, "visibility": item.visibility}
        return [_doc(r.model_copy(update=stamp | ({"kind": item.kind} if isinstance(r, Passage) else {})))
                for r in records]

    # ---- scoped reads: typed filters only; Mongo operators stay private inside wdb_store ----
    def open_items(self, user: str, admin: bool, *, brief: bool = False,
                   item_id: str | None = None, item_ids: Iterable[str] | None = None,
                   owner: str | None = None, state: str | State | None = None) -> list[Item]:
        """The items ``user`` may open (item pages, lists, the admin queue); processing reads them
        by id through :meth:`get_item`. ``brief``: as a list shows them (:meth:`_brief`)."""
        match: dict[str, Any] = {}
        if item_id is not None:
            match["_id"] = item_id
        elif item_ids is not None:
            ids = list(item_ids)
            if not ids:
                return []
            match["_id"] = {"$in": ids}
        if owner is not None:
            match["owner"] = owner
        if state is not None:
            match["state"] = state.value if isinstance(state, State) else state
        query = {"$and": [item_access(user, admin), match]}
        found = [Item.model_validate(d) for d in self._find("items", query, skip=LISTED if brief else ())]
        return self._brief(found) if brief else found

    def items(self, user: str, scope: Scope, *, brief: bool = False,
              item_id: str | None = None, item_ids: Iterable[str] | None = None,
              kind: str | None = None, owner: str | None = None,
              state: str | State | None = None) -> list[Item]:
        match: dict[str, Any] = {}
        if item_id is not None:
            match["_id"] = item_id
        elif item_ids is not None:
            ids = list(item_ids)
            if not ids:
                return []
            match["_id"] = {"$in": ids}
        if kind is not None:
            match["kind"] = kind
        if owner is not None:
            match["owner"] = owner
        if state is not None:
            match["state"] = state.value if isinstance(state, State) else state
        found = self._read("items", Item, user, scope, match, versioned=False, skip=LISTED if brief else ())
        return self._brief(found) if brief else found

    def _brief(self, items: list[Item]) -> list[Item]:
        """Items read without :data:`LISTED`, but for the text of those with no title yet, which names them."""
        bare = [i.id for i in items if not i.title]
        if not bare:
            return items
        text = {d["_id"]: d.get("text") for d in self._find("items", {"_id": {"$in": bare}}, skip=("table", "steps"))}
        return [i.model_copy(update={"text": text[i.id]}) if i.id in text else i for i in items]

    def passages(self, user: str, scope: Scope, *, item: str | None = None) -> list[Passage]:
        match: dict[str, Any] = {"item": item} if item is not None else {}
        return self._read("passages", Passage, user, scope, match)

    def things(self, user: str, scope: Scope, *, brief: bool = False,
               thing_id: str | None = None, thing_ids: Iterable[str] | None = None,
               category: str | None = None) -> list[Thing]:
        """``brief``: names and category only, as the lists and searches read them."""
        match: dict[str, Any] = {}
        if thing_id is not None:
            match["_id"] = thing_id
        elif thing_ids is not None:
            ids = list(thing_ids)
            if not ids:
                return []
            match["_id"] = {"$in": ids}
        if category is not None:
            match["category"] = category
        return self._read("things", Thing, user, scope, match, owner_field="owners",
                          skip=("description", "codes", "owners") if brief else ())

    def things_by_codes(self, user: str, codes: list[str]) -> list[Thing]:
        """Things holding any of ``codes`` that ``user`` may read, organisation things first: a code
        match on arrival never reaches another user's private thing."""
        found = self._read("things", Thing, user, "both", {"codes": {"$in": codes}}, owner_field="owners")
        return sorted(found, key=lambda t: t.visibility != "org")

    def links(self, user: str, scope: Scope, *, item: str | None = None,
              exclude_relations: Iterable[str] | None = None,
              touching_things: Iterable[str] | None = None) -> list[Link]:
        clauses: list[dict[str, Any]] = []
        if item is not None:
            clauses.append({"item": item})
        if exclude_relations is not None:
            rels = list(exclude_relations)
            if rels:
                clauses.append({"relation": {"$nin": rels}})
        if touching_things is not None:
            ids = list(touching_things)
            if not ids:
                return []
            clauses.append({"$or": [{"subject": {"$in": ids}}, {"object": {"$in": ids}}]})
        match: dict[str, Any] = {} if not clauses else clauses[0] if len(clauses) == 1 else {"$and": clauses}
        return self._read("links", Link, user, scope, match)

    def named(self, user: str, scope: Scope) -> dict[str, set[str]]:
        """Per item, the ids the links ``user`` may read in ``scope`` name (an "about" link names its
        item too): what the lists need of the links, without reading each one."""
        query = {"$and": [scope_filter(user, scope), {"rule_version": self.rule_version()}]}
        return self._memo(("named", repr(query)), lambda: self._link_ends(query))

    def search_passages(self, user: str, scope: Scope, text: str, vector: list[float],
                        k: int, *, ideas: bool = False) -> list[Passage]:
        """Keyword and meaning search in scope, fused by reciprocal rank (best first): over the
        passages of every item but ideas, or with ``ideas`` over ideas' alone. The kind is filtered
        before the ``k`` are picked, so neither takes the other's places."""
        kind = {"kind": "idea"} if ideas else {"kind": {"$nin": ["idea"]}}
        query = {"$and": [scope_filter(user, scope), {"rule_version": self.rule_version()}, kind]}
        ranked: dict[str, float] = {}
        docs: dict[str, dict] = {}
        for hits in (self._vector_search("passages", vector, query, k),
                     self._text_search("passages", text, query, k)):
            for rank, d in enumerate(hits):
                ranked[d["_id"]] = ranked.get(d["_id"], 0.0) + 1 / (RRF_K + rank + 1)
                docs[d["_id"]] = d
        best = sorted(ranked, key=ranked.get, reverse=True)[:k]
        return [Passage.model_validate(docs[i] | {"embedding": None}) for i in best]

    def search_things(self, user: str, scope: Scope, vector: list[float], k: int) -> list[Thing]:
        """The ``k`` things closest in meaning that ``user`` may read in ``scope``: the candidates
        a new mention is matched against."""
        query = {"$and": [scope_filter(user, scope, owner_field="owners"),
                          {"rule_version": self.rule_version()}]}
        return [Thing.model_validate(d | {"embedding": None})
                for d in self._vector_search("things", vector, query, k)]

    # ---- conversations: delegated to wdb_store.conversations (unversioned, owner-only) ----
    def add_conversation(self, c: Conversation) -> None:
        self._conversations.add(c)

    def conversation(self, owner: str, conversation_id: str) -> Conversation | None:
        return self._conversations.get(owner, conversation_id)

    def conversations(self, owner: str) -> list[Conversation]:
        return self._conversations.list(owner)

    def add_turn(self, owner: str, conversation_id: str, turn: Turn, **fields: Any) -> None:
        self._conversations.add_turn(owner, conversation_id, turn, **fields)

    def delete_conversation(self, owner: str, conversation_id: str) -> None:
        self._conversations.delete(owner, conversation_id)

    def edit_conversation(self, owner: str, conversation_id: str, fields: dict) -> None:
        self._conversations.edit(owner, conversation_id, fields)

    def rate(self, owner: str, conversation_id: str, turn: int, feedback: Feedback | None) -> None:
        self._conversations.rate(owner, conversation_id, turn, feedback)

    def rated(self) -> list[Rated]:
        return self._conversations.rated()

    def flag(self, conversation_id: str, turn: int, scorecard: bool) -> None:
        self._conversations.flag(conversation_id, turn, scorecard)

    # ---- a person's own Claude API key, sealed (wdb_api.claude_key, T58): unversioned, as a conversation ----
    def claude_key(self, user: str) -> dict | None:
        docs = self._raw_find("claude_keys", {"_id": user})
        return docs[0] if docs else None

    def set_claude_key(self, user: str, sealed: str, hint: str) -> None:
        self._raw_delete("claude_keys", {"_id": user})
        self._raw_insert("claude_keys", [{"_id": user, "sealed": sealed, "hint": hint, "added": _now()}])

    def delete_claude_key(self, user: str) -> None:
        self._raw_delete("claude_keys", {"_id": user})

    def _read(self, coll: str, model: type[R], user: str, scope: Scope, match: dict, *,
              owner_field: str = "owner", versioned: bool = True, skip: tuple[str, ...] = ()) -> list[R]:
        # $and: a caller's match can narrow the scope, never widen it.
        query = [scope_filter(user, scope, owner_field=owner_field), match]
        if versioned:
            query.append({"rule_version": self.rule_version()})
        # Without the vectors, as the searches: nothing reads one back, and they are most of a thing's bytes.
        return [model.model_validate(d) for d in self._find(coll, {"$and": query}, skip=("embedding", *skip))]


def _matches(doc: dict, query: dict) -> bool:
    """The subset of Mongo's query language the store uses: equality (an array matches any of its
    elements), ``$in``, ``$nin``, ``$and``, ``$or``."""
    for key, want in query.items():
        if key == "$and":
            ok = all(_matches(doc, q) for q in want)
        elif key == "$or":
            ok = any(_matches(doc, q) for q in want)
        else:
            have = doc.get(key)
            values = have if isinstance(have, list) else [have]
            if isinstance(want, dict):
                (op, arg), = want.items()
                if op not in ("$in", "$nin"):
                    raise NotImplementedError(op)
                ok = any(v in arg for v in values) == (op == "$in")
            else:
                ok = want in values
        if not ok:
            return False
    return True


class MemoryStore(Store):
    """In-memory, for unit tests. Does not enforce Atlas's unique indexes."""

    def __init__(self) -> None:
        super().__init__()
        self.data: dict[str, dict[str, dict]] = {c: {} for c in COLLECTIONS}
        self.version = 0

    def _version(self):
        return self.version

    def get_cache(self, key: str) -> Any:
        doc = self.data["settings"].get(f"cache:{key}")
        return copy.deepcopy(doc["value"]) if doc else None

    def set_cache(self, key: str, value: Any) -> None:
        self.data["settings"][f"cache:{key}"] = {"_id": f"cache:{key}", "value": copy.deepcopy(value)}

    def _raw_insert(self, coll, docs):
        for d in docs:
            if d["_id"] in self.data[coll]:
                raise ValueError(f"Duplicate _id {d['_id']!r} in {coll}")
            self.data[coll][d["_id"]] = copy.deepcopy(d)

    def _raw_find(self, coll, query, *, skip=()):
        return [_without(copy.deepcopy(d), skip) for d in self.data[coll].values() if _matches(d, query)]

    def _raw_update(self, coll, query, update):
        for d in self.data[coll].values():
            if _matches(d, query):
                d.update(copy.deepcopy(update.get("$set", {})))
                for k, v in update.get("$addToSet", {}).items():
                    for x in v["$each"] if isinstance(v, dict) else [v]:
                        if x not in d.setdefault(k, []):
                            d[k].append(x)
                for k, v in update.get("$pull", {}).items():
                    gone = v["$in"] if isinstance(v, dict) else [v]
                    d[k] = [x for x in d.get(k, []) if x not in gone]

    def _raw_delete(self, coll, query):
        for i in [i for i, d in self.data[coll].items() if _matches(d, query)]:
            del self.data[coll][i]

    def _insert(self, coll, docs, session=None):
        self.version += 1
        self._raw_insert(coll, docs)

    def _find(self, coll, query, session=None, *, skip=()):
        def read():
            return self._raw_find(coll, query, skip=skip)
        return copy.deepcopy(self._memo((coll, repr(query), skip), read))

    def _link_ends(self, query):
        ends: dict[str, set[str]] = {}
        for d in self._find("links", query):
            ends.setdefault(d["item"], set()).update((d["subject"], d["object"]))
        return ends

    def _replace(self, coll, doc, session=None):
        self.version += 1
        self.data[coll][doc["_id"]] = copy.deepcopy(doc)

    def _update(self, coll, query, update, session=None):
        self.version += 1
        self._raw_update(coll, query, update)

    def _delete(self, coll, query, session=None):
        self.version += 1
        self._raw_delete(coll, query)

    def _vector_search(self, coll, vector, query, k):
        def cosine(e):
            return sum(a * b for a, b in zip(vector, e)) / (math.hypot(*vector) * math.hypot(*e) or 1)
        docs = [d for d in self._find(coll, query) if d.get("embedding")]
        return sorted(docs, key=lambda d: cosine(d["embedding"]), reverse=True)[:k]

    def _text_search(self, coll, text, query, k):
        # ponytail: counts shared words; Atlas Local runs the real keyword search in the integration tests.
        words = set(_words(text))
        scored = [(sum(w in words for w in _words(d["text"])), d) for d in self._find(coll, query)]
        return [d for n, d in sorted(scored, key=lambda x: x[0], reverse=True) if n][:k]


def _without(doc: dict, skip: tuple[str, ...]) -> dict:
    """``doc`` without the fields in ``skip``; "turns.reply" leaves it out of each of the turns, as Mongo does."""
    out = {k: v for k, v in doc.items() if k not in skip}
    for head, _, tail in (f.partition(".") for f in skip if "." in f):
        if isinstance(out.get(head), list):
            out[head] = [_without(x, (tail,)) for x in out[head]]
    return out


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


# Indexes for the reads above and the processing steps; the scope filter's fields come last.
INDEXES = {
    "items": [IndexModel([("owner", ASCENDING), ("state", ASCENDING)]),
              IndexModel([("content_hash", ASCENDING)])],
    "passages": [IndexModel([("item", ASCENDING)]),
                 IndexModel([("rule_version", ASCENDING), ("visibility", ASCENDING), ("owner", ASCENDING)])],
    "things": [IndexModel([("rule_version", ASCENDING), ("visibility", ASCENDING), ("owners", ASCENDING)]),
               # No two organisation things share a standard code (architecture §11); two users'
               # private brains may each hold one.
               IndexModel([("rule_version", ASCENDING), ("codes", ASCENDING)], unique=True,
                          partialFilterExpression={"codes.0": {"$exists": True}, "visibility": "org"})],
    "merges": [IndexModel([("item", ASCENDING)])],
    "removed_links": [IndexModel([("item", ASCENDING)])],
    "conversations": [IndexModel([("owner", ASCENDING)]), IndexModel([("rated", ASCENDING)])],
    "links": [IndexModel([("item", ASCENDING)]),
              IndexModel([("subject", ASCENDING)]),
              IndexModel([("object", ASCENDING)]),
              IndexModel([("rule_version", ASCENDING), ("visibility", ASCENDING), ("owner", ASCENDING)])],
}


def search_indexes(dimensions: int) -> dict[str, list[SearchIndexModel]]:
    """Atlas Search definitions: vector search on passages and things, keyword search on passages,
    each able to filter by the scope filter's fields, and the passages' by their item's kind.
    ``dimensions`` is the embedder's (``wdb_process.embed``)."""
    def vector(name: str, owner_field: str, *more: str) -> SearchIndexModel:
        return SearchIndexModel(name=name, type="vectorSearch", definition={"fields": [
            {"type": "vector", "path": "embedding", "numDimensions": dimensions, "similarity": "cosine"},
            *({"type": "filter", "path": p} for p in ("visibility", owner_field, "rule_version", *more)),
        ]})

    keyword = SearchIndexModel(name="passages_text", type="search", definition={"mappings": {
        "dynamic": False,
        "fields": {"text": {"type": "string"}, "visibility": {"type": "token"},
                   "owner": {"type": "token"}, "rule_version": {"type": "number"}, "kind": {"type": "token"}},
    }})
    return {"passages": [vector("passages_vector", "owner", "kind"), keyword],
            "things": [vector("things_vector", "owners")]}


VERSION = {"_id": "store_version"}  # in settings: MongoStore._version


def _search_clause(query: dict) -> dict:
    """A scope-filter query (equality, ``$in``, ``$nin``, ``$and``, ``$or``) as an Atlas Search
    clause, so keyword search filters by the same rule as every other read."""
    clauses = []
    for key, want in query.items():
        if key in ("$and", "$or"):
            parts = [_search_clause(q) for q in want]
            clauses.append({"compound": {"filter": parts} if key == "$and"
                            else {"should": parts, "minimumShouldMatch": 1}})
        elif isinstance(want, dict):
            (op, arg), = want.items()
            if op not in ("$in", "$nin"):
                raise NotImplementedError(op)
            match = {"in": {"path": key, "value": arg}}
            clauses.append(match if op == "$in" else {"compound": {"mustNot": [match]}})
        else:
            clauses.append({"equals": {"path": key, "value": want}})
    return clauses[0] if len(clauses) == 1 else {"compound": {"filter": clauses}}


class MongoStore(Store):
    """MongoDB Atlas (or Atlas Local). The connection is T10's: ``WDB_MONGODB_URI``, database ``wdb``
    unless the URI names one; ``prefix`` keeps tests' collections apart from the real ones. Pass
    ``db`` directly in unit tests to exercise caching/versioning without a live Mongo client."""

    def __init__(self, uri: str | None = None, *, db: Any = None, prefix: str = "",
                 version_ttl: float = 2.0) -> None:
        super().__init__()
        if db is None:
            if not uri:
                raise ValueError("MongoStore requires a uri or an injected db.")
            # connect=False defers even the SRV lookup to the first query. Not strict, unlike T10:
            # Atlas Search ($search, $vectorSearch, createSearchIndexes) is outside Stable API v1.
            self.client: Any = MongoClient(
                uri, connect=False, server_api=ServerApi("1", deprecation_errors=True)
            )
            db = self.client.get_default_database("wdb")
        else:
            self.client = None
        self.collections = {c: db[prefix + c] for c in COLLECTIONS}
        self._version_lock = threading.Lock()
        self._version_cached: Any = None
        self._version_at: float = 0.0
        self._version_ttl = version_ttl

    def ensure_indexes(self) -> None:
        for coll, indexes in INDEXES.items():
            c, have = self.collections[coll], self.collections[coll].index_information()
            for want in (i.document for i in indexes):
                old = have.get(want["name"])
                # An index keeps its name when its options change, and Atlas will not redefine one
                # in place: replace it (the code index became organisation-only at T22).
                if old and ((old.get("unique", False), old.get("partialFilterExpression"))
                            != (want.get("unique", False), want.get("partialFilterExpression"))):
                    c.drop_index(want["name"])
            c.create_indexes(indexes)

    def ensure_search_indexes(self, dimensions: int) -> None:
        """Create the search indexes, or update in place those that exist: the cluster allows
        three, so a changed definition never adds one. Atlas serves the old one while it rebuilds."""
        for coll, indexes in search_indexes(dimensions).items():
            c = self.collections[coll]
            have = {i["name"] for i in c.list_search_indexes()}
            for i in indexes:
                if i.document["name"] in have:
                    c.update_search_index(i.document["name"], i.document["definition"])
                else:
                    c.create_search_indexes([i])

    def wait_for_search(self, timeout: float = 300) -> None:
        """Atlas builds search indexes in the background; wait until every one serves its latest
        definition. An index being updated is queryable on its old one, which filters on less."""
        deadline = time.monotonic() + timeout
        while not all(i.get("status") == "READY" for c in self.collections.values()
                      for i in c.list_search_indexes()):
            if time.monotonic() > deadline:
                raise TimeoutError("Search indexes are not ready yet.")
            time.sleep(1)

    def _version(self):
        now = time.monotonic()
        with self._version_lock:
            if self._version_cached is not None and (now - self._version_at) < self._version_ttl:
                return self._version_cached
        doc = self.collections["settings"].find_one(VERSION)
        val = doc["value"] if doc else 0
        with self._version_lock:
            self._version_cached = val
            self._version_at = time.monotonic()
        return val

    def get_cache(self, key: str) -> Any:
        doc = self.collections["settings"].find_one({"_id": f"cache:{key}"})
        return doc["value"] if doc else None

    def set_cache(self, key: str, value: Any) -> None:
        self.collections["settings"].replace_one(
            {"_id": f"cache:{key}"}, {"_id": f"cache:{key}", "value": value}, upsert=True
        )

    def _moved(self, session):
        """After a write, or once its transaction committed (:meth:`_run_tx`): a version read
        before it never names what it wrote."""
        if session is None:
            self.collections["settings"].update_one(VERSION, {"$inc": {"value": 1}}, upsert=True)
            with self._version_lock:
                self._version_cached = None

    def _raw_insert(self, coll, docs):
        if docs:
            self.collections[coll].insert_many(docs)

    def _raw_find(self, coll, query, *, skip=()):
        return list(self.collections[coll].find(query, {f: 0 for f in skip} or None))

    def _raw_update(self, coll, query, update):
        self.collections[coll].update_many(query, update)

    def _raw_delete(self, coll, query):
        self.collections[coll].delete_many(query)

    def _insert(self, coll, docs, session=None):
        if docs:
            self.collections[coll].insert_many(docs, session=session)
            self._moved(session)

    def _find(self, coll, query, session=None, *, skip=()):
        def read():
            return list(self.collections[coll].find(query, {f: 0 for f in skip} or None, session=session))
        # A copy of what was kept: a caller changing what it read never changes another's.
        return read() if session is not None else copy.deepcopy(self._memo((coll, repr(query), skip), read))

    def _link_ends(self, query):
        return {d["_id"]: {*d["s"], *d["o"]} for d in self.collections["links"].aggregate([
            {"$match": query},
            {"$group": {"_id": "$item", "s": {"$addToSet": "$subject"}, "o": {"$addToSet": "$object"}}}])}

    def _replace(self, coll, doc, session=None):
        self.collections[coll].replace_one({"_id": doc["_id"]}, doc, upsert=True, session=session)
        self._moved(session)

    def _update(self, coll, query, update, session=None):
        self.collections[coll].update_many(query, update, session=session)
        self._moved(session)

    def _delete(self, coll, query, session=None):
        self.collections[coll].delete_many(query, session=session)
        self._moved(session)

    def _vector_search(self, coll, vector, query, k):
        return list(self.collections[coll].aggregate([
            {"$vectorSearch": {"index": f"{coll}_vector", "path": "embedding", "queryVector": vector,
                               "numCandidates": max(100, 10 * k), "limit": k, "filter": query}},
            {"$project": {"embedding": 0}},
        ]))

    def _text_search(self, coll, text, query, k):
        return list(self.collections[coll].aggregate([
            {"$search": {"index": f"{coll}_text", "compound": {
                "must": [{"text": {"query": text, "path": "text"}}],
                "filter": [_search_clause(query)]}}},
            {"$limit": k},
            {"$project": {"embedding": 0}},
        ]))

    def _run_tx(self, fn: Callable[[Any], T]) -> T:
        """Run ``fn(session)`` inside a retryable MongoDB transaction (automatically retrying
        TransientTransactionError / WriteConflict when concurrent moves touch shared things)."""
        with self.client.start_session() as s:
            result = s.with_transaction(fn)
        self._moved(None)
        return result
