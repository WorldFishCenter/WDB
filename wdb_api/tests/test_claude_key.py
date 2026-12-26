"""Each person's own Claude API key (T58): kept sealed for its owner, never sent back, and the key
that pays for what they ask and for reading what they add. Offline: Replay underneath, and
Anthropic's check of a new key is replaced."""

import base64
import os
from dataclasses import replace

import anthropic
import httpx
import pytest
from cryptography.exceptions import InvalidTag

from wdb_api import claude_key
from wdb_api.items import _process
from wdb_answer.fixtures import memory_backends, memory_kb
from wdb_process.receive import content_hash, receive
from wdb_store.files import MemoryFiles
from wdb_store.models import State
from wdb_store.store import MemoryStore

KEY = "sk-ant-api03-" + "x" * 80 + "AbCd"
OTHER = "sk-ant-api03-" + "y" * 80 + "WxYz"
ASK = "Anything on Peskas?"
NOTE = "Peskas monitors small-scale fisheries in Mozambique."


def _secret() -> str:
    return base64.b64encode(os.urandom(32)).decode()


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("WDB_KEY_SECRET", _secret())
    monkeypatch.setattr(claude_key, "check", lambda key: None)  # Anthropic accepts any key here


def _live(b, used: list):
    """``b`` as deployed: no shared Claude, one per person's key; ``used`` lists the keys asked for."""
    replay = b.claude

    def claude_for(key):
        used.append(key)
        return replay
    return replace(b, claude=None, claude_for=claude_for)


def _status(cls, code, message):
    response = httpx.Response(code, request=httpx.Request("POST", "https://api.anthropic.com"))
    return cls(message, response=response, body=None)


def test_a_key_is_kept_sealed_for_its_owner_and_never_sent_back(make_client, auth):
    b = _live(memory_backends(memory_kb()), [])
    c = make_client(b)
    assert c.get("/claude-key").json() == {"hint": None, "added": None}
    assert c.post("/claude-key", json={"key": " \n "}).status_code == 422
    shown = c.post("/claude-key", json={"key": f"  {KEY[:40]}\n{KEY[40:]} "}).json()  # pasted wrapped
    assert shown["hint"] == "…AbCd" and shown["added"] and c.get("/claude-key").json() == shown
    doc = b.store.claude_key("user_ana")
    assert KEY not in str(doc) and claude_key.unseal("user_ana", doc["sealed"]) == KEY
    with pytest.raises(InvalidTag):  # bound to its owner: another's record cannot be swapped in
        claude_key.unseal("user_bea", doc["sealed"])
    assert c.get("/claude-key", headers=auth("member", "user_bea")).json()["hint"] is None
    assert c.delete("/claude-key").status_code == 204
    assert c.get("/claude-key").json()["hint"] is None


def test_a_key_anthropic_refuses_is_not_kept(make_client, monkeypatch):
    def refuse(key):
        raise _status(anthropic.AuthenticationError, 401, "invalid x-api-key")
    monkeypatch.setattr(claude_key, "check", refuse)
    c = make_client(_live(memory_backends(memory_kb()), []))
    r = c.post("/claude-key", json={"key": KEY})
    assert r.status_code == 422 and KEY not in r.text
    assert c.get("/claude-key").json()["hint"] is None


def test_asking_uses_the_askers_own_key_and_without_one_says_where_to_add_it(make_client, auth):
    used = []
    c = make_client(_live(memory_backends(memory_kb()), used))
    bea = auth("member", "user_bea")
    r = c.post("/conversations", json={"message": ASK})
    assert r.status_code == 409 and "Claude API key" in r.json()["detail"] and used == []
    c.post("/claude-key", json={"key": KEY})
    c.post("/claude-key", json={"key": OTHER}, headers=bea)
    assert c.post("/conversations", json={"message": ASK}).status_code == 200
    assert set(used) == {KEY}
    assert c.post("/conversations", json={"message": ASK}, headers=bea).status_code == 200
    assert used[-1] == OTHER


def test_a_key_sealed_under_another_secret_counts_as_none(make_client, monkeypatch):
    c = make_client(_live(memory_backends(memory_kb()), []))
    c.post("/claude-key", json={"key": KEY})
    monkeypatch.setenv("WDB_KEY_SECRET", _secret())
    assert c.post("/conversations", json={"message": ASK}).status_code == 409


def test_a_key_claude_refuses_while_answering_says_so(make_client):
    class Refusing:
        def json(self, *args, **kwargs):
            raise _status(anthropic.AuthenticationError, 401, "invalid x-api-key")
        cited = json

    b = replace(memory_backends(memory_kb()), claude=None, claude_for=lambda key: Refusing())
    c = make_client(b)
    c.post("/claude-key", json={"key": KEY})
    r = c.post("/conversations", json={"message": ASK})
    assert r.status_code == 400 and "refused your API key" in r.json()["error"]


def test_adding_needs_a_key_of_ones_own(make_client):
    b = _live(memory_backends((MemoryStore(), MemoryFiles())), [])
    c = make_client(b)
    r = c.post("/items", json={"kind": "note", "text": NOTE})
    assert r.status_code == 409 and "Claude API key" in r.json()["detail"]
    assert b.store.open_items("user_ana", True, brief=True) == []


def test_an_item_is_read_with_its_owners_key_and_fails_saying_so_without_one():
    h = content_hash(NOTE.encode())
    described = {h: {"type": "note", "title": "t", "summary": "s", "authors": [], "date": "",
                     "language": "en", "columns": []}}
    used = []
    b = _live(memory_backends((MemoryStore(), MemoryFiles()), described=described,
                              extracted={h: {"things": [], "relations": []}}, matched={h: {"decisions": []}}), used)
    ana, _ = receive(b.store, "ana", text=NOTE, kind="note", share=False, owner_name="Ana")
    bea, _ = receive(b.store, "bea", text="Count fishers too.", kind="idea", share=False, owner_name="Bea")
    b.store.set_claude_key("ana", claude_key.seal("ana", KEY), "…AbCd")
    b.store.set_claude_key("root", claude_key.seal("root", OTHER), "…WxYz")  # an admin's: never ana's bill
    assert _process(b, ana.id).state is State.PRIVATE and used == [KEY]
    failed = _process(b, bea.id)
    assert failed.state is State.FAILED and "Claude API key" in failed.history[-1].note and used == [KEY]
