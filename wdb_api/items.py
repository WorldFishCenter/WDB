"""Add and review on the new core (architecture §5–6, roadmap T22): add a file, link, note or idea;
an item's page; the admin queue; the map of what a reader may see (T40); the Library and Search
everywhere (T46); the Overview's counts (T30); new versions, uploaded or found by the weekly check of
links (T50); possible duplicates and merging two things (T51). Every state change is a
:func:`wdb_store.gate.apply`; who may open an item is :func:`wdb_store.scope.item_access`.
Processing goes on the Cloud Tasks queue, which calls ``/tasks/process/{id}`` back; without a queue
(locally, in tests) it runs after the response.
"""

from __future__ import annotations

import logging
import os
import threading
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from wdb_answer import Backends, live_backends
from wdb_process import process
from wdb_process.extract import format_blind
from wdb_process.receive import Unreadable, receive, receive_link
from wdb_process.refresh import refresh, version_name
from wdb_process.things import possible_duplicates, undo_merge
from wdb_store import gate
from wdb_store.files import object_path
from wdb_store.gate import Caller
from wdb_store.models import Item, ItemType, Link, State, Thing, kind_of
from wdb_store.store import Store

from .auth import Caller as Who, Role, current_user, from_queue


def cloud_tasks(queue: str, url: str, account: str) -> Callable[..., None]:
    """One Cloud Task per item: POST ``{url}/tasks/{task}/{id}`` (process, or refresh) with an
    identity token for ``account``; Cloud Tasks retries what fails."""
    from google.cloud import tasks_v2

    client = tasks_v2.CloudTasksClient()

    def enqueue(item_id: str, task: str = "process") -> None:
        client.create_task(parent=queue, task={
            "http_request": {"http_method": tasks_v2.HttpMethod.POST,
                             "url": f"{url}/tasks/{task}/{item_id}",
                             "oidc_token": {"service_account_email": account, "audience": url}},
            "dispatch_deadline": {"seconds": 900}})  # Cloud Run's request timeout
    return enqueue


def backends_from_env(cost_log, store: Store | None = None) -> Backends | None:
    """Atlas from ``WDB_MONGODB_URI`` and GCS. Live models when both API keys are set, each answering
    job's Claude calls counted in ``cost_log``; else processing replays with nothing recorded, so
    every item fails honestly, and answering stays off (``app._live_env``). None without Atlas."""
    uri = os.environ.get("WDB_MONGODB_URI")
    if not uri:
        return None
    from wdb_store.files import GcsFiles
    from wdb_store.store import MongoStore

    store, files = store or MongoStore(uri), GcsFiles()
    if os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("VOYAGE_API_KEY"):
        import anthropic

        from cost_sim.tracker import TrackingClient

        real = anthropic.Anthropic()
        b = live_backends(store, files, lambda job: TrackingClient(real, cost_log, job), cost_log=cost_log)
    else:
        from wdb_answer.claude import ReplayClaude
        from wdb_process.describe import ReplayDescriber
        from wdb_process.embed import ReplayEmbedder, ReplayReranker
        from wdb_process.extract import ReplayExtractor
        from wdb_process.things import ReplayMatcher

        b = Backends(store, files, ReplayClaude(), ReplayEmbedder({}), ReplayReranker({}),
                     ReplayDescriber({}), ReplayExtractor({}), ReplayMatcher({}))
    if queue := os.environ.get("WDB_TASKS_QUEUE"):
        b.queue = cloud_tasks(queue, os.environ["WDB_TASKS_URL"], os.environ["WDB_TASKS_SA"])
    return b


def backends(request: Request) -> Backends:
    """WDB's one setup, built on first use (tests inject theirs at startup)."""
    state = request.app.state
    if state.backends is None:
        state.backends = backends_from_env(state.cost_log, getattr(state, "store", None))
    if state.backends is None:
        raise HTTPException(503, "WDB needs Atlas: set WDB_MONGODB_URI.")
    return state.backends


def store(request: Request) -> Store:
    """The store alone, for a request that only reads or moves items: a cold start builds no model
    client for it (:func:`backends` builds them on the first request that needs one)."""
    state = request.app.state
    if state.backends is not None:
        return state.backends.store
    if getattr(state, "store", None) is None:
        if not (uri := os.environ.get("WDB_MONGODB_URI")):
            raise HTTPException(503, "WDB needs Atlas: set WDB_MONGODB_URI.")
        from wdb_store.store import MongoStore

        state.store = MongoStore(uri)
    return state.store


def files(request: Request):
    """The originals alone, as :func:`store` the store."""
    state = request.app.state
    if state.backends is not None:
        return state.backends.files
    if getattr(state, "files", None) is None:
        from wdb_store.files import GcsFiles

        state.files = GcsFiles()
    return state.files


def _caller(who: Annotated[Who, Depends(current_user)]) -> Caller:
    return Caller(who.id, admin=who.role == Role.CURATOR, name=who.name)


BackendsDep = Annotated[Backends, Depends(backends)]
StoreDep = Annotated[Store, Depends(store)]
FilesDep = Annotated[Any, Depends(files)]
By = Annotated[Caller, Depends(_caller)]
router = APIRouter()


def _item(item: Item) -> dict:
    # An earlier version's text and hash stay in Atlas: its page lists when each version was read.
    return item.model_dump(mode="json", by_alias=False, exclude={
        "steps": True, "content_hash": True, "etag": True,
        "versions": {"__all__": {"text", "content_hash"}}}) | {"as_of": item.as_of}


def _row(item: Item, by: Caller) -> dict:
    """An item in a list, with what the reader may do with it (the type picker needs ``edit``)."""
    return _item(item) | {"can": asdict(gate.allowed(item, by))}


def _thing(t: Thing) -> dict:
    # Never owners (who has private items about it) nor the embedding.
    return t.model_dump(mode="json", by_alias=False, include={"id", "category", "name", "aliases",
                                                              "codes", "description", "visibility"})


def _link(link: Link) -> dict:
    return link.model_dump(mode="json", by_alias=False, include={
        "id", "subject", "relation", "object", "quote", "basis", "model", "note", "author_name", "at"})


def _open(store: Store, by: Caller, item_id: str) -> Item:
    """The item if ``by`` may open it; 404 otherwise, so an id never says that a private item exists."""
    found = store.open_items(by.user, by.admin, _id=item_id)
    if not found:
        raise HTTPException(404, "No such item.")
    return found[0]


def _process(b: Backends, item_id: str, last: bool = True) -> Item | None:
    """Without a queue nothing retries, so every try is the last."""
    return process(b.store, b.files, item_id, b.describer, b.embedder, b.extractor, b.matcher, last=last)


def _enqueue(b: Backends, item_id: str, tasks: BackgroundTasks) -> None:
    if b.queue:
        b.queue(item_id)
    else:
        tasks.add_task(_process, b, item_id)


def _origin(origin: str | None) -> None:
    """A browser uploads only from the web app: its origin is the upload session's CORS."""
    if origin not in os.environ.get("CLERK_AUTHORIZED_PARTIES", "http://localhost:3000").split(","):
        raise ValueError("Unknown origin.")


class AddBody(BaseModel):
    kind: Literal["file", "link", "note", "idea"]
    share: bool = False
    name: str | None = None          # file
    hash: str | None = None          # file: "sha256:<hex>", computed by the browser
    size: int | None = None          # file
    content_type: str = ""           # file
    origin: str | None = None        # file: the app's origin, for the upload's CORS
    url: str | None = None           # link
    text: str | None = None          # note, idea


@router.post("/items")
def add(body: AddBody, b: BackendsDep, by: By, tasks: BackgroundTasks) -> dict:
    """Add something. A file returns where the browser uploads it; a link, note or idea is
    processed at once. The same content the user can already see returns that item instead."""
    try:
        if body.kind == "file":
            if not (body.name and body.hash and body.size):
                raise ValueError("A file needs its name, hash and size.")
            _origin(body.origin)
            item, new = receive(b.store, by.user, name=body.name, file_hash=body.hash,
                                share=body.share, owner_name=by.name)
            upload = b.files.upload_url(item.id, body.name, content_type=body.content_type,
                                           size=body.size, origin=body.origin) if new else None
            return {"item": _item(item), "new": new, "upload_url": upload}
        if body.kind == "link":
            item, new = receive_link(b.store, b.files, by.user, body.url or "", share=body.share,
                                     owner_name=by.name)
        else:
            if not (body.text or "").strip():
                raise ValueError(f"Write the {body.kind} first.")
            item, new = receive(b.store, by.user, text=body.text.strip(), kind=body.kind,
                                share=body.share, owner_name=by.name)
    except (ValueError, Unreadable) as e:
        raise HTTPException(400, str(e)) from e
    if new:
        _enqueue(b, item.id, tasks)
    return {"item": _item(item), "new": new, "upload_url": None}


@router.post("/items/{item_id}/uploaded")
def uploaded(item_id: str, b: BackendsDep, by: By, tasks: BackgroundTasks) -> dict:
    """The browser finished uploading the original: process it."""
    item = _open(b.store, by, item_id)
    if item.owner != by.user or item.state is not State.PROCESSING or not item.file:
        raise HTTPException(409, "Nothing is waiting for an upload here.")
    _enqueue(b, item.id, tasks)
    return {"item": _item(item)}


QUEUE_ATTEMPTS = 3  # the wdb-process queue's max attempts (RUNNING.md): change both together


@router.post("/tasks/process/{item_id}", dependencies=[Depends(from_queue)])
def process_task(item_id: str, b: BackendsDep,
                 retries: Annotated[int, Header(alias="X-CloudTasks-TaskRetryCount")] = 0) -> dict:
    """The queue's call: process the item. An error that may pass answers 500, so Cloud Tasks
    retries; on the queue's last attempt it fails the item instead."""
    item = _process(b, item_id, last=retries + 1 >= QUEUE_ATTEMPTS)
    return {"state": item.state if item else None}


class VersionBody(BaseModel):
    name: str
    hash: str  # "sha256:<hex>", computed by the browser
    size: int
    content_type: str = ""
    origin: str | None = None


@router.post("/items/{item_id}/versions")
def new_version(item_id: str, body: VersionBody, b: BackendsDep, by: By) -> dict:
    """Where the browser uploads a new version of the item's file (T50). Nothing changes until it is
    uploaded (:func:`version_uploaded`); the same content uploaded before needs no upload."""
    item = _open(b.store, by, item_id)
    if not gate.allowed(item, by).revise:
        raise HTTPException(403, "You cannot upload a new version of this item now.")
    try:
        if body.hash == item.content_hash:
            raise ValueError("That is the version WDB already has.")
        _origin(body.origin)
        name = version_name(body.name, body.hash)
        object_path(item.id, name)  # refuses a name that could reach outside the item's folder
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    upload = None if b.files.exists(item.id, name) else b.files.upload_url(
        item.id, name, content_type=body.content_type, size=body.size, origin=body.origin)
    return {"file": name, "upload_url": upload}


class UploadedVersion(BaseModel):
    file: str  # the name new_version gave
    hash: str


@router.post("/items/{item_id}/versions/uploaded")
def version_uploaded(item_id: str, body: UploadedVersion, b: BackendsDep, by: By, tasks: BackgroundTasks) -> dict:
    """The new version is uploaded: it becomes current, the one before joins the item's versions, and
    WDB reads it. Curated links stay; the links WDB found are found again in the new version."""
    item = _open(b.store, by, item_id)
    try:
        path = object_path(item.id, body.file)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    named = body.file.rsplit(".", 1)[0].endswith("." + body.hash.removeprefix("sha256:")[:12])
    if not named or not b.files.exists(item.id, body.file):
        raise HTTPException(409, "No new version was uploaded for this item.")
    try:
        moved = gate.apply(b.store, item.id, "revise", by=by, content={
            "file": path, "content_hash": body.hash, "source_date": None, "etag": ""})
    except gate.GateError as e:
        raise HTTPException(403 if e.forbidden else 409, str(e)) from e
    _enqueue(b, item.id, tasks)
    return {"item": _item(moved)}


def _refresh(b: Backends, item_id: str) -> str | None:
    """Ask one link whether it changed; a changed one is read again."""
    outcome = refresh(b.store, b.files, item_id)
    if outcome == "changed":
        if b.queue:
            b.queue(item_id)
        else:
            _process(b, item_id)
    return outcome


@router.post("/tasks/refresh", dependencies=[Depends(from_queue)])
def refresh_all(b: BackendsDep, tasks: BackgroundTasks) -> dict:
    """The weekly check (Cloud Scheduler calls it with the queue's identity, RUNNING.md): one task
    per item read from a link and still in use."""
    ids = b.store.linked_items()
    for item_id in ids:
        if b.queue:
            b.queue(item_id, "refresh")
        else:
            tasks.add_task(_refresh, b, item_id)
    return {"queued": len(ids)}


@router.post("/tasks/refresh/{item_id}", dependencies=[Depends(from_queue)])
def refresh_task(item_id: str, b: BackendsDep) -> dict:
    """The queue's call: check one link. A source that cannot be fetched is recorded, not retried."""
    return {"outcome": _refresh(b, item_id)}


UPLOADED_DAYS = 30  # how far back Review lists new versions people uploaded


@router.get("/refreshes")
def refreshes(store: StoreDep, by: By) -> dict:
    """Admin: when the weekly check last ran (None before its first run), the links whose last check
    found a change or could not reach them, and the new versions people uploaded in the last
    :data:`UPLOADED_DAYS` days (none waits for review), latest first."""
    if not by.admin:
        raise HTTPException(403, "Only an admin sees what changed.")
    items = store.open_items(by.user, True, brief=True)
    checked = [i for i in items if i.refresh.get("at")]
    found = [i for i in checked if i.refresh.get("outcome") in ("changed", "failed")]
    since = (datetime.now(timezone.utc) - timedelta(days=UPLOADED_DAYS)).isoformat()
    # The history records each upload (gate.NOTES), with who and when.
    upload = {i.id: h for i in items for h in i.history if h.note == gate.NOTES["revise"] and h.at >= since}
    uploaded = sorted((i for i in items if i.id in upload), key=lambda i: upload[i.id].at, reverse=True)
    return {"last": max((i.refresh["at"] for i in checked), default=None),
            "items": [_row(i, by) for i in sorted(found, key=lambda i: i.refresh["at"], reverse=True)],
            "uploaded": [_row(i, by) | {"uploaded": upload[i.id].model_dump(include={"at", "name", "actor"})}
                         for i in uploaded]}


@router.post("/requeue")
def requeue(b: BackendsDep, by: By, tasks: BackgroundTasks, minutes: int = 60) -> dict:
    """An admin reads again the items left being read for over ``minutes`` (an attempt takes at
    most 15)."""
    if not by.admin:
        raise HTTPException(403, "Only an admin re-queues items.")
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    stuck = [i.id for i in b.store.open_items(by.user, True, brief=True, state=State.PROCESSING.value)
             if datetime.fromisoformat(i.history[-1].at) < since]
    for item_id in stuck:
        _enqueue(b, item_id, tasks)
    return {"requeued": stuck}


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


DAYS = {"week": 7, "month": 30, "older": 30}  # added within, or (older) before, this many days


def _added(item: Item) -> str:
    return item.history[0].at


def _fold(text: str) -> str:
    """Case and accents aside, as the Map's search: "mocambique" finds "Moçambique"."""
    plain = (c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return "".join(plain).casefold()


def _hit(words: list[str], *texts: str) -> bool:
    text = _fold(" ".join(texts))
    return all(w in text for w in words)


def matches(q: str, *texts: str) -> bool:
    """Every word of ``q`` is in the texts, case and accents aside; an empty ``q`` keeps everything."""
    return _hit(_fold(q).split(), *texts)


def _rank(words: list[str], name: str) -> tuple[bool, bool, bool]:
    """Sorts best first: the name itself, then a name that starts with the words, then one that
    holds them."""
    name, said = _fold(name), " ".join(words)
    return name != said, not name.startswith(said), not _hit(words, name)


class _Named:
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
        words = _fold(q).split()
        return [i for i in items if _hit(words, i.title, i.summary, *self.names(i))]


def _filtered(items: list[Item], named: _Named, f: Browse) -> list[Item]:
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


def _browse(items: list[Item], named: _Named, f: Browse, by: Caller) -> dict:
    """One page of ``items`` as ``f`` asks, the total that match, and what each filter can take."""
    found = sorted(_filtered(items, named, f), key=_added, reverse=f.sort != "oldest")
    if f.sort == "connected":  # stable: the newest first among equals
        found.sort(key=lambda i: len(named.of.get(i.id, ())), reverse=True)
    places = Counter((t.id, t.name) for i in items for t in named.places(i))
    return {
        "items": [_row(i, by) | {"places": [t.name for t in named.places(i)],
                                 "connections": len(named.of.get(i.id, ()))}
                  for i in found[f.offset:f.offset + f.limit]],
        "total": len(found),
        "facets": {
            "types": _counted(Counter((i.type, i.type) for i in items if i.type)),
            "places": _counted(places),
            "owners": _counted(Counter((i.owner, i.owner_name or i.owner) for i in items)),
        },
    }


def _counted(counts: Counter) -> list[dict]:
    return sorted(({"value": v, "label": label, "n": n} for (v, label), n in counts.items()),
                  key=lambda c: c["label"].casefold())


@router.get("/library")
def library(f: Annotated[Browse, Query()], store: StoreDep, by: By) -> dict:
    """Every item the caller may read, the organisation's and their own (the scope filter), one page
    at a time."""
    return _browse(store.items(by.user, "both", brief=True), _Named(store, by), f, by)


@router.get("/items")
def mine(f: Annotated[Browse, Query()], store: StoreDep, by: By) -> dict:
    """The caller's own items, in every state they may open, one page at a time."""
    return _browse(store.open_items(by.user, False, brief=True, owner=by.user), _Named(store, by), f, by)


@router.get("/search")
def search(store: StoreDep, by: By, q: str = "", limit: Annotated[int, Query(ge=1, le=20)] = 5) -> dict:
    """Search everywhere: the items and things the caller may read, and their own conversations;
    the best few of each, by how well their name matches (:func:`_rank`), then newest or by name."""
    words = _fold(q).split()
    if not words:
        return {"items": [], "total_items": 0, "things": [], "conversations": []}
    named = _Named(store, by)
    items = sorted(named.matching(store.items(by.user, "both", brief=True), q), key=_added, reverse=True)
    items.sort(key=lambda i: _rank(words, i.title))
    things = sorted((t for t in named.things.values() if _hit(words, t.name, *t.aliases)),
                    key=lambda t: (*_rank(words, t.name), t.name.casefold()))
    talks = [c for c in store.conversations(by.user) if matches(q, c.title, *(t.message for t in c.turns))]
    return {"items": [_row(i, by) for i in items[:limit]], "total_items": len(items),
            "things": [_thing(t) for t in things[:limit]],
            "conversations": [{"id": c.id, "title": c.title, "created": c.created} for c in talks[:limit]]}


@router.get("/overview")
def overview(f: Annotated[Browse, Query()], store: StoreDep, by: By) -> dict:
    """What the knowledge base the caller may read holds (T30): the items the Library's filters keep,
    counted by type, by the places and topics they name, and by the day they were added. Counting
    only, no model call. Each count is what the Library lists for that filter."""
    named = _Named(store, by)
    items = _filtered(store.items(by.user, "both", brief=True), named, f)
    named_by = {c: Counter((t.id, t.name) for i in items for t in named.places(i, c)) for c in ("place", "topic")}
    return {"total": len(items),
            "types": _counted(Counter((i.type, i.type) for i in items if i.type)),
            "places": _counted(named_by["place"]),
            "topics": _counted(named_by["topic"]),
            "added": _counted(Counter((_added(i)[:10],) * 2 for i in items))}


@router.get("/review")
def review(store: StoreDep, by: By,
           state: Literal["pending", "deleted", "processing"] = "pending") -> list[dict]:
    """The admin queue: items waiting to join the organisation, deleted ones, or the ones being
    read (so the admin sees which are stuck), oldest first."""
    if not by.admin:
        raise HTTPException(403, "Only an admin reviews.")
    items = store.open_items(by.user, True, brief=True, state=state)
    return [_row(i, by) for i in sorted(items, key=lambda i: i.history[-1].at)]


@router.get("/items/{item_id}")
def page(item_id: str, store: StoreDep, by: By) -> dict:
    """An item's page: its description, the links found and the things they name, its merges."""
    item = _open(store, by, item_id)
    links = store.item_links(item.id)
    ends = list({e for l in links for e in (l.subject, l.object)} - {item.id})
    mine = by.admin or by.user == item.owner
    return {
        "item": _item(item),
        "links": [_link(l) | {"can_remove": gate.can_remove_link(item, l, by)} for l in links],
        "things": {t.id: _thing(t) for t in store.things_by_ids(ends)},
        "merges": [m.model_dump(mode="json", by_alias=False, include={
            "id", "thing", "mention", "method", "model", "at", "applied"})
                   for m in store.merges(item.id)] if mine else [],
        "can": asdict(gate.allowed(item, by)),
    }


@router.get("/graph")
def graph(store: StoreDep, by: By) -> dict:
    """The map (T40): every thing and link the caller may read, each thing with the items that
    mention it (an item's "about" links, and the links it states between things), ideas included."""
    things = {t.id: t for t in store.things(by.user, "both")}
    items = {i.id: i for i in store.items(by.user, "both", brief=True)}
    mentions: dict[str, set[str]] = {t: set() for t in things}
    for item, ends in store.named(by.user, "both").items():
        for end in ends & things.keys() if item in items else ():
            mentions[end].add(item)
    # Only the links between two things are read whole: an "about" link adds nothing ``named`` does not.
    links = [_link(lk) | {"item": lk.item} for lk in store.links(by.user, "both", relation={"$nin": ["about"]})
             if lk.item in items and {lk.subject, lk.object} <= things.keys()]
    cited = set().union(*mentions.values())
    return {"things": [_thing(t) | {"items": sorted(mentions[t.id])} for t in things.values()],
            "links": links,
            "items": {i: {"title": items[i].title, "kind": items[i].kind} for i in sorted(cited)}}


@router.get("/items/{item_id}/original")
def original(item_id: str, store: StoreDep, files: FilesDep, by: By) -> RedirectResponse:
    """The item's original: a link's source, or its stored file through a URL that works for a few
    minutes (:data:`wdb_store.files.DOWNLOAD_MINUTES`) and saves it under its own name."""
    item = _open(store, by, item_id)
    if not gate.allowed(item, by).download:
        raise HTTPException(404, "This item has no original you may download.")
    if item.url:
        return RedirectResponse(item.url)
    name = item.file.rsplit("/", 1)[-1]
    # A new version is stored as ``report.<hash>.pdf`` (refresh.version_name): saved as ``report.pdf``.
    shown = name.replace("." + item.content_hash.removeprefix("sha256:")[:12], "", 1)
    return RedirectResponse(files.download_url(item.id, name, filename=shown))


class EditBody(BaseModel):
    title: str | None = None
    summary: str | None = None
    grain: str | None = None  # a dataset's grain, written or confirmed as it stands
    type: ItemType | None = None  # its kind follows (T29)


@router.patch("/items/{item_id}")
def edit(item_id: str, body: EditBody, store: StoreDep, by: By) -> dict:
    """The owner edits their item's description before it joins the organisation; an admin edits
    at review and after."""
    item = _open(store, by, item_id)
    if not gate.can_edit(item, by):
        raise HTTPException(403, "You cannot edit this item now.")
    fields = body.model_dump(exclude_none=True)
    if "grain" in fields:
        if item.table is None:
            raise HTTPException(400, "Only a dataset has a grain.")
        if why := format_blind(fields["grain"], relation=False):
            raise HTTPException(400, f"Say what one row records, not the table's shape: {why}.")
        fields |= {"grain": fields["grain"].strip() or None, "grain_by": by.name or by.user}
    if "type" in fields:
        fields |= {"kind": kind_of(fields["type"]), "type_by": by.name or by.user}
    if fields:
        store.update_item(item.id, fields)
    return {"item": _item(item.model_copy(update=fields))}


def _editable(store: Store, by: Caller, item_id: str) -> Item:
    item = _open(store, by, item_id)
    if not gate.can_edit(item, by):
        raise HTTPException(403, "You cannot change this item's links now.")
    return item


@router.get("/items/{item_id}/things")
def linkable(item_id: str, store: StoreDep, by: By, q: str = "") -> list[dict]:
    """Things a curated link on this item may join, whose name or other names hold ``q``; with no
    ``q``, the things the item already links."""
    item = _editable(store, by, item_id)
    things = store.linkable(item)
    if q.strip():
        q = q.strip().casefold()
        # ponytail: a scan of the things in scope; a text index if there are tens of thousands.
        found = [t for t in things if any(q in n.casefold() for n in (t.name, *t.aliases))]
    else:
        ends = {e for lk in store.item_links(item.id) for e in (lk.subject, lk.object)}
        found = [t for t in things if t.id in ends]
    return [_thing(t) for t in sorted(found, key=lambda t: t.name.casefold())[:20]]


class CuratedBody(BaseModel):
    subject: str
    relation: str
    object: str
    note: str


def _curated(store: Store, by: Caller, item: Item, body: CuratedBody, **fields) -> Link:
    relation, note = body.relation.strip(), body.note.strip()
    if not (relation and note):
        raise HTTPException(400, "A connection needs a relation and a note saying why.")
    if body.subject == body.object:
        raise HTTPException(400, "A connection joins two different things.")
    if why := format_blind(relation, relation=True):
        raise HTTPException(400, f"Not a connection WDB keeps: {why}.")
    return Link(rule_version=store.rule_version(), subject=body.subject, relation=relation,
                object=body.object, note=note, basis="curated", model="", author=by.user,
                author_name=by.name, at=gate._now(), **fields)


@router.post("/items/{item_id}/links")
def add_link(item_id: str, body: CuratedBody, store: StoreDep, by: By) -> dict:
    """The owner or an admin adds a connection the item does not state in words (T24)."""
    item = _editable(store, by, item_id)
    link = _curated(store, by, item, body)
    _put(store, item, link)
    return {"link": _link(link)}


@router.patch("/items/{item_id}/links/{link_id}")
def edit_link(item_id: str, link_id: str, body: CuratedBody, store: StoreDep, by: By) -> dict:
    """Change a curated link; its author and date become the editor's."""
    item = _editable(store, by, item_id)
    if not any(lk.id == link_id and lk.basis == "curated" for lk in store.item_links(item.id)):
        raise HTTPException(404, "No such curated link on this item.")
    link = _curated(store, by, item, body, id=link_id)
    _put(store, item, link)
    return {"link": _link(link)}


def _put(store: Store, item: Item, link: Link) -> None:
    try:
        store.put_curated_link(item.id, link)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


class MoveBody(BaseModel):
    note: str | None = None


@router.post("/items/{item_id}/{action}")
def move(item_id: str, action: Literal["share", "approve", "return", "retry", "delete", "restore"],
         body: MoveBody, b: BackendsDep, by: By, tasks: BackgroundTasks) -> dict:
    """Share or retry a failed item (owner), approve or return with a reason, restore a deleted
    one (admin), delete (owner or admin): each is one gate move."""
    _open(b.store, by, item_id)
    try:
        moved = gate.apply(b.store, item_id, action, by=by, note=(body.note or "").strip() or None)
    except gate.GateError as e:
        raise HTTPException(403 if e.forbidden else 409, str(e)) from e
    if moved.state is State.PROCESSING:  # retried, or restored while it was being read
        _enqueue(b, item_id, tasks)
    return {"item": _item(moved)}


@router.delete("/items/{item_id}")
def erase(item_id: str, b: BackendsDep, by: By) -> dict:
    """An admin erases a deleted item for good: its files first, so a failure leaves it deleted
    and the erase can be asked again."""
    item = _open(b.store, by, item_id)
    if not gate.allowed(item, by).erase:
        raise HTTPException(409 if by.admin else 403, "Only an admin erases, and only a deleted item.")
    b.files.delete(item.id)
    b.store.erase_item(item.id)
    return {"erased": item.id}


@router.delete("/items/{item_id}/links/{link_id}")
def remove_link(item_id: str, link_id: str, store: StoreDep, by: By) -> dict:
    """An admin removes a wrong link the system found; whoever may edit the item removes a curated one."""
    item = _open(store, by, item_id)
    link = next((lk for lk in store.item_links(item.id) if lk.id == link_id), None)
    if link is None:
        raise HTTPException(404, "No such link on this item.")
    if not gate.can_remove_link(item, link, by):
        raise HTTPException(403, "Only an admin removes links WDB found.")
    store.remove_link(item.id, link_id)
    return {"removed": link_id}


@router.post("/items/{item_id}/links/{link_id}/restore")
def restore_link(item_id: str, link_id: str, store: StoreDep, by: By) -> dict:
    """Undo a removal: whoever may remove the link puts it back."""
    item = _open(store, by, item_id)
    link = store.removed_link(item.id, link_id)
    if link is None:
        raise HTTPException(404, "No such removed link on this item.")
    if not gate.can_remove_link(item, link, by):
        raise HTTPException(403, "Only an admin puts back links WDB found.")
    try:
        store.restore_link(item.id, link_id)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return {"restored": link_id}


_DUP_LOCK = threading.Lock()
_DUP_INFLIGHT: set[tuple[int, Any, int]] = set()


def _cached_duplicates(b: Backends) -> dict:
    """Return cached duplicate pairs for the current (store_version, rule_version), recomputing once
    when the store has moved since the last scan."""
    v, rv = b.store.store_version(), b.store.rule_version()
    cached = b.store.get_cache("duplicates")
    if cached and cached.get("store_version") == v and cached.get("rule_version") == rv:
        return cached
    found = possible_duplicates(b.store, b.embedder, files=b.files)
    snap = {
        "store_version": v,
        "rule_version": rv,
        "things": [p | {"a": _thing(p["a"]), "b": _thing(p["b"])} for p in found["things"]],
        "items": [p | {"a": _item(p["a"]), "b": _item(p["b"])} for p in found["items"]],
    }
    b.store.set_cache("duplicates", snap)
    return snap


def _refresh_duplicates_bg(request: Request, key: tuple[int, Any, int]) -> None:
    """Recompute the duplicates cache in the background; never raises into the ASGI server."""
    try:
        b = backends(request)
        _cached_duplicates(b)
    except Exception:
        logging.getLogger("wdb_api.items").warning("background duplicate scan failed", exc_info=True)
    finally:
        with _DUP_LOCK:
            _DUP_INFLIGHT.discard(key)


@router.get("/admin/counts")
def admin_counts(request: Request, store: StoreDep, by: By, tasks: BackgroundTasks) -> dict:
    """Admin: counts for header notification badges (items waiting for review, and possible
    duplicates from the versioned cache). When the store changed since the last duplicate scan,
    returns the last cached count immediately and refreshes the cache in the background."""
    if not by.admin:
        raise HTTPException(403, "Only an admin sees review and duplicate counts.")
    review_n = len(store.open_items(by.user, True, brief=True, state=State.PENDING.value))
    v, rv = store.store_version(), store.rule_version()
    cached = store.get_cache("duplicates")
    fresh = bool(cached and cached.get("store_version") == v and cached.get("rule_version") == rv)
    dup_n = (len(cached["things"]) + len(cached["items"])) if cached else None
    if not fresh:
        can_run = request.app.state.backends is not None or request.app.state.backend_mode == "live"
        key = (id(store), v, rv)
        if can_run:
            with _DUP_LOCK:
                if key not in _DUP_INFLIGHT:
                    _DUP_INFLIGHT.add(key)
                    tasks.add_task(_refresh_duplicates_bg, request, key)
    return {"review": review_n, "duplicates": dup_n, "duplicates_stale": not fresh}


@router.get("/duplicates")
def duplicates(b: BackendsDep, by: By) -> dict:
    """An admin's list of things and items that may be the same (T51), and the merges of two things
    that stand, to undo. Nothing merges by itself."""
    if not by.admin:
        raise HTTPException(403, "Only an admin reviews duplicates.")
    found, merged = _cached_duplicates(b), b.store.thing_merges()
    kept = {t.id: t for t in b.store.things_by_ids([m.thing for m in merged])}
    return {
        "things": found["things"],
        "items": found["items"],
        "merged": [{"id": m.id, "kept": _thing(kept[m.thing]) if m.thing in kept else None,
                    "gone": {k: m.mention[k] for k in ("name", "category")}, "at": m.at}
                   for m in merged],
    }


class MergeBody(BaseModel):
    other: str  # the thing merged into this one, which goes


@router.post("/things/{thing_id}/merge")
def merge_things(thing_id: str, body: MergeBody, store: StoreDep, by: By) -> dict:
    """An admin says two things are one (T51): ``other`` goes and all it had moves to this thing.
    Undone at ``POST /merges/{id}/undo``."""
    if not by.admin:
        raise HTTPException(403, "Only an admin merges things.")
    try:
        merge = store.merge_things(thing_id, body.other, by.user)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return {"merge": merge.id}


@router.post("/merges/{merge_id}/undo")
def undo(merge_id: str, b: BackendsDep, by: By) -> dict:
    """An admin undoes a wrong merge from the item's merge log, or a merge of two things."""
    if not by.admin:
        raise HTTPException(403, "Only an admin undoes merges.")
    try:
        thing = undo_merge(b.store, b.embedder, merge_id, by.user)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return {"thing": _thing(thing)}
