"""The one scope filter: every read of items, passages, things and links goes through it."""

from __future__ import annotations

from .models import Scope


def scope_filter(user: str, scope: Scope, *, owner_field: str = "owner") -> dict:
    """The Mongo query for what ``user`` may read in ``scope``.

    *org* is approved material; *mine* is the user's own private and approved material; *both* is
    either. ``hidden`` (processing, failed, retired, deleted) matches no scope. Things name their readers in
    ``owners``, hence ``owner_field``.
    """
    org = {"visibility": "org"}
    mine = {owner_field: user, "visibility": {"$in": ["private", "org"]}}
    match scope:
        case "org":
            return org
        case "mine":
            return mine
        case "both":
            return {"$or": [org, mine]}
    raise ValueError(f"Unknown scope: {scope!r}")


def item_access(user: str, admin: bool) -> dict:
    """The Mongo query for the items ``user`` may open (item pages and lists; architecture §6):
    organisation items, and their own in any state but retired or deleted. An admin opens any item."""
    if admin:
        return {}
    own = {"$and": [{"owner": user}, {"state": {"$in": ["processing", "private", "pending",
                                                        "returned", "org", "failed"]}}]}
    return {"$or": [{"visibility": "org"}, own]}
