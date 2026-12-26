"""The item states (architecture §6), moved only by :func:`apply`."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Literal

from .models import HistoryEntry, Item, Link, State, Version, Visibility

if TYPE_CHECKING:
    from .store import Store

S = State


class GateError(Exception):
    """A move the gate refuses. ``forbidden`` → 403 (wrong actor); else → 409 (wrong state)."""

    def __init__(self, message: str, *, forbidden: bool = False) -> None:
        super().__init__(message)
        self.forbidden = forbidden


@dataclass(frozen=True)
class Caller:
    user: str
    admin: bool = False
    name: str = ""  # for display in the history


@dataclass(frozen=True)
class Transition:
    action: str
    who: Literal["system", "owner", "admin", "owner or admin"]
    from_states: frozenset[State]
    to_state: State | None  # None: back to the state before the last move


READ = frozenset({S.PRIVATE, S.PENDING, S.RETURNED, S.ORG})  # an item read and still in use

TRANSITIONS = {t.action: t for t in (
    # "ready" goes to PENDING instead when the owner chose to share at upload, and a new version
    # back to the state the item was in (:func:`_before`).
    Transition("ready", "system", frozenset({S.PROCESSING}), S.PRIVATE),
    Transition("fail", "system", frozenset({S.PROCESSING}), S.FAILED),
    Transition("retry", "owner", frozenset({S.FAILED}), S.PROCESSING),
    Transition("share", "owner", frozenset({S.PRIVATE, S.RETURNED}), S.PENDING),
    # An admin may approve their own item during testing (roadmap §9.1); history records it.
    Transition("approve", "admin", frozenset({S.PENDING}), S.ORG),
    Transition("return", "admin", frozenset({S.PENDING}), S.RETURNED),
    Transition("retire", "admin", frozenset({S.ORG}), S.RETIRED),
    Transition("delete", "owner or admin", frozenset(S) - {S.DELETED}, S.DELETED),
    Transition("restore", "admin", frozenset({S.DELETED}), None),
    # A new version of the content, read again: uploaded by whoever may edit the item, or found by
    # the weekly check of its link (wdb_process.refresh).
    Transition("revise", "owner or admin", READ, S.PROCESSING),
    Transition("refresh", "system", READ, S.PROCESSING),
)}
NOTES = {"revise": "A new version was uploaded.", "refresh": "Its source changed: WDB reads the new version."}

# What each state lets readers see; copied onto the item's passages and links.
VISIBILITY: dict[State, Visibility] = {
    S.PROCESSING: "hidden", S.FAILED: "hidden", S.RETIRED: "hidden", S.DELETED: "hidden",
    S.PRIVATE: "private", S.PENDING: "private", S.RETURNED: "private",
    S.ORG: "org",
}


_REFUSED = {"system": "{action!r} is a system move; no caller may request it.",
            "owner": "Only the item's owner may {action!r}.", "admin": "Only an admin may {action!r}.",
            "owner or admin": "Only the item's owner or an admin may {action!r}."}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def receive(owner: str, *, share: bool = False, owner_name: str = "", **fields) -> Item:
    """A new item, in PROCESSING, with its first history entry."""
    now = _now()
    return Item(owner=owner, owner_name=owner_name, share=share, received=now, **fields,
                history=[HistoryEntry(state=S.PROCESSING, at=now, actor=owner, name=owner_name)])


def apply(store: Store, item_id: str, action: str, *, by: Caller | None,
          note: str | None = None, content: dict | None = None) -> Item:
    """**The only** way an item changes state: check the actor and state, move, record, cascade.

    ``by`` is None for a system move (processing) and the caller otherwise. The store saves the
    item and copies its visibility onto its passages and links in one transaction. ``content`` is a
    new version's (revise, refresh): it becomes current and the one it replaces joins ``versions``.
    """
    t = TRANSITIONS.get(action)
    if t is None:
        raise GateError(f"Unknown action: {action!r}", forbidden=True)
    item = store.get_item(item_id)
    if item is None:
        raise LookupError(f"No item {item_id!r}")

    if not _actor(t, item, by):
        raise GateError(_REFUSED[t.who].format(action=action), forbidden=True)
    if item.state not in t.from_states:
        raise GateError(f"Cannot {action!r} from {item.state.value} (needs one of "
                        f"{sorted(s.value for s in t.from_states)}).")
    if action == "return" and not note:
        raise GateError("Returning an item needs a reason.")
    if action == "revise" and not revisable(item, by):
        raise GateError("Only whoever may edit an uploaded file uploads a new version of it.", forbidden=True)
    if (action in NOTES) != (content is not None):
        raise GateError(f"{action!r} takes a new version's content." if action in NOTES
                        else f"{action!r} does not change the content.")

    now = _now()
    to = ((_before(item) or (S.PENDING if item.share else S.PRIVATE)) if action == "ready"
          else item.history[-2].state if t.to_state is None else t.to_state)
    if content is not None:
        old = Version(file=item.file, text=item.text, content_hash=item.content_hash,
                      source_date=item.source_date, received=item.received or item.history[0].at, replaced=now)
        # A table's profile belongs to the version it was read from; the read step makes the new one's.
        content = {"table": None, **content, "received": now, "versions": [*item.versions, old]}
        note = note or NOTES[action]
    moved = item.model_copy(update={
        **(content or {}),
        "state": to,
        "visibility": VISIBILITY[to],
        "history": [*item.history,
                    HistoryEntry(state=to, at=now, actor=by.user if by else "system", note=note,
                                 name=by.name if by else "")],
    })
    # ponytail: last write wins if two moves of one item race; compare-and-set on state if that bites.
    store.save_move(moved)
    return moved


# Who may edit an item's description (title, summary, type), and when. Not a move: the state stays.
EDITABLE = {"owner": frozenset({S.PRIVATE, S.PENDING, S.RETURNED}), "admin": frozenset({S.PENDING, S.ORG})}


def can_edit(item: Item, by: Caller) -> bool:
    return ((by.user == item.owner and item.state in EDITABLE["owner"])
            or (by.admin and item.state in EDITABLE["admin"]))


def revisable(item: Item, by: Caller | None) -> bool:
    """A new version is uploaded for a file someone uploaded (a link's is fetched by the weekly
    check), by whoever may edit the item now or by its owner once it is the organisation's: they
    keep their dataset current without a new review, as the weekly check does a link's. Review's
    admin tools list each upload."""
    return (by is not None and bool(item.file) and not item.url
            and (can_edit(item, by) or (by.user == item.owner and item.state in READ)))


def _before(item: Item) -> State | None:
    """The state the item was in before it was last read: where a new version goes back once read.
    None for an item read for the first time."""
    return next((h.state for h in reversed(item.history) if h.state not in (S.PROCESSING, S.FAILED, S.DELETED)), None)


def _actor(t: Transition, item: Item, by: Caller | None) -> bool:
    if t.who == "system":
        return by is None
    if by is None:
        return False
    return {"owner": by.user == item.owner, "admin": by.admin,
            "owner or admin": by.user == item.owner or by.admin}[t.who]


@dataclass(frozen=True)
class Allowed:
    """What a reader may do with an item now, as the item page shows it."""
    edit: bool     # the description and the curated links
    share: bool
    review: bool   # approve or return
    retry: bool    # read a failed item again
    revise: bool   # upload a new version of its file
    consult: bool  # bring it to a conversation: an idea WDB has read, that the reader may open as themselves
    delete: bool
    restore: bool  # undo a deletion
    erase: bool    # remove a deleted item for good
    download: bool  # its original: the stored file, or a link's source
    merges: bool    # see its merge log: an admin, as only an admin undoes a merge (wdb_api.items.undo)
    upload: bool    # say its file is uploaded: its owner, while it waits to be read


def allowed(item: Item, by: Caller) -> Allowed:
    def may(action: str) -> bool:
        t = TRANSITIONS[action]
        return _actor(t, item, by) and item.state in t.from_states

    seen = VISIBILITY[item.state]
    return Allowed(edit=can_edit(item, by), share=may("share"), review=may("approve"), retry=may("retry"),
                   revise=may("revise") and revisable(item, by),
                   consult=item.kind == "idea" and (seen == "org" or (seen == "private" and by.user == item.owner)),
                   delete=may("delete"), restore=may("restore"), erase=by.admin and item.state is S.DELETED,
                   download=bool(item.file or item.url) and (by.user == item.owner or offered(item)),
                   merges=by.admin,
                   upload=by.user == item.owner and item.state is S.PROCESSING and bool(item.file))


def offered(item: Item) -> bool:
    """Its owner once offered it to the organisation. Only then may anyone but its owner (an admin
    opening it, at review or once deleted) download its original: one never shared stays the owner's."""
    return any(h.state is S.PENDING for h in item.history)


def can_remove_link(item: Item, link: Link, by: Caller) -> bool:
    """An admin removes a wrong link WDB found, whatever the item's state; whoever may edit the item
    removes a curated one."""
    return by.admin or (link.basis == "curated" and can_edit(item, by))
