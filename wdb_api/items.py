"""Add and review on the new core (architecture §5–6, roadmap T22): add a file, link, note or idea;
an item's page; the admin queue; and the map of what a reader may see (T40). Every state change is
a :func:`wdb_store.gate.apply`; who may open an item is :func:`wdb_store.scope.item_access`.
Processing goes on the Cloud Tasks queue, which calls ``/tasks/process/{id}`` back; without a queue
(locally, in tests) it runs after the response.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from wdb_answer import Backends, live_backends
from wdb_process import process
from wdb_process.extract import format_blind
from wdb_process.receive import Unreadable, receive, receive_link
from wdb_process.things import undo_merge
from wdb_store import gate
from wdb_store.gate import Caller
from wdb_store.models import Item, ItemType, Link, State, Thing, kind_of

from .auth import Caller as Who, Role, current_user, from_queue


def cloud_tasks(queue: str, url: str, account: str) -> Callable[[str], None]:
    """One Cloud Task per item: POST ``{url}/tasks/process/{id}`` with an identity token for
    ``account``; Cloud Tasks retries what fails."""
    from google.cloud import tasks_v2

    client = tasks_v2.CloudTasksClient()

    def enqueue(item_id: str) -> None:
        client.create_task(parent=queue, task={
            "http_request": {"http_method": tasks_v2.HttpMethod.POST,
                             "url": f"{url}/tasks/process/{item_id}",
                             "oidc_token": {"service_account_email": account, "audience": url}},
            "dispatch_deadline": {"seconds": 900}})  # Cloud Run's request timeout
    return enqueue


def backends_from_env(cost_log) -> Backends | None:
    """Atlas from ``WDB_MONGODB_URI`` and GCS. Live models when both API keys are set, each answering
    job's Claude calls counted in ``cost_log``; else processing replays with nothing recorded, so
    every item fails honestly, and answering stays off (``app._live_env``). None without Atlas."""
    uri = os.environ.get("WDB_MONGODB_URI")
    if not uri:
        return None
    from wdb_store.files import GcsFiles
    from wdb_store.store import MongoStore

    store, files = MongoStore(uri), GcsFiles()
    if os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("VOYAGE_API_KEY"):
        import anthropic

        from cost_sim.tracker import TrackingClient

        real = anthropic.Anthropic()
        b = live_backends(store, files, lambda job: TrackingClient(real, cost_log, job))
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
        state.backends = backends_from_env(state.cost_log)
    if state.backends is None:
        raise HTTPException(503, "WDB needs Atlas: set WDB_MONGODB_URI.")
    return state.backends


def _caller(who: Annotated[Who, Depends(current_user)]) -> Caller:
    return Caller(who.id, admin=who.role == Role.CURATOR, name=who.name)


BackendsDep = Annotated[Backends, Depends(backends)]
By = Annotated[Caller, Depends(_caller)]
router = APIRouter()


def _item(item: Item) -> dict:
    return item.model_dump(mode="json", by_alias=False, exclude={"steps", "content_hash"})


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


def _open(b: Backends, by: Caller, item_id: str) -> Item:
    """The item if ``by`` may open it; 404 otherwise, so an id never says that a private item exists."""
    found = b.store.open_items(by.user, by.admin, _id=item_id)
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
            parties = os.environ.get("CLERK_AUTHORIZED_PARTIES", "http://localhost:3000").split(",")
            if body.origin not in parties:
                raise ValueError("Unknown origin.")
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
    item = _open(b, by, item_id)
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


@router.post("/requeue")
def requeue(b: BackendsDep, by: By, tasks: BackgroundTasks, minutes: int = 60) -> dict:
    """An admin reads again the items left being read for over ``minutes`` (an attempt takes at
    most 15)."""
    if not by.admin:
        raise HTTPException(403, "Only an admin re-queues items.")
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    stuck = [i.id for i in b.store.open_items(by.user, True, state=State.PROCESSING.value)
             if datetime.fromisoformat(i.history[-1].at) < since]
    for item_id in stuck:
        _enqueue(b, item_id, tasks)
    return {"requeued": stuck}


@router.get("/items")
def mine(b: BackendsDep, by: By) -> list[dict]:
    """The caller's own items, newest first."""
    items = b.store.open_items(by.user, False, owner=by.user)
    return [_row(i, by) for i in sorted(items, key=lambda i: i.history[0].at, reverse=True)]


@router.get("/review")
def review(b: BackendsDep, by: By,
           state: Literal["pending", "deleted", "processing"] = "pending") -> list[dict]:
    """The admin queue: items waiting to join the organisation, deleted ones, or the ones being
    read (so the admin sees which are stuck), oldest first."""
    if not by.admin:
        raise HTTPException(403, "Only an admin reviews.")
    items = b.store.open_items(by.user, True, state=state)
    return [_row(i, by) for i in sorted(items, key=lambda i: i.history[-1].at)]


@router.get("/items/{item_id}")
def page(item_id: str, b: BackendsDep, by: By) -> dict:
    """An item's page: its description, the links found and the things they name, its merges."""
    item = _open(b, by, item_id)
    links = b.store.item_links(item.id)
    ends = list({e for l in links for e in (l.subject, l.object)} - {item.id})
    mine = by.admin or by.user == item.owner
    return {
        "item": _item(item),
        "links": [_link(l) | {"can_remove": gate.can_remove_link(item, l, by)} for l in links],
        "things": {t.id: _thing(t) for t in b.store.things_by_ids(ends)},
        "merges": [m.model_dump(mode="json", by_alias=False, include={
            "id", "thing", "mention", "method", "model", "at", "applied"})
                   for m in b.store.merges(item.id)] if mine else [],
        "can": asdict(gate.allowed(item, by)),
    }


@router.get("/graph")
def graph(b: BackendsDep, by: By) -> dict:
    """The map (T40): every thing and link the caller may read, each thing with the items that
    mention it (an item's "about" links, and the links it states between things), ideas included."""
    things = {t.id: t for t in b.store.things(by.user, "both")}
    items = {i.id: i for i in b.store.items(by.user, "both")}
    mentions: dict[str, set[str]] = {t: set() for t in things}
    links = []
    for link in b.store.links(by.user, "both"):
        ends = {link.object} if link.relation == "about" else {link.subject, link.object}
        if link.item not in items or not ends <= things.keys():
            continue
        for end in ends:
            mentions[end].add(link.item)
        if link.relation != "about":
            links.append(_link(link) | {"item": link.item})
    cited = set().union(*mentions.values())
    return {"things": [_thing(t) | {"items": sorted(mentions[t.id])} for t in things.values()],
            "links": links,
            "items": {i: {"title": items[i].title, "kind": items[i].kind} for i in sorted(cited)}}


class EditBody(BaseModel):
    title: str | None = None
    summary: str | None = None
    grain: str | None = None  # a dataset's grain, written or confirmed as it stands
    type: ItemType | None = None  # its kind follows (T29)


@router.patch("/items/{item_id}")
def edit(item_id: str, body: EditBody, b: BackendsDep, by: By) -> dict:
    """The owner edits their item's description before it joins the organisation; an admin edits
    at review and after."""
    item = _open(b, by, item_id)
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
        b.store.update_item(item.id, fields)
    return {"item": _item(item.model_copy(update=fields))}


def _editable(b: Backends, by: Caller, item_id: str) -> Item:
    item = _open(b, by, item_id)
    if not gate.can_edit(item, by):
        raise HTTPException(403, "You cannot change this item's links now.")
    return item


@router.get("/items/{item_id}/things")
def linkable(item_id: str, b: BackendsDep, by: By, q: str = "") -> list[dict]:
    """Things a curated link on this item may join, whose name or other names hold ``q``; with no
    ``q``, the things the item already links."""
    item = _editable(b, by, item_id)
    things = b.store.linkable(item)
    if q.strip():
        q = q.strip().casefold()
        # ponytail: a scan of the things in scope; a text index if there are tens of thousands.
        found = [t for t in things if any(q in n.casefold() for n in (t.name, *t.aliases))]
    else:
        ends = {e for lk in b.store.item_links(item.id) for e in (lk.subject, lk.object)}
        found = [t for t in things if t.id in ends]
    return [_thing(t) for t in sorted(found, key=lambda t: t.name.casefold())[:20]]


class CuratedBody(BaseModel):
    subject: str
    relation: str
    object: str
    note: str


def _curated(b: Backends, by: Caller, item: Item, body: CuratedBody, **fields) -> Link:
    relation, note = body.relation.strip(), body.note.strip()
    if not (relation and note):
        raise HTTPException(400, "A connection needs a relation and a note saying why.")
    if body.subject == body.object:
        raise HTTPException(400, "A connection joins two different things.")
    if why := format_blind(relation, relation=True):
        raise HTTPException(400, f"Not a connection WDB keeps: {why}.")
    return Link(rule_version=b.store.rule_version(), subject=body.subject, relation=relation,
                object=body.object, note=note, basis="curated", model="", author=by.user,
                author_name=by.name, at=gate._now(), **fields)


@router.post("/items/{item_id}/links")
def add_link(item_id: str, body: CuratedBody, b: BackendsDep, by: By) -> dict:
    """The owner or an admin adds a connection the item does not state in words (T24)."""
    item = _editable(b, by, item_id)
    link = _curated(b, by, item, body)
    _put(b, item, link)
    return {"link": _link(link)}


@router.patch("/items/{item_id}/links/{link_id}")
def edit_link(item_id: str, link_id: str, body: CuratedBody, b: BackendsDep, by: By) -> dict:
    """Change a curated link; its author and date become the editor's."""
    item = _editable(b, by, item_id)
    if not any(lk.id == link_id and lk.basis == "curated" for lk in b.store.item_links(item.id)):
        raise HTTPException(404, "No such curated link on this item.")
    link = _curated(b, by, item, body, id=link_id)
    _put(b, item, link)
    return {"link": _link(link)}


def _put(b: Backends, item: Item, link: Link) -> None:
    try:
        b.store.put_curated_link(item.id, link)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


class MoveBody(BaseModel):
    note: str | None = None


@router.post("/items/{item_id}/{action}")
def move(item_id: str, action: Literal["share", "approve", "return", "retry", "delete", "restore"],
         body: MoveBody, b: BackendsDep, by: By, tasks: BackgroundTasks) -> dict:
    """Share or retry a failed item (owner), approve or return with a reason, restore a deleted
    one (admin), delete (owner or admin): each is one gate move."""
    _open(b, by, item_id)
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
    item = _open(b, by, item_id)
    if not gate.allowed(item, by).erase:
        raise HTTPException(409 if by.admin else 403, "Only an admin erases, and only a deleted item.")
    b.files.delete(item.id)
    b.store.erase_item(item.id)
    return {"erased": item.id}


@router.delete("/items/{item_id}/links/{link_id}")
def remove_link(item_id: str, link_id: str, b: BackendsDep, by: By) -> dict:
    """An admin removes a wrong link the system found; whoever may edit the item removes a curated one."""
    item = _open(b, by, item_id)
    link = next((lk for lk in b.store.item_links(item.id) if lk.id == link_id), None)
    if link is None:
        raise HTTPException(404, "No such link on this item.")
    if not gate.can_remove_link(item, link, by):
        raise HTTPException(403, "Only an admin removes links WDB found.")
    b.store.remove_link(item.id, link_id)
    return {"removed": link_id}


@router.post("/merges/{merge_id}/undo")
def undo(merge_id: str, b: BackendsDep, by: By) -> dict:
    """An admin undoes a wrong merge from the item's merge log."""
    if not by.admin:
        raise HTTPException(403, "Only an admin undoes merges.")
    try:
        thing = undo_merge(b.store, b.embedder, merge_id, by.user)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return {"thing": _thing(thing)}
