"""The records of the new core (architecture §4.2): items, passages, things and links."""

from __future__ import annotations

from enum import Enum
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

Visibility = Literal["hidden", "private", "org"]
Scope = Literal["org", "mine", "both"]
Kind = Literal["document", "dataset", "note", "idea"]
# What an item is, as readers see it (T29): describe picks it, a person may change it.
ItemType = Literal["scientific paper", "report", "proposal", "presentation", "protocol or manual",
                   "dataset", "code repository", "application or website", "project", "note", "idea",
                   "other"]


def kind_of(item_type: str) -> Kind:
    """The kind processing and answering go by (a dataset feeds numbers, an idea is never
    evidence), from the type: dataset, note and idea are their own kind, a proposal is an idea (what
    it plans is not work done), anything else a document."""
    if item_type == "proposal":
        return "idea"
    return item_type if item_type in ("dataset", "note", "idea") else "document"


class State(str, Enum):
    PROCESSING = "processing"
    PRIVATE = "private"
    PENDING = "pending"
    RETURNED = "returned"
    ORG = "org"
    FAILED = "failed"
    RETIRED = "retired"
    DELETED = "deleted"


class _Record(BaseModel):
    # `_id` in Atlas, `id` in Python.
    model_config = ConfigDict(validate_by_name=True, validate_by_alias=True, serialize_by_alias=True)
    id: str = Field(default_factory=lambda: uuid4().hex, alias="_id")


class HistoryEntry(BaseModel):
    state: State
    at: str
    actor: str
    note: str | None = None
    name: str = ""  # the actor's name when it happened, for display; "" for the system


class Version(BaseModel):
    """An item's earlier content, kept when a new version replaced it; never read for answers."""
    file: str | None = None
    text: str | None = None
    content_hash: str
    source_date: str | None = None
    received: str
    replaced: str


class Item(_Record):
    owner: str
    owner_name: str = ""  # for display; ``owner`` (the Clerk user id) is what grants access
    state: State = State.PROCESSING
    visibility: Visibility = "hidden"
    share: bool = False  # the owner asked at upload to share with the organisation
    kind: Kind | None = None  # internal, written from ``type`` (``kind_of``)
    title: str = ""
    summary: str = ""
    authors: list[str] = []
    date: str | None = None
    language: str | None = None
    file: str | None = None
    text: str | None = None
    url: str | None = None
    content_hash: str = ""
    table: list[dict] | None = None
    # Datasets only: what one row records, as a domain subject ("one catch item of a trip", T25).
    grain: str | None = None
    grain_by: str = ""  # who confirmed or wrote it; "" while it is WDB's draft
    type: ItemType | None = None
    type_by: str = ""  # who chose it; "" while it is describe's
    supersedes: str | None = None
    # The content's own date as its source gives it (GitHub's last push, a page's Last-Modified),
    # when WDB received this version, and the page's ETag for asking it cheaply whether it changed.
    source_date: str | None = None
    received: str = ""
    etag: str = ""
    versions: list[Version] = []  # earlier content, oldest first (gate.apply's revise and refresh)
    refresh: dict = {}  # the last freshness check of a link: at, outcome (unchanged, changed, failed), note
    history: list[HistoryEntry] = []
    # How each processing step last ran: content hash, rule version, model, time (architecture §5).
    steps: dict[str, dict] = {}

    @property
    def as_of(self) -> str:
        """When the content is from: the source's own date if known (its last change, else the date
        it states), else when WDB read it. ``YYYY``, ``YYYY-MM`` or ``YYYY-MM-DD``."""
        read = self.received or (self.history[0].at if self.history else "")
        return (self.source_date or self.date or read)[:10]


class Passage(_Record):
    item: str = ""
    owner: str = ""
    visibility: Visibility = "hidden"
    kind: Kind | None = None  # its item's, so a search can keep ideas apart before it picks
    rule_version: int
    text: str
    location: dict = {}
    embedding: list[float] | None = None


class Thing(_Record):
    rule_version: int
    category: Literal["person", "organisation", "place", "project", "publication", "dataset",
                      "species", "topic"]
    name: str
    aliases: list[str] = []
    codes: list[str] = []  # "scheme:value", e.g. "iso3166:MZ"
    description: str = ""
    embedding: list[float] | None = None
    visibility: Literal["private", "org"] = "private"
    owners: list[str] = []  # whose items mention it: who sees it while it is private

    def readers(self) -> str | frozenset[str]:
        """Who may read it: the organisation, or the owners of a private thing. Two things merge
        only when these are the same (T51), so a merge never shows a reader a name they could not read."""
        return "org" if self.visibility == "org" else frozenset(self.owners)


class Link(_Record):
    item: str = ""
    owner: str = ""
    visibility: Visibility = "hidden"
    rule_version: int
    subject: str
    relation: str
    object: str
    quote: str = ""
    passage: str | None = None
    # extracted (stated in the item), inferred (concluded from it), curated (a person added it, T24).
    basis: Literal["extracted", "inferred", "curated"]
    model: str
    # A curated link's why, who added it and when; empty for a link processing found.
    note: str = ""
    author: str = ""
    author_name: str = ""
    at: str = ""


class Merge(_Record):
    """One mention matched to an existing thing on arrival, or an admin's merge of two things (T51):
    enough to undo it (architecture §5.6)."""
    item: str = ""  # "" for an admin's merge of two things
    thing: str
    mention: dict  # the thing as the item's extraction gave it; for an admin's merge, the thing merged away
    method: Literal["code", "name", "model", "admin"]
    model: str | None = None  # who decided, for a "model" match
    rule_version: int
    at: str
    # The names and codes the mention adds to the thing; None on a merge logged before T22 recorded
    # them, which therefore cannot be undone.
    aliases: list[str] | None = None
    codes: list[str] | None = None
    # False while they wait for the item's approval: the thing has readers the item does not.
    applied: bool = True
    undone: dict | None = None  # who undid it, and when
    # An admin's merge: who merged, and per "collection.field" the ids it pointed at the kept thing
    # ("owners": the readers it gave it), which an undo points back.
    by: str = ""
    moved: dict[str, list[str]] | None = None


class Feedback(BaseModel):
    """The owner's rating of one turn (T47): the one part of a conversation an admin may read."""
    rating: Literal["up", "down"]
    reason: str = ""
    at: str = ""
    scorecard: bool = False  # an admin's flag: add it to the scorecard (its questions stay in knowledge_base/)


class TurnCost(BaseModel):
    """Tracked LLM cost for one turn (None on replay or older turns)."""
    usd: float
    in_tok: int = 0
    out_tok: int = 0
    cache_write: int = 0
    cache_read: int = 0
    calls: int = 0


class Turn(BaseModel):
    """One turn of a consultation: the person's message and WDB's reply, both as the API sends them."""
    message: str
    asked: list[dict] = []  # each a serialized RouterAnswer: what WDB asked the knowledge base
    reply: dict = {}        # the serialized Reply; empty when the turn was a question answered as Ask answers it
    brought: str | None = None  # the name of the draft the person brought with this message
    at: str = ""
    feedback: Feedback | None = None
    cost: TurnCost | None = None


class Rated(BaseModel):
    """A rated turn as an admin reads it (T47): the turn alone, without its conversation, owner or draft."""
    conversation: str
    turn: int
    message: str
    asked: list[dict]
    reply: dict
    at: str
    feedback: Feedback


class Conversation(_Record):
    """A person's consultation (architecture §7.1). Read only by its owner: never by scope, by an
    admin or as evidence; an admin reads only a turn its owner rated (:class:`Rated`)."""
    owner: str
    title: str = ""
    document: str = ""        # the person's own text, if they brought one; stays here, never an item or a passage
    document_name: str = ""
    item: str | None = None   # the item consulted about, left out of its own evidence
    turns: list[Turn] = []
    created: str = ""
    pinned: bool = False
    rated: bool = False  # a turn has feedback: what the admin's read looks for
