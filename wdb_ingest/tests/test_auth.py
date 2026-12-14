"""The Clerk session-token check: who may call, and which gate role they get."""

import time

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from wdb_ingest.app import create_app


@pytest.fixture
def anon(workflow, clerk_key):
    with TestClient(create_app(lambda: workflow)) as c:
        yield c


def test_no_token_is_401_but_health_stays_open(anon):
    assert anon.get("/submissions").status_code == 401
    assert anon.get("/config").status_code == 401
    assert anon.get("/health").status_code == 200


@pytest.mark.parametrize(
    "bad",
    [
        {"Authorization": "Bearer not-a-jwt"},
        {"Authorization": "Basic dXNlcjpwYXNz"},
        "expired",
        "other_site",
        "other_key",
    ],
)
def test_a_bad_token_is_401(anon, auth, bad):
    if bad == "expired":
        bad = auth(exp=int(time.time()) - 60)
    elif bad == "other_site":
        bad = auth(azp="https://evil.example")
    elif bad == "other_key":
        bad = auth(key=rsa.generate_private_key(public_exponent=65537, key_size=2048))
    assert anon.get("/submissions", headers=bad).status_code == 401


def test_admin_maps_to_curator_and_everyone_else_to_contributor(anon, auth, to_pending):
    sub = to_pending()
    for role in ("member", None, "superuser"):
        r = anon.post(f"/submissions/{sub.id}/curator-approve", headers=auth(role))
        assert r.status_code == 403, role
    r = anon.post(f"/submissions/{sub.id}/curator-approve", headers=auth("admin", "user_lore"))
    assert r.status_code == 200
    assert r.json()["history"][-1]["actor"] == "user_lore"



def test_the_name_is_shown_and_the_id_owns(anon, auth):
    r = anon.post(
        "/submit",
        params={"filename": "x.md", "format": "doc", "initiative": "ssf_research", "size_label": "1 KB"},
        content=b"# x",
        headers=auth(user="user_ana", name="Ana Silva"),
    )
    body = r.json()
    assert body["provenance"]["contributor"] == "Ana Silva"   # what the UI and the note show
    assert body["history"][0]["actor"] == "Ana Silva"
    assert body["owner"] == "user_ana"                        # what "my submissions" keys on
    renamed = anon.get("/submissions", headers=auth(user="user_ana", name="Ana S.")).json()
    assert [s["id"] for s in renamed] == [body["id"]]
    assert anon.get("/submissions", headers=auth(user="user_bob", name="Ana Silva")).json() == []
