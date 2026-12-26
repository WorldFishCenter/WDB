"""The connector over HTTP, as Claude reaches it: Clerk access tokens checked offline against the
root conftest's key pair, and what a request without a good one gets back."""

import io
import json
import os
import time
import zipfile

import anyio
import httpx2
import jwt
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.extensions.skills.client import SkillsClientExtension
from starlette.testclient import TestClient

from wdb_answer.fixtures import BOBS, DOC, memory_backends, memory_kb
from wdb_mcp.server import SCOPES, SKILLS, http_app

ISSUER = "https://clerk.example.test"
URL = "http://testserver/mcp"
METADATA = "/.well-known/oauth-protected-resource/mcp"


@pytest.fixture
def client(clerk_key):
    app = http_app(memory_backends(memory_kb()), URL, ISSUER, jwks_url=os.environ["CLERK_JWKS_URL"])
    with TestClient(app) as c:
        yield c


@pytest.fixture
def token(clerk_key):
    """``token(**changes)`` → a Clerk OAuth access token for Ana, issued for this server."""

    def _token(typ="at+jwt", key=clerk_key, **changes) -> str:
        now = int(time.time())
        claims = {"sub": "ana", "iss": ISSUER, "aud": URL, "client_id": "claude", "iat": now, "exp": now + 60}
        claims = {k: v for k, v in (claims | changes).items() if v is not None}
        return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test", "typ": typ})

    return _token


def call(client, method, params=None, token=None, host=None):
    headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-11-25"}
    headers |= {"Authorization": f"Bearer {token}"} if token else {}
    headers |= {"Host": host} if host else {}
    return client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method,
                                                      "params": params or {}})


def test_without_a_token_the_reply_says_where_to_sign_in(client):
    r = call(client, "tools/list")
    assert r.status_code == 401
    assert f'resource_metadata="http://testserver{METADATA}"' in r.headers["www-authenticate"]


def test_the_metadata_names_this_url_and_clerk(client):
    meta = client.get(METADATA).json()
    assert meta["resource"] == URL
    assert meta["authorization_servers"] == [ISSUER]
    assert meta["scopes_supported"] == SCOPES
    assert client.get("/.well-known/oauth-protected-resource").json() == meta   # and at the root, for older clients


@pytest.mark.parametrize("bad", [
    {"aud": "https://other.example/mcp"},   # issued for another resource
    {"aud": None},                          # no audience at all
    {"iss": "https://clerk.other.test"},    # another Clerk instance
    {"exp": int(time.time()) - 60},         # expired
    {"typ": "JWT"},                         # a session token, not an access token
])
def test_a_token_not_issued_for_this_server_is_refused(client, token, bad):
    assert call(client, "tools/list", token=token(**bad)).status_code == 401


def test_a_token_signed_by_another_key_is_refused(client, token):
    from cryptography.hazmat.primitives.asymmetric import rsa

    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert call(client, "tools/list", token=token(key=other)).status_code == 401


def test_another_host_is_refused(client, token):
    assert call(client, "tools/list", token=token(), host="evil.example").status_code == 421


def test_a_tool_reads_as_the_tokens_user(client, token):
    tools = call(client, "tools/list", token=token()).json()["result"]["tools"]
    assert {t["name"] for t in tools} >= {"wdb_resolve_entities", "wdb_query_connections", "wdb_search_passages",
                                          "wdb_list_datasets", "wdb_query_dataset", "wdb_get_item"}
    assert all(t["annotations"]["readOnlyHint"] for t in tools)

    def opens(user, item):
        r = call(client, "tools/call", {"name": "wdb_get_item", "arguments": {"item_id": item}},
                 token=token(sub=user)).json()["result"]
        return not r["isError"]

    assert opens("bob", BOBS) and not opens("ana", BOBS)
    assert opens("ana", DOC)


def test_claude_gets_the_skills_from_the_connector(clerk_key, token):
    """As Claude finds it: over HTTP, signed in, at the protocol version that carries skills."""
    app = http_app(memory_backends(memory_kb()), URL, ISSUER, jwks_url=os.environ["CLERK_JWKS_URL"])

    async def served():
        async with (app.router.lifespan_context(app),
                    httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),
                                       headers={"Authorization": f"Bearer {token()}"}) as http,
                    Client(streamable_http_client(URL, http_client=http),
                           extensions=[SkillsClientExtension()]) as c):
            skills = c.extension(SkillsClientExtension)
            return {s.uri: (await skills.read_file(s)).content for s in (await skills.list_skills()).skills}

    assert anyio.run(served) == {f"skill://{name}/SKILL.md": (folder / "SKILL.md").read_bytes()
                                 for name, folder in SKILLS.items()}


@pytest.mark.parametrize("name", SKILLS)
def test_each_skill_downloads_as_claude_uploads_it_without_signing_in(client, name):
    r = client.get(f"/{name}.zip")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert r.status_code == 200 and z.namelist() == [f"{name}/SKILL.md"]
    assert z.read(f"{name}/SKILL.md") == (SKILLS[name] / "SKILL.md").read_bytes()


def test_both_skills_download_as_one_plugin_for_a_single_upload(client):
    r = client.get("/wdb.zip")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert r.status_code == 200
    assert z.namelist() == ["wdb/.claude-plugin/plugin.json", *(f"wdb/skills/{name}/SKILL.md" for name in SKILLS)]
    assert json.loads(z.read("wdb/.claude-plugin/plugin.json"))["name"] == "wdb"
    for name, folder in SKILLS.items():
        assert z.read(f"wdb/skills/{name}/SKILL.md") == (folder / "SKILL.md").read_bytes()


def test_only_the_skills_download(client):
    assert client.get("/server.zip").status_code == 404
