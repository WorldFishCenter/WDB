"""A person's own Claude API key (roadmap T58): WDB asks Claude with the key of whoever asks, and
reads an item with its owner's, so no key of WDB's pays for anyone.

As Anthropic advises for web apps, the key stays on the back end: sealed with AES-GCM under
``WDB_KEY_SECRET`` (Secret Manager) and bound to its owner before it reaches Atlas, and never sent
back to the browser, which sees only its last four characters.
"""

from __future__ import annotations

import base64
import logging
import os
from dataclasses import replace

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from wdb_answer import Backends

from .auth import Caller, current_user
from .wiring import StoreDep, not_set_up

NO_KEY = ("WDB asks Claude with your own Claude API key, and you have not added one yet: open your "
          "account menu (top right), then Claude API key.")
NONCE = 12  # bytes: AES-GCM's standard nonce, drawn afresh for each key sealed

router = APIRouter()


def _aead() -> AESGCM:
    # ponytail: one secret, never rotated; to rotate it, unseal and seal every key again (or move to Cloud KMS).
    return AESGCM(base64.b64decode(os.environ["WDB_KEY_SECRET"]))


def seal(user: str, key: str) -> str:
    """``key`` encrypted for ``user``: unsealed for anyone else, it fails."""
    nonce = os.urandom(NONCE)
    return base64.b64encode(nonce + _aead().encrypt(nonce, key.encode(), user.encode())).decode()


def unseal(user: str, sealed: str) -> str:
    raw = base64.b64decode(sealed)
    return _aead().decrypt(raw[:NONCE], raw[NONCE:], user.encode()).decode()


def check(key: str) -> None:
    """Raise unless Anthropic accepts ``key``: listing one model costs nothing."""
    import anthropic

    with anthropic.Anthropic(api_key=key, timeout=20.0) as client:
        client.models.list(limit=1)


def own_claude(b: Backends, user: str) -> Backends | None:
    """``b`` with Claude on ``user``'s own key, or None when they have none. Replay backends (tests,
    a laptop without the models) need no key and come back as they are."""
    if b.claude_for is None:
        return b
    doc = b.store.claude_key(user)
    if doc is None:
        return None
    try:
        key = unseal(user, doc["sealed"])
    except InvalidTag:  # sealed under another WDB_KEY_SECRET: they add it again
        logging.getLogger(__name__).warning("A Claude API key could not be unsealed.")
        return None
    return replace(b, claude=b.claude_for(key))


def with_own_key(b: Backends, user: str) -> Backends:
    """:func:`own_claude` for a person's request: 409, saying where to add a key, when they have none."""
    if (own := own_claude(b, user)) is None:
        raise HTTPException(409, NO_KEY)
    return own


class KeyBody(BaseModel):
    key: str = Field(min_length=1, max_length=500)


def _shown(doc: dict | None) -> dict:
    return {"hint": doc["hint"], "added": doc["added"]} if doc else {"hint": None, "added": None}


@router.get("/claude-key")
def shown(store: StoreDep, who: Caller = Depends(current_user)) -> dict:
    """Whether the caller has a key: its last four characters and when they added it, never the key."""
    return _shown(store.claude_key(who.id))


@router.post("/claude-key")
def add(body: KeyBody, store: StoreDep, who: Caller = Depends(current_user)) -> dict:
    """Keep the caller's key once Anthropic accepts it, in place of the one before."""
    import anthropic

    if not os.environ.get("WDB_KEY_SECRET"):
        raise not_set_up("WDB_KEY_SECRET")
    key = "".join(body.key.split())  # a key holds no spaces; a pasted one may carry a line break
    if not key:
        raise HTTPException(422, "Paste your key first.")
    try:
        check(key)
    except anthropic.APIStatusError:
        raise HTTPException(422, "Claude did not accept this key. Copy it again from the Claude Console: "
                                 "a key for one workspace.") from None
    except anthropic.APIConnectionError:
        raise HTTPException(502, "WDB could not reach Claude to check the key. Try again.") from None
    store.set_claude_key(who.id, seal(who.id, key), f"…{key[-4:]}")
    return _shown(store.claude_key(who.id))


@router.delete("/claude-key", status_code=204)
def remove(store: StoreDep, who: Caller = Depends(current_user)) -> None:
    """Forget the caller's key: WDB no longer asks Claude for them until they add one."""
    store.delete_claude_key(who.id)
