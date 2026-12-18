"""Add and review on the new core (architecture §5–6, roadmap T22): add a file, link, note or idea;
an item's page; the admin queue. Every state change is a :func:`wdb_store.gate.apply`; who may open
an item is :func:`wdb_store.scope.item_access`. Processing runs after the response, in the API's
process, until the queue arrives (T23).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel

from wdb_process import process
from wdb_process.describe import Describer
from wdb_process.embed import Embedder
from wdb_process.extract import format_blind
from wdb_process.receive import Unreadable, receive, receive_link
from wdb_process.things import undo_merge
from wdb_store import gate
from wdb_store.gate import Caller
from wdb_store.models import Item, Link, State, Thing
from wdb_store.store import Store

from .auth import Caller as Who, Role, current_user


@dataclass
class Core:
    """The new core's store, files and processing backends."""
    store: Store
    files: object
    describer: Describer
    embedder: Embedder
    extractor: Describer
    matcher: Describer


def core_from_env() -> Core | None:
    """Atlas from ``WDB_MONGODB_URI`` and GCS; live models when both API keys are set, else Replay
    with nothing recorded, so every item fails honestly. None without Atlas."""
    uri = os.environ.get("WDB_MONGODB_URI")
    if not uri:
        return None
    from wdb_process.describe import LiveDescriber, ReplayDescriber
    from wdb_process.embed import ReplayEmbedder, VoyageEmbedder
    from wdb_process.extract import LiveExtractor, ReplayExtractor
    from wdb_process.things import LiveMatcher, ReplayMatcher
    from wdb_store.files import GcsFiles
    from wdb_store.store import MongoStore

    if os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("VOYAGE_API_KEY"):
        backends = LiveDescriber(), VoyageEmbedder(), LiveExtractor(), LiveMatcher()
    else:
        backends = ReplayDescriber({}), ReplayEmbedder({}), ReplayExtractor({}), ReplayMatcher({})
    return Core(MongoStore(uri), GcsFiles(), *backends)


def _core(request: Request) -> Core:
    # Built on first use, so the answering routes start without Atlas or GCS.
    state = request.app.state
    if getattr(state, "core", None) is None:
        state.core = core_from_env()
    if state.core is None:
        raise HTTPException(503, "Adding and reviewing need Atlas: set WDB_MONGODB_URI.")
    return state.core


def _caller(who: Annotated[Who, Depends(current_user)]) -> Caller:
    return Caller(who.id, admin=who.role == Role.CURATOR, name=who.name)


CoreDep = Annotated[Core, Depends(_core)]
By = Annotated[Caller, Depends(_caller)]
router = APIRouter()


def _item(item: Item) -> dict:
    return item.model_dump(mode="json", by_alias=False, exclude={"steps", "content_hash"})


def _thing(t: Thing) -> dict:
    # Never owners (who has private items about it) nor the embedding.
    return t.model_dump(mode="json", by_alias=False, include={"id", "category", "name", "aliases",
                                                              "codes", "description", "visibility"})


def _link(link: Link) -> dict:
    return link.model_dump(mode="json", by_alias=False, include={
        "id", "subject", "relation", "object", "quote", "basis", "model", "note", "author_name", "at"})


def _open(core: Core, by: Caller, item_id: str) -> Item:
    """The item if ``by`` may open it; 404 otherwise, so an id never says that a private item exists."""
    found = core.store.open_items(by.user, by.admin, _id=item_id)
    if not found:
        raise HTTPException(404, "No such item.")
    return found[0]


def _process(core: Core, item_id: str) -> None:
    process(core.store, core.files, item_id, core.describer, core.embedder, core.extractor,
            core.matcher)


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
def add(body: AddBody, core: CoreDep, by: By, tasks: BackgroundTasks) -> dict:
    """Add something. A file returns where the browser uploads it; a link, note or idea is
    processed at once. The same content the user can already see returns that item instead."""
    try:
        if body.kind == "file":
            if not (body.name and body.hash and body.size):
                raise ValueError("A file needs its name, hash and size.")
            parties = os.environ.get("CLERK_AUTHORIZED_PARTIES", "http://localhost:3000").split(",")
            if body.origin not in parties:
                raise ValueError("Unknown origin.")
            item, new = receive(core.store, by.user, name=body.name, file_hash=body.hash,
                                share=body.share, owner_name=by.name)
            upload = core.files.upload_url(item.id, body.name, content_type=body.content_type,
                                           size=body.size, origin=body.origin) if new else None
            return {"item": _item(item), "new": new, "upload_url": upload}
        if body.kind == "link":
            item, new = receive_link(core.store, core.files, by.user, body.url or "", share=body.share,
                                     owner_name=by.name)
        else:
            if not (body.text or "").strip():
                raise ValueError(f"Write the {body.kind} first.")
            item, new = receive(core.store, by.user, text=body.text.strip(), kind=body.kind,
                                share=body.share, owner_name=by.name)
    except (ValueError, Unreadable) as e:
        raise HTTPException(400, str(e)) from e
    if new:
        tasks.add_task(_process, core, item.id)
    return {"item": _item(item), "new": new, "upload_url": None}


@router.post("/items/{item_id}/uploaded")
def uploaded(item_id: str, core: CoreDep, by: By, tasks: BackgroundTasks) -> dict:
    """The browser finished uploading the original: process it."""
    item = _open(core, by, item_id)
    if item.owner != by.user or item.state is not State.PROCESSING or not item.file:
        raise HTTPException(409, "Nothing is waiting for an upload here.")
    tasks.add_task(_process, core, item.id)
    return {"item": _item(item)}


@router.get("/items")
def mine(core: CoreDep, by: By) -> list[dict]:
    """The caller's own items, newest first."""
    items = core.store.open_items(by.user, False, owner=by.user)
    return [_item(i) for i in sorted(items, key=lambda i: i.history[0].at, reverse=True)]


@router.get("/review")
def review(core: CoreDep, by: By) -> list[dict]:
    """The admin queue: items waiting to join the organisation, oldest first."""
    if not by.admin:
        raise HTTPException(403, "Only an admin reviews.")
    items = core.store.open_items(by.user, True, state=State.PENDING.value)
    return [_item(i) for i in sorted(items, key=lambda i: i.history[-1].at)]


@router.get("/items/{item_id}")
def page(item_id: str, core: CoreDep, by: By) -> dict:
    """An item's page: its description, the links found and the things they name, its merges."""
    item = _open(core, by, item_id)
    links = core.store.item_links(item.id)
    ends = list({e for l in links for e in (l.subject, l.object)} - {item.id})
    mine = by.admin or by.user == item.owner
    return {
        "item": _item(item),
        "links": [_link(l) for l in links],
        "things": {t.id: _thing(t) for t in core.store.things_by_ids(ends)},
        "merges": [m.model_dump(mode="json", by_alias=False, include={
            "id", "thing", "mention", "method", "model", "at", "applied"})
                   for m in core.store.merges(item.id)] if mine else [],
        # edit: the description and the curated links.
        "can": {"edit": gate.can_edit(item, by),
                "share": by.user == item.owner and item.state in (State.PRIVATE, State.RETURNED),
                "review": by.admin and item.state is State.PENDING},
    }


class EditBody(BaseModel):
    title: str | None = None
    summary: str | None = None
    kind: Literal["document", "dataset", "note", "idea"] | None = None
    grain: str | None = None  # a dataset's grain, written or confirmed as it stands


@router.patch("/items/{item_id}")
def edit(item_id: str, body: EditBody, core: CoreDep, by: By) -> dict:
    """The owner edits their item's description before it joins the organisation; an admin edits
    at review and after."""
    item = _open(core, by, item_id)
    if not gate.can_edit(item, by):
        raise HTTPException(403, "You cannot edit this item now.")
    fields = body.model_dump(exclude_none=True)
    if "grain" in fields:
        if item.table is None:
            raise HTTPException(400, "Only a dataset has a grain.")
        if why := format_blind(fields["grain"], relation=False):
            raise HTTPException(400, f"Say what one row records, not the table's shape: {why}.")
        fields |= {"grain": fields["grain"].strip() or None, "grain_by": by.name or by.user}
    if fields:
        core.store.update_item(item.id, fields)
    return {"item": _item(item.model_copy(update=fields))}


def _linkable(core: Core, item: Item) -> list[Thing]:
    """The things a curated link on ``item`` may join: those every reader of the item may read, so
    a link never shows one reader another's private thing, nor publishes a private one."""
    return core.store.things(item.owner, "org" if item.visibility == "org" else "both")


def _editable(core: Core, by: Caller, item_id: str) -> Item:
    item = _open(core, by, item_id)
    if not gate.can_edit(item, by):
        raise HTTPException(403, "You cannot change this item's links now.")
    return item


@router.get("/items/{item_id}/things")
def linkable(item_id: str, core: CoreDep, by: By, q: str = "") -> list[dict]:
    """Things a curated link on this item may join, whose name or other names hold ``q``; with no
    ``q``, the things the item already links."""
    item = _editable(core, by, item_id)
    things = _linkable(core, item)
    if q.strip():
        q = q.strip().casefold()
        # ponytail: a scan of the things in scope; a text index if there are tens of thousands.
        found = [t for t in things if any(q in n.casefold() for n in (t.name, *t.aliases))]
    else:
        ends = {e for lk in core.store.item_links(item.id) for e in (lk.subject, lk.object)}
        found = [t for t in things if t.id in ends]
    return [_thing(t) for t in sorted(found, key=lambda t: t.name.casefold())[:20]]


class CuratedBody(BaseModel):
    subject: str
    relation: str
    object: str
    note: str


def _curated(core: Core, by: Caller, item: Item, body: CuratedBody, **fields) -> Link:
    relation, note = body.relation.strip(), body.note.strip()
    if not (relation and note):
        raise HTTPException(400, "A connection needs a relation and a note saying why.")
    if body.subject == body.object:
        raise HTTPException(400, "A connection joins two different things.")
    if why := format_blind(relation, relation=True):
        raise HTTPException(400, f"Not a connection WDB keeps: {why}.")
    allowed = {t.id for t in _linkable(core, item)}
    if not {body.subject, body.object} <= allowed:
        raise HTTPException(400, "Pick things everyone who reads this item may read.")
    return Link(rule_version=core.store.rule_version(), subject=body.subject, relation=relation,
                object=body.object, note=note, basis="curated", model="", author=by.user,
                author_name=by.name, at=gate._now(), **fields)


@router.post("/items/{item_id}/links")
def add_link(item_id: str, body: CuratedBody, core: CoreDep, by: By) -> dict:
    """The owner or an admin adds a connection the item does not state in words (T24)."""
    item = _editable(core, by, item_id)
    link = _curated(core, by, item, body)
    core.store.put_curated_link(item.id, link)
    return {"link": _link(link)}


@router.patch("/items/{item_id}/links/{link_id}")
def edit_link(item_id: str, link_id: str, body: CuratedBody, core: CoreDep, by: By) -> dict:
    """Change a curated link; its author and date become the editor's."""
    item = _editable(core, by, item_id)
    if not any(lk.id == link_id and lk.basis == "curated" for lk in core.store.item_links(item.id)):
        raise HTTPException(404, "No such curated link on this item.")
    link = _curated(core, by, item, body, id=link_id)
    core.store.put_curated_link(item.id, link)
    return {"link": _link(link)}


class MoveBody(BaseModel):
    note: str | None = None


@router.post("/items/{item_id}/{action}")
def move(item_id: str, action: Literal["share", "approve", "return"], body: MoveBody,
         core: CoreDep, by: By) -> dict:
    """Share (owner), approve or return with a reason (admin): each is one gate move."""
    _open(core, by, item_id)
    try:
        moved = gate.apply(core.store, item_id, action, by=by, note=(body.note or "").strip() or None)
    except gate.GateError as e:
        raise HTTPException(403 if e.forbidden else 409, str(e)) from e
    return {"item": _item(moved)}


@router.delete("/items/{item_id}/links/{link_id}")
def remove_link(item_id: str, link_id: str, core: CoreDep, by: By) -> dict:
    """An admin removes a wrong link the system found; whoever may edit the item removes a curated one."""
    item = _open(core, by, item_id)
    link = next((lk for lk in core.store.item_links(item.id) if lk.id == link_id), None)
    if not (by.admin or (link and link.basis == "curated" and gate.can_edit(item, by))):
        raise HTTPException(403, "Only an admin removes links WDB found.")
    if not core.store.remove_link(item.id, link_id):
        raise HTTPException(404, "No such link on this item.")
    return {"removed": link_id}


@router.post("/merges/{merge_id}/undo")
def undo(merge_id: str, core: CoreDep, by: By) -> dict:
    """An admin undoes a wrong merge from the item's merge log."""
    if not by.admin:
        raise HTTPException(403, "Only an admin undoes merges.")
    try:
        thing = undo_merge(core.store, core.embedder, merge_id, by.user)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return {"thing": _thing(thing)}
