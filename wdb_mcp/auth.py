"""Who is calling the connector: a Clerk OAuth access token.

Claude signs the person in with their WDB (Clerk) account and sends the access token Clerk issued
for this server's URL. Its signature, issuer, audience and expiry are checked here; a token minted
for another resource, or a web-app session token, is refused. The web app's session tokens stay with
:mod:`wdb_api.auth`, which this does not touch.
"""

from __future__ import annotations

import anyio.to_thread
import jwt
from mcp.server.auth.provider import AccessToken


class ClerkVerifier:
    """The SDK's ``TokenVerifier``: ``issuer`` is Clerk's Frontend API, ``audience`` the connector URL."""

    def __init__(self, issuer: str, audience: str, jwks_url: str | None = None) -> None:
        self.issuer, self.audience = issuer, audience
        self._keys = jwt.PyJWKClient(jwks_url or f"{issuer}/.well-known/jwks.json")

    def claims(self, token: str) -> dict:
        """The token's claims; raises :class:`jwt.PyJWTError` unless Clerk issued it for this server."""
        # RFC 9068's type is what tells an OAuth access token from a session token signed by the same keys.
        if jwt.get_unverified_header(token).get("typ", "").lower() not in ("at+jwt", "application/at+jwt"):
            raise jwt.InvalidTokenError("not an OAuth access token")
        key = self._keys.get_signing_key_from_jwt(token).key
        # Clerk's SDKs allow 5 s of clock skew, as wdb_api.auth does; a token without aud is refused.
        return jwt.decode(token, key, algorithms=["RS256"], audience=self.audience, issuer=self.issuer,
                          leeway=5, options={"require": ["exp", "sub", "aud", "iss"]})

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            claims = await anyio.to_thread.run_sync(self.claims, token)  # fetching Clerk's keys is a network call
        except jwt.PyJWTError:
            return None
        # No scope is checked: what a reader may see comes from their Clerk id, never from the token's scopes.
        return AccessToken(token=token, client_id=claims.get("client_id") or claims.get("azp") or "",
                           scopes=[], expires_at=claims["exp"], subject=claims["sub"], claims=claims)
