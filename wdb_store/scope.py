"""The one scope filter: every read of items, passages, things and links goes through it."""

from __future__ import annotations

from .models import Scope


def scope_filter(user: str, scope: Scope, *, owner_field: str = "owner") -> dict:
    """The Mongo query for what ``user`` may read in ``scope``.

    *org* is approved material; *mine* is the user's own private and approved material; *both* is
    either. ``hidden`` (processing, failed, retired) matches no scope. Things name their readers in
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
