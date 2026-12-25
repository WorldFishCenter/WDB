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
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from wdb_answer import Backends
from wdb_process import process
from wdb_process.duplicates import cached_duplicates, claim_refresh, peek_counts, release_refresh
from wdb_process.extract import PART_OF, as_part_of, format_blind, part_of
from wdb_process.receive import Unreadable, receive, receive_link
from wdb_process.refresh import display_name, is_version_name, refresh, version_name
from wdb_process.things import undo_merge
from wdb_store import gate
from wdb_store.files import object_path
from wdb_store.gate import Caller
from wdb_store.models import Item, ItemType, Link, State, Thing, kind_of
from wdb_store.store import Store

from . import catalog
from .auth import Caller as Who, Role, authorized_origins, current_user, from_queue
from .catalog import Browse
from .claude_key import NO_KEY, own_claude, with_own_key
from .wiring import BackendsDep, FilesDep, StoreDep, backends


def _caller(who: Annotated[Who, Depends(current_user)]) -> Caller:
    return Caller(who.id, admin=who.role == Role.CURATOR, name=who.name)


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


def public_thing(t: Thing) -> dict:
    # Never owners (who has private items about it) nor the embedding.
    return t.model_dump(mode="json", by_alias=False, include={"id", "category", "name", "aliases",
                                                              "codes", "description", "visibility"})


def _link(link: Link) -> dict:
    return link.model_dump(mode="json", by_alias=False, include={
        "id", "subject", "relation", "object", "quote", "basis", "model", "note", "author_name", "at"})


def _open(store: Store, by: Caller, item_id: str) -> Item:
    """The item if ``by`` may open it; 404 otherwise, so an id never says that a private item exists."""
    found = store.open_items(by.user, by.admin, item_id=item_id)
    if not found:
        raise HTTPException(404, "No such item.")
    return found[0]


def read_item(store: Store, by: Caller, item_id: str) -> tuple[Item, list[Link], list[Thing]]:
    """An item ``by`` may open (404 otherwise), its links and the things they name: what its page
    reads, and the Claude connector's ``wdb_get_item``."""
    item = _open(store, by, item_id)
    links = store.item_links(item.id)
    return item, links, store.things_by_ids(list({e for l in links for e in (l.subject, l.object)} - {item.id}))


def _process(b: Backends, item_id: str, last: bool = True) -> Item | None:
    """Read with its owner's own Claude API key (T58): without one, the item fails saying so.
    Without a queue nothing retries, so every try is the last."""
    item = b.store.get_item(item_id)
    own = own_claude(b, item.owner) if item else b
    if own is None:
        if item.state is not State.PROCESSING:
            return item
        return gate.apply(b.store, item_id, "fail", by=None, note=f"{NO_KEY} Then try again.")
    return process(own.store, own.files, item_id, own.claude, own.embedder, last=last)


def _enqueue(b: Backends, item_id: str, tasks: BackgroundTasks) -> None:
    if b.queue:
        b.queue(item_id)
    else:
        tasks.add_task(_process, b, item_id)


def _origin(origin: str | None) -> None:
    """A browser uploads only from the web app: its origin is the upload session's CORS."""
    if origin not in authorized_origins():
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
    processed at once. The same content the user can already see returns that item instead.
    Without a Claude API key of their own nothing is added: WDB could not read it."""
    with_own_key(b, by.user)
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
    if not is_version_name(body.file, body.hash) or not b.files.exists(item.id, body.file):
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


def _browse_json(page: catalog.BrowsePage, by: Caller) -> dict:
    return {
        "items": [_row(e.item, by) | {"places": e.places, "connections": e.connections} for e in page.entries],
        "total": page.total,
        "facets": page.facets,
    }


@router.get("/library")
def library(f: Annotated[Browse, Query()], store: StoreDep, by: By) -> dict:
    """Every item the caller may read, the organisation's and their own (the scope filter), one page
    at a time."""
    return _browse_json(catalog.browse_library(store, by, f), by)


@router.get("/items")
def mine(f: Annotated[Browse, Query()], store: StoreDep, by: By) -> dict:
    """The caller's own items, in every state they may open, one page at a time."""
    return _browse_json(catalog.browse_mine(store, by, f), by)


@router.get("/search")
def search(store: StoreDep, by: By, q: str = "", limit: Annotated[int, Query(ge=1, le=20)] = 5) -> dict:
    """Search everywhere: the items and things the caller may read, and their own conversations."""
    found = catalog.search_everywhere(store, by, q, limit=limit)
    return {
        "items": [_row(i, by) for i in found.items],
        "total_items": found.total_items,
        "things": [public_thing(t) for t in found.things],
        "conversations": [{"id": c.id, "title": c.title, "created": c.created} for c in found.conversations],
    }


@router.get("/overview")
def overview(f: Annotated[Browse, Query()], store: StoreDep, by: By) -> dict:
    """What the knowledge base the caller may read holds (T30)."""
    return catalog.overview(store, by, f)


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
    item, links, things = read_item(store, by, item_id)
    mine = by.admin or by.user == item.owner
    return {
        "item": _item(item),
        "links": [_link(l) | {"can_remove": gate.can_remove_link(item, l, by)} for l in links],
        "things": {t.id: public_thing(t) for t in things},
        "merges": [m.model_dump(mode="json", by_alias=False, include={
            "id", "thing", "mention", "method", "model", "at", "applied"})
                   for m in store.merges(item.id)] if mine else [],
        "can": asdict(gate.allowed(item, by)),
    }


@router.get("/graph")
def graph(store: StoreDep, by: By) -> dict:
    """The map (T40): every thing and link the caller may read, each thing with the items that
    mention it (an item's "about" links, and the links it states between things), ideas included."""
    data = catalog.graph_data(store, by)
    return {
        "things": [public_thing(t) | {"items": item_ids} for t, item_ids in data.things],
        "links": [_link(lk) | {"item": lk.item} for lk in data.links],
        "items": {i: {"title": item.title, "kind": item.kind} for i, item in data.items.items()},
    }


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
    shown = display_name(name, item.content_hash)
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
    return [public_thing(t) for t in catalog.linkable_things(store, item, q=q)]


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
    if (relation := as_part_of(relation)) == PART_OF:
        cats = {t.id: t.category for t in store.things_by_ids([body.subject, body.object])}
        if not part_of(relation, cats.get(body.subject, ""), cats.get(body.object, "")):
            raise HTTPException(400, "“Part of” joins two projects, from the part to its whole.")
    now =datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return Link(rule_version=store.rule_version(), subject=body.subject, relation=relation,
                object=body.object, note=note, basis="curated", model="", author=by.user,
                author_name=by.name, at=now, **fields)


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


def _reviewer(b: Backends, admin: str):
    """Claude for the duplicates review, on the admin's own key; without one the candidates stand unreviewed."""
    own = own_claude(b, admin)
    return own.claude if own else None


def _refresh_duplicates_bg(request: Request, store: Store, key: tuple, admin: str) -> None:
    """Recompute the duplicates cache in the background; never raises into the ASGI server."""
    try:
        b = backends(request)
        cached_duplicates(b.store, b.embedder, files=b.files, claude=_reviewer(b, admin))
    except Exception:
        logging.getLogger("wdb_api.items").warning("background duplicate scan failed", exc_info=True)
    finally:
        release_refresh(store, key)


@router.get("/admin/counts")
def admin_counts(request: Request, store: StoreDep, by: By, tasks: BackgroundTasks) -> dict:
    """Admin: counts for header notification badges (items waiting for review, and possible
    duplicates from the versioned cache). When the store changed since the last duplicate scan,
    returns the last cached count immediately and refreshes the cache in the background."""
    if not by.admin:
        raise HTTPException(403, "Only an admin sees review and duplicate counts.")
    review_n = len(store.open_items(by.user, True, brief=True, state=State.PENDING.value))
    dup_n, fresh, key = peek_counts(store)
    if not fresh:
        can_run = request.app.state.backends is not None or request.app.state.backend_mode == "live"
        if can_run and claim_refresh(store, key):
            tasks.add_task(_refresh_duplicates_bg, request, store, key, by.user)
    return {"review": review_n, "duplicates": dup_n, "duplicates_stale": not fresh}


@router.get("/duplicates")
def duplicates(b: BackendsDep, by: By) -> dict:
    """An admin's list of things and items that may be the same (T51), dismissed pairs, and the
    merges of two things that stand, to undo. Nothing merges by itself."""
    if not by.admin:
        raise HTTPException(403, "Only an admin reviews duplicates.")
    found = cached_duplicates(b.store, b.embedder, files=b.files, claude=_reviewer(b, by.user))
    merged = b.store.thing_merges()
    raw_dismissed = b.store.dismissed_duplicates()
    thing_ids = list({m.thing for m in merged}
                     | {eid for d in raw_dismissed if d["kind"] == "thing" for eid in (d["a"], d["b"])})
    things_by_id = {t.id: t for t in b.store.things_by_ids(thing_ids)} if thing_ids else {}
    item_ids = {eid for d in raw_dismissed if d["kind"] == "item" for eid in (d["a"], d["b"])}
    items_by_id = ({i.id: i for i in b.store.open_items("", True, brief=True, item_ids=item_ids)}
                   if item_ids else {})
    dismissed = []
    for d in raw_dismissed:
        if d["kind"] == "thing" and d["a"] in things_by_id and d["b"] in things_by_id:
            ta, tb = things_by_id[d["a"]], things_by_id[d["b"]]
            dismissed.append({"id": d["_id"], "kind": "thing",
                              "a": {"id": ta.id, "name": ta.name, "category": ta.category},
                              "b": {"id": tb.id, "name": tb.name, "category": tb.category},
                              "at": d["at"]})
        elif d["kind"] == "item" and d["a"] in items_by_id and d["b"] in items_by_id:
            ia, ib = items_by_id[d["a"]], items_by_id[d["b"]]
            dismissed.append({"id": d["_id"], "kind": "item",
                              "a": {"id": ia.id, "name": ia.title or ia.id},
                              "b": {"id": ib.id, "name": ib.title or ib.id},
                              "at": d["at"]})
    pair_thing_ids = {t.id for p in found["things"] for t in (p["a"], p["b"])}
    item_counts = b.store.thing_item_counts(pair_thing_ids)
    return {
        "things": [p | {"a": public_thing(p["a"]) | {"items": item_counts.get(p["a"].id, 0)},
                        "b": public_thing(p["b"]) | {"items": item_counts.get(p["b"].id, 0)}}
                   for p in found["things"]],
        "items": [p | {"a": _item(p["a"]), "b": _item(p["b"])} for p in found["items"]],
        "merged": [{"id": m.id, "kept": public_thing(things_by_id[m.thing]) if m.thing in things_by_id else None,
                    "gone": {k: m.mention[k] for k in ("name", "category")}, "at": m.at}
                   for m in merged],
        "dismissed": dismissed,
    }


class DismissBody(BaseModel):
    kind: Literal["thing", "item"]
    a: str
    b: str


@router.post("/duplicates/dismiss")
def dismiss_duplicate(body: DismissBody, store: StoreDep, by: By) -> dict:
    """An admin says two things or items are NOT duplicates: keep both and hide the pair."""
    if not by.admin:
        raise HTTPException(403, "Only an admin dismisses duplicates.")
    try:
        doc = store.dismiss_duplicate(body.kind, body.a, body.b, by.user)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"dismissed": doc["_id"]}


@router.delete("/duplicates/dismiss/{dismissal_id}")
def undismiss_duplicate(dismissal_id: str, store: StoreDep, by: By) -> dict:
    """Restore a dismissed duplicate pair."""
    if not by.admin:
        raise HTTPException(403, "Only an admin restores dismissed duplicates.")
    try:
        store.undismiss_duplicate(dismissal_id)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    return {"restored": dismissal_id}


@router.delete("/things/{thing_id}/aliases")
def remove_thing_alias(thing_id: str, alias: str, store: StoreDep, by: By) -> dict:
    """Admin: remove a misplaced alias from a thing."""
    if not by.admin:
        raise HTTPException(403, "Only an admin edits thing aliases.")
    try:
        thing = store.remove_thing_alias(thing_id, alias)
    except (LookupError, ValueError) as e:
        raise HTTPException(404, str(e)) from e
    return {"thing": public_thing(thing)}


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
    return {"thing": public_thing(thing)}
