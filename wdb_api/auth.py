"""Who is calling: the one place WDB's services check a Clerk session token (roadmap D3).

The read UI forwards the signed-in user's Clerk session token as ``Authorization: Bearer``.
It is checked against Clerk's public keys (``CLERK_JWKS_URL``); the role comes from the
``metadata`` session claim (the user's public metadata), the display name from the ``name``
claim. Swap the provider here and nowhere else. The processing queue calls with a Google identity
token instead (:func:`from_queue`).
"""

from __future__ import annotations

import os
from enum import Enum
from functools import cache
from typing import Annotated, NamedTuple

import jwt
from fastapi import Header, HTTPException



class Role(str, Enum):
    CONTRIBUTOR = "contributor"
    CURATOR = "curator"


class Caller(NamedTuple):
    id: str  # Clerk user id: stable, owns their items
    role: Role
    name: str  # shown in the UI and in an item's history


@cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(os.environ["CLERK_JWKS_URL"])


def authorized_origins() -> list[str]:
    """Allowed web-app origins for Clerk session tokens and browser upload sessions."""
    return os.environ.get("CLERK_AUTHORIZED_PARTIES", "http://localhost:3000").split(",")


def current_user(authorization: Annotated[str | None, Header()] = None) -> Caller:
    """Return the caller's Clerk user id, gate role and name; 401 when the token is missing or invalid."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Sign in first.")
    try:
        key = _jwks().get_signing_key_from_jwt(token).key
        # Clerk's SDKs allow 5 s of clock skew; so do we.
        claims = jwt.decode(token, key, algorithms=["RS256"], leeway=5, options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as exc:
        raise HTTPException(401, f"Invalid session token: {exc}") from exc

    # Clerk sets azp to the origin the token was minted for; reject other origins.
    if "azp" in claims and claims["azp"] not in authorized_origins():
        raise HTTPException(401, "Session token was issued for another site.")

    # Only "admin" may curate; "member" or a missing role contributes.
    role = Role.CURATOR if (claims.get("metadata") or {}).get("role") == "admin" else Role.CONTRIBUTOR
    return Caller(claims["sub"], role, claims.get("name") or claims["sub"])


def from_queue(authorization: Annotated[str | None, Header()] = None) -> None:
    """Let through only Cloud Tasks: a Google identity token minted for this service
    (``WDB_TASKS_URL``) as its service account (``WDB_TASKS_SA``); 401 otherwise."""
    from google.auth.transport.requests import Request
    from google.oauth2 import id_token

    url, account = os.environ.get("WDB_TASKS_URL"), os.environ.get("WDB_TASKS_SA")
    scheme, _, token = (authorization or "").partition(" ")
    if not (url and account) or scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Only the processing queue may call this.")
    try:
        claims = id_token.verify_oauth2_token(token, Request(), audience=url)
    except ValueError as exc:
        raise HTTPException(401, f"Invalid queue token: {exc}") from exc
    if claims.get("email") != account or not claims.get("email_verified"):
        raise HTTPException(401, "Only the processing queue may call this.")
