"""HTTP-level checks — gate, config, preview, and write-seam validation over HTTP."""


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_config_exposes_canonical_initiatives(client):
    r = client.get("/config")
    assert r.status_code == 200
    data = r.json()
    assert "peskas" in data["initiatives"]
    assert "civ-kb" not in data["initiatives"]
    assert data["pinned_model"] == "claude-opus-4-8"


def test_preview_renders_canonical_markdown(client, to_pending):
    sub = to_pending()
    r = client.post(
        "/preview",
        json={
            "note": sub.draft.model_dump(by_alias=True),
            "provenance": sub.provenance.model_dump(by_alias=True),
        },
    )
    assert r.status_code == 200
    md = r.json()["markdown"]
    assert md.startswith("---\ncontributor: amina\n")
    assert f"# {sub.draft.title}" in md


def test_http_gate_forbids_contributor_signoff(client, to_pending):
    sub = to_pending()
    r = client.post(f"/submissions/{sub.id}/curator-approve", headers={"X-WDB-Role": "contributor"})
    assert r.status_code == 403
    r = client.post(f"/submissions/{sub.id}/curator-approve", headers={"X-WDB-Role": "curator"})
    assert r.status_code == 200
    assert r.json()["state"] == "QUEUED"


def test_patch_draft_refuses_path_traversal_with_400(client, to_pending):
    sub = to_pending()
    bad = sub.draft.model_dump(by_alias=True)
    bad["filename"] = "../../escape.md"
    r = client.patch(
        f"/submissions/{sub.id}/draft",
        json=bad,
        headers={"X-WDB-Role": "curator", "X-WDB-User": "curator"},
    )
    assert r.status_code == 400


def test_build_requires_curator(client, to_pending):
    sub = to_pending()
    client.post(f"/submissions/{sub.id}/curator-approve", headers={"X-WDB-Role": "curator"})
    assert client.post("/build", headers={"X-WDB-Role": "contributor"}).status_code == 403
    r = client.post("/build", headers={"X-WDB-Role": "curator"})
    assert r.status_code == 200
    assert r.json()["status"] == "AWAITING_BUILD"


def test_submit_over_http_stamps_contributor(client):
    r = client.post(
        "/submit",
        params={"filename": "x.md", "format": "doc", "initiative": "ssf_research", "size_label": "1 KB"},
        content=b"# x",
        headers={"X-WDB-User": "amina"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["state"] in ("SUBMITTED", "DRAFTED")
    assert body["provenance"]["contributor"] == "amina"
    assert body["targetPlacement"] == "ssf_research/x.md"


def test_role_scoped_listing(client, to_pending):
    to_pending(filename="a.md")
    curator_view = client.get("/submissions", headers={"X-WDB-Role": "curator"})
    assert curator_view.status_code == 200
    assert len(curator_view.json()) >= 1
    bob_view = client.get("/submissions", headers={"X-WDB-Role": "contributor", "X-WDB-User": "bob"})
    assert bob_view.json() == []
