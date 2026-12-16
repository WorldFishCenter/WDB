"""Health endpoint + request validation — the small surface around answering."""

from fastapi.testclient import TestClient

from wdb_api.app import create_app
from wdb_answer.fixtures import memory_backends, memory_kb


def replay_backends():
    return memory_backends(memory_kb())


def test_backends_build_once_on_startup_not_per_request(auth):
    # the persistent-service contract: the heavy backends (Mode B's models, under Live) build
    # ONCE in the lifespan, never per request. We count factory calls across several requests.
    calls = {"n": 0}

    def counting_factory():
        calls["n"] += 1
        return replay_backends()

    with TestClient(create_app(backends_factory=counting_factory), headers=auth()) as client:
        for _ in range(3):
            client.post("/answer", json={"question": "What projects operate in Kenya?"})
        client.get("/health")
    assert calls["n"] == 1                         # built once on startup, reused every request


def test_health_reports_offline_replay_backend(client):
    data = client.get("/health").json()
    assert data["status"] == "ok"
    assert data["backend"] == "replay"             # injected backends → offline Replay


def test_answer_requires_a_nonempty_question(client):
    assert client.post("/answer", json={}).status_code == 422            # missing field
    assert client.post("/answer", json={"question": ""}).status_code == 422  # empty string


def test_without_atlas_or_keys_answering_says_what_it_needs(auth, monkeypatch):
    monkeypatch.delenv("WDB_MONGODB_URI", raising=False)
    with TestClient(create_app(), headers=auth()) as c:
        assert c.get("/health").json()["backend"] == "off"
        assert c.post("/answer", json={"question": "Anything?"}).status_code == 503


def test_the_read_api_needs_a_signed_in_user(auth):
    with TestClient(create_app(backends_factory=replay_backends)) as c:
        assert c.post("/answer", json={"question": "What projects operate in Kenya?"}).status_code == 401
        assert c.get("/graph").status_code == 401
        assert c.get("/health").status_code == 200
        r = c.post("/answer", json={"question": "What projects operate in Kenya?"}, headers=auth())
        assert r.status_code == 200
