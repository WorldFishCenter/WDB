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
            client.post("/conversations", json={"message": "What projects operate in Kenya?"})
        client.get("/health")
    assert calls["n"] == 1                         # built once on startup, reused every request


def test_health_reports_offline_replay_backend(client):
    data = client.get("/health").json()
    assert data["status"] == "ok"
    assert data["backend"] == "replay"             # injected backends → offline Replay


def test_a_conversation_needs_a_message_or_a_draft(client):
    assert client.post("/conversations", json={}).status_code == 422
    assert client.post("/conversations", json={"message": "  "}).status_code == 422


def test_without_atlas_or_keys_answering_says_it_is_not_set_up(auth, monkeypatch, caplog):
    monkeypatch.delenv("WDB_MONGODB_URI", raising=False)
    with TestClient(create_app(), headers=auth()) as c:
        assert c.get("/health").json()["backend"] == "off"
        r = c.post("/conversations", json={"message": "Anything?"})
    assert r.status_code == 503
    assert "WDB_MONGODB_URI" not in r.json()["detail"]  # a setting the person cannot change
    assert "WDB_MONGODB_URI" in caplog.text             # the log names it for whoever runs WDB


def test_the_read_api_needs_a_signed_in_user(auth):
    with TestClient(create_app(backends_factory=replay_backends)) as c:
        assert c.post("/conversations", json={"message": "What projects operate in Kenya?"}).status_code == 401
        assert c.get("/cost").status_code == 401
        assert c.get("/health").status_code == 200
        r = c.post("/conversations", json={"message": "What projects operate in Kenya?"}, headers=auth())
        assert r.status_code == 200
