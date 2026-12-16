"""The store behind one interface: :class:`MemoryStore` for unit tests, :class:`MongoStore` for Atlas.

:class:`Store` holds every rule (stamping owner and visibility, the scope filter, the rule version,
the visibility cascade); a backend supplies only five primitives over plain documents.
"""

from __future__ import annotations

import copy
from contextlib import contextmanager, nullcontext
from typing import Any, Iterator, TypeVar

from pymongo import ASCENDING, MongoClient
from pymongo.operations import IndexModel, SearchIndexModel
from pymongo.server_api import ServerApi

from .models import Item, Link, Passage, Scope, State, Thing, _Record
from .scope import scope_filter

R = TypeVar("R", bound=_Record)
COLLECTIONS = ("items", "passages", "things", "links", "settings")
RULE_VERSION = 1  # until settings names another


def _doc(record: _Record) -> dict:
    return record.model_dump(mode="json")


class Store:
    # ---- the primitives a backend implements ----
    def _insert(self, coll: str, docs: list[dict], session: Any = None) -> None: ...
    def _find(self, coll: str, query: dict, session: Any = None) -> list[dict]: ...
    def _replace(self, coll: str, doc: dict, session: Any = None) -> None: ...  # upsert by _id
    def _update(self, coll: str, query: dict, update: dict, session: Any = None) -> None: ...
    def _transaction(self): return nullcontext()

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
        """Save what processing derived. State, visibility and owner move only through the gate."""
        if fields.keys() & {"_id", "id", "owner", "state", "visibility", "history"}:
            raise ValueError("Only gate.apply moves an item.")
        self._update("items", {"_id": item_id}, {"$set": fields})

    def add_passages(self, item_id: str, passages: list[Passage]) -> None:
        self._insert("passages", self._stamped(item_id, passages))

    def add_things(self, things: list[Thing]) -> None:
        self._insert("things", [_doc(t) for t in things])

    def add_links(self, item_id: str, links: list[Link]) -> None:
        """Insert an item's links; the things they name gain its owner as a reader."""
        docs = self._stamped(item_id, links)
        self._insert("links", docs)
        if not docs:
            return
        owner, visibility = docs[0]["owner"], docs[0]["visibility"]
        named = {"_id": {"$in": list({d[end] for d in docs for end in ("subject", "object")})}}
        update: dict = {"$addToSet": {"owners": owner}}
        if visibility == "org":
            update["$set"] = {"visibility": "org"}
        self._update("things", named, update)

    def save_move(self, item: Item) -> None:
        """Save a moved item and copy its visibility onto its passages and links, in one
        transaction; an organisation item makes the things it names organisation things.
        Only :func:`gate.apply` calls this."""
        with self._transaction() as s:
            self._replace("items", _doc(item), s)
            own = {"item": item.id}
            for coll in ("passages", "links"):
                self._update(coll, own, {"$set": {"visibility": item.visibility}}, s)
            if item.visibility == "org":
                ends = {l[e] for l in self._find("links", own, s) for e in ("subject", "object")}
                # ponytail: a thing stays org after its last org item retires; a reprocess resets it.
                self._update("things", {"_id": {"$in": list(ends)}}, {"$set": {"visibility": "org"}}, s)

    def _stamped(self, item_id: str, records: list[R]) -> list[dict]:
        item = self.get_item(item_id)
        if item is None:
            raise LookupError(f"No item {item_id!r}")
        stamp = {"item": item.id, "owner": item.owner, "visibility": item.visibility}
        return [_doc(r.model_copy(update=stamp)) for r in records]

    # ---- scoped reads: the only reads a user's request makes ----
    def items(self, user: str, scope: Scope, **match: Any) -> list[Item]:
        return self._read("items", Item, user, scope, match, versioned=False)

    def passages(self, user: str, scope: Scope, **match: Any) -> list[Passage]:
        return self._read("passages", Passage, user, scope, match)

    def things(self, user: str, scope: Scope, **match: Any) -> list[Thing]:
        return self._read("things", Thing, user, scope, match, owner_field="owners")

    def links(self, user: str, scope: Scope, **match: Any) -> list[Link]:
        return self._read("links", Link, user, scope, match)

    def _read(self, coll: str, model: type[R], user: str, scope: Scope, match: dict, *,
              owner_field: str = "owner", versioned: bool = True) -> list[R]:
        # $and: a caller's match can narrow the scope, never widen it.
        query = [scope_filter(user, scope, owner_field=owner_field), match]
        if versioned:
            query.append({"rule_version": self.rule_version()})
        return [model.model_validate(d) for d in self._find(coll, {"$and": query})]


def _matches(doc: dict, query: dict) -> bool:
    """The subset of Mongo's query language the store uses: equality (an array matches any of its
    elements), ``$in``, ``$and``, ``$or``."""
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
                if op != "$in":
                    raise NotImplementedError(op)
                ok = any(v in arg for v in values)
            else:
                ok = want in values
        if not ok:
            return False
    return True


class MemoryStore(Store):
    """In-memory, for unit tests. Does not enforce Atlas's unique indexes."""

    def __init__(self) -> None:
        self.data: dict[str, dict[str, dict]] = {c: {} for c in COLLECTIONS}

    def _insert(self, coll, docs, session=None):
        for d in docs:
            if d["_id"] in self.data[coll]:
                raise ValueError(f"Duplicate _id {d['_id']!r} in {coll}")
            self.data[coll][d["_id"]] = copy.deepcopy(d)

    def _find(self, coll, query, session=None):
        return [copy.deepcopy(d) for d in self.data[coll].values() if _matches(d, query)]

    def _replace(self, coll, doc, session=None):
        self.data[coll][doc["_id"]] = copy.deepcopy(doc)

    def _update(self, coll, query, update, session=None):
        for d in self.data[coll].values():
            if _matches(d, query):
                d.update(copy.deepcopy(update.get("$set", {})))
                for k, v in update.get("$addToSet", {}).items():
                    if v not in d.setdefault(k, []):
                        d[k].append(v)


# Indexes for the reads above and the processing steps; the scope filter's fields come last.
INDEXES = {
    "items": [IndexModel([("owner", ASCENDING), ("state", ASCENDING)]),
              IndexModel([("content_hash", ASCENDING)])],
    "passages": [IndexModel([("item", ASCENDING)]),
                 IndexModel([("rule_version", ASCENDING), ("visibility", ASCENDING), ("owner", ASCENDING)])],
    "things": [IndexModel([("rule_version", ASCENDING), ("visibility", ASCENDING), ("owners", ASCENDING)]),
               # No two things share a standard code (architecture §11).
               IndexModel([("rule_version", ASCENDING), ("codes", ASCENDING)], unique=True,
                          partialFilterExpression={"codes.0": {"$exists": True}})],
    "links": [IndexModel([("item", ASCENDING)]),
              IndexModel([("subject", ASCENDING)]),
              IndexModel([("object", ASCENDING)]),
              IndexModel([("rule_version", ASCENDING), ("visibility", ASCENDING), ("owner", ASCENDING)])],
}


def search_indexes(dimensions: int) -> dict[str, list[SearchIndexModel]]:
    """Atlas Search definitions: vector search on passages and things, keyword search on passages,
    each able to filter by the scope filter's fields. Created by T17 once the embedding model,
    and so ``dimensions``, is chosen."""
    def vector(name: str, owner_field: str) -> SearchIndexModel:
        return SearchIndexModel(name=name, type="vectorSearch", definition={"fields": [
            {"type": "vector", "path": "embedding", "numDimensions": dimensions, "similarity": "cosine"},
            *({"type": "filter", "path": p} for p in ("visibility", owner_field, "rule_version")),
        ]})

    keyword = SearchIndexModel(name="passages_text", type="search", definition={"mappings": {
        "dynamic": False,
        "fields": {"text": {"type": "string"}, "visibility": {"type": "token"},
                   "owner": {"type": "token"}, "rule_version": {"type": "number"}},
    }})
    return {"passages": [vector("passages_vector", "owner"), keyword],
            "things": [vector("things_vector", "owners")]}


class MongoStore(Store):
    """MongoDB Atlas (or Atlas Local). The connection is T10's: ``WDB_MONGODB_URI``, database ``wdb``
    unless the URI names one; ``prefix`` keeps tests' collections apart from the real ones."""

    def __init__(self, uri: str, *, prefix: str = "") -> None:
        # connect=False defers even the SRV lookup to the first query. Not strict, unlike T10:
        # Atlas Search ($search, $vectorSearch, createSearchIndexes) is outside Stable API v1.
        self.client = MongoClient(
            uri, connect=False, server_api=ServerApi("1", deprecation_errors=True)
        )
        db = self.client.get_default_database("wdb")
        self.collections = {c: db[prefix + c] for c in COLLECTIONS}

    def ensure_indexes(self) -> None:
        for coll, indexes in INDEXES.items():
            self.collections[coll].create_indexes(indexes)

    def ensure_search_indexes(self, dimensions: int) -> None:
        for coll, indexes in search_indexes(dimensions).items():
            self.collections[coll].create_search_indexes(indexes)

    def _insert(self, coll, docs, session=None):
        if docs:
            self.collections[coll].insert_many(docs, session=session)

    def _find(self, coll, query, session=None):
        return list(self.collections[coll].find(query, session=session))

    def _replace(self, coll, doc, session=None):
        self.collections[coll].replace_one({"_id": doc["_id"]}, doc, upsert=True, session=session)

    def _update(self, coll, query, update, session=None):
        self.collections[coll].update_many(query, update, session=session)

    @contextmanager
    def _transaction(self) -> Iterator[Any]:
        with self.client.start_session() as s, s.start_transaction():
            yield s
