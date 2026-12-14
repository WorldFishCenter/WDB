"""Root conftest — ensures the repo root is on sys.path before any suite runs.

Required for --import-mode=importlib (set in pyproject.toml so duplicate test
filenames across suites don't collide). With importlib mode, pytest does not
prepend directories to sys.path automatically, so the editable-install finder
(``__editable___wdb_0_1_0_finder``) is the only path into the packages. That
finder handles top-level packages fine, but when wdb_api.app imports wdb_router
at module level and the editable finder hasn't been triggered for that package
yet in the importlib context, the import fails. Adding the repo root here (which
runs before any conftest.py lower in the tree) ensures all packages are findable
via the plain path in every import context.
"""
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


# ── Clerk session tokens, signed offline ──────────────────────────────────── #
# A local key pair stands in for Clerk: its public half is served as a JWKS on loopback (PyJWT
# refuses file:// URLs), so wdb_ingest.auth runs its real verification path with no network.
import json  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from functools import partial  # noqa: E402
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402

import jwt  # noqa: E402
import pytest  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402

from wdb_ingest.auth import _jwks  # noqa: E402

TEST_ORIGIN = "http://localhost:3000"


@pytest.fixture(scope="session")
def clerk_key(tmp_path_factory):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True) | {"kid": "test", "alg": "RS256", "use": "sig"}
    folder = tmp_path_factory.mktemp("clerk")
    (folder / "jwks.json").write_text(json.dumps({"keys": [jwk]}))
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with pytest.MonkeyPatch.context() as env:
        env.setenv("CLERK_JWKS_URL", f"http://127.0.0.1:{server.server_port}/jwks.json")
        env.setenv("CLERK_AUTHORIZED_PARTIES", TEST_ORIGIN)
        _jwks.cache_clear()
        yield key
    _jwks.cache_clear()
    server.shutdown()


@pytest.fixture
def auth(clerk_key):
    """``auth(role, user, **claims)`` → an ``Authorization`` header carrying a signed session token."""

    def _headers(role: str | None = "member", user: str = "user_ana", *, key=clerk_key, **claims) -> dict:
        now = int(time.time())
        payload = {"sub": user, "iat": now, "nbf": now, "exp": now + 60, "azp": TEST_ORIGIN,
                   "metadata": {"role": role} if role else {}} | claims
        return {"Authorization": "Bearer " + jwt.encode(payload, key, algorithm="RS256", headers={"kid": "test"})}

    return _headers
