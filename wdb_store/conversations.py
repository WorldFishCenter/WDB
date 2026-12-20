"""Owner-only conversation and rated-turn persistence (architecture §7.1, T47).

Conversations obey none of the knowledge-graph invariants (no scope filter, no ``rule_version``,
no ``store_version`` bump, no memoization), so they write and read through unversioned raw
collection operations rather than the scoped knowledge-graph store path.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Protocol

from .models import Conversation, Feedback, Rated, Turn, _Record


def _doc(record: _Record) -> dict:
    return record.model_dump(mode="json")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class RawCollectionBackend(Protocol):
    def _raw_insert(self, coll: str, docs: list[dict]) -> None: ...
    def _raw_find(self, coll: str, query: dict, *, skip: tuple[str, ...] = ()) -> list[dict]: ...
    def _raw_update(self, coll: str, query: dict, update: dict) -> None: ...
    def _raw_delete(self, coll: str, query: dict) -> None: ...


class Conversations:
    """Private per-owner conversation storage plus admin-visible rated turns."""

    COLL = "conversations"

    def __init__(self, backend: RawCollectionBackend) -> None:
        self._b = backend

    def add(self, c: Conversation) -> None:
        now = _now()
        turns = [t.model_copy(update={"at": t.at or now}) for t in c.turns]
        self._b._raw_insert(self.COLL, [_doc(c.model_copy(update={"created": c.created or now, "turns": turns}))])

    def get(self, owner: str, conversation_id: str) -> Conversation | None:
        docs = self._b._raw_find(self.COLL, {"_id": conversation_id, "owner": owner})
        return Conversation.model_validate(docs[0]) if docs else None

    def list(self, owner: str) -> list[Conversation]:
        """The owner's conversations, newest first, without draft text or turn payloads."""
        docs = self._b._raw_find(self.COLL, {"owner": owner}, skip=("document", "turns.asked", "turns.reply"))
        return sorted((Conversation.model_validate(d) for d in docs), key=lambda c: c.created, reverse=True)

    def add_turn(self, owner: str, conversation_id: str, turn: Turn, **fields: Any) -> None:
        c = self.get(owner, conversation_id)
        if c is None:
            raise LookupError(f"No conversation {conversation_id!r}")
        turns = [t.model_dump(mode="json") for t in c.turns] + [turn.model_copy(
            update={"at": turn.at or _now()}).model_dump(mode="json")]
        self._b._raw_update(self.COLL, {"_id": conversation_id, "owner": owner}, {"$set": {"turns": turns, **fields}})

    def delete(self, owner: str, conversation_id: str) -> None:
        self._b._raw_delete(self.COLL, {"_id": conversation_id, "owner": owner})

    def edit(self, owner: str, conversation_id: str, fields: dict) -> None:
        if fields.keys() - {"title", "pinned"}:
            raise ValueError("Only a conversation's title and pin are edited.")
        self._b._raw_update(self.COLL, {"_id": conversation_id, "owner": owner}, {"$set": fields})

    def rate(self, owner: str, conversation_id: str, turn: int, feedback: Feedback | None) -> None:
        c = self.get(owner, conversation_id)
        if c is None or not 0 <= turn < len(c.turns):
            raise LookupError(f"No turn {turn} in {conversation_id!r}")
        c.turns[turn].feedback = feedback and feedback.model_copy(update={"at": _now(), "scorecard": False})
        self._b._raw_update(self.COLL, {"_id": conversation_id, "owner": owner},
                            {"$set": {"turns": [t.model_dump(mode="json") for t in c.turns],
                                      "rated": any(t.feedback for t in c.turns)}})

    def rated(self) -> list[Rated]:
        """Every rated turn, newest rating first, without its conversation, owner, title, or draft."""
        out = [Rated(conversation=d["_id"], turn=i, message=t["message"], asked=t.get("asked", []),
                     reply=t.get("reply", {}), at=t.get("at", ""), feedback=t["feedback"])
               for d in self._b._raw_find(self.COLL, {"rated": True},
                                          skip=("owner", "title", "document", "document_name", "item"))
               for i, t in enumerate(d["turns"]) if t.get("feedback")]
        return sorted(out, key=lambda r: r.feedback.at, reverse=True)

    def flag(self, conversation_id: str, turn: int, scorecard: bool) -> None:
        docs = self._b._raw_find(self.COLL, {"_id": conversation_id, "rated": True}, skip=("document",))
        turns = docs[0]["turns"] if docs else []
        if not (0 <= turn < len(turns) and turns[turn].get("feedback")):
            raise LookupError(f"No rated turn {turn} in {conversation_id!r}")
        turns[turn]["feedback"]["scorecard"] = scorecard
        self._b._raw_update(self.COLL, {"_id": conversation_id}, {"$set": {"turns": turns}})
