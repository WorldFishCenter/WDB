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


def test_http_gate_forbids_contributor_signoff(client, to_pending, auth):
    sub = to_pending()
    r = client.post(f"/submissions/{sub.id}/curator-approve", headers=auth("member"))
    assert r.status_code == 403
    r = client.post(f"/submissions/{sub.id}/curator-approve", headers=auth("admin"))
    assert r.status_code == 200
    assert r.json()["state"] == "QUEUED"


def test_patch_draft_refuses_path_traversal_with_400(client, to_pending, auth):
    sub = to_pending()
    bad = sub.draft.model_dump(by_alias=True)
    bad["filename"] = "../../escape.md"
    r = client.patch(
        f"/submissions/{sub.id}/draft",
        json=bad,
        headers=auth("admin"),
    )
    assert r.status_code == 400


def test_build_requires_curator(client, to_pending, auth):
    sub = to_pending()
    client.post(f"/submissions/{sub.id}/curator-approve", headers=auth("admin"))
    assert client.post("/build", headers=auth("member")).status_code == 403
    r = client.post("/build", headers=auth("admin"))
    assert r.status_code == 200
    assert r.json()["status"] == "AWAITING_BUILD"


def test_submit_over_http_stamps_contributor(client, auth):
    r = client.post(
        "/submit",
        params={"filename": "x.md", "format": "doc", "initiative": "ssf_research", "size_label": "1 KB"},
        content=b"# x",
        headers=auth(user="amina"),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["state"] in ("SUBMITTED", "DRAFTED")
    assert body["provenance"]["contributor"] == "amina"
    assert body["targetPlacement"] == "ssf_research/x.md"


def test_role_scoped_listing(client, to_pending, auth):
    to_pending(filename="a.md")
    curator_view = client.get("/submissions", headers=auth("admin"))
    assert curator_view.status_code == 200
    assert len(curator_view.json()) >= 1
    bob_view = client.get("/submissions", headers=auth(user="bob"))
    assert bob_view.json() == []


def test_an_admin_takes_their_own_contribution_through_every_step(client, workflow, auth):
    from wdb_ingest.models import SubmissionInput

    inp = SubmissionInput(filename="mine.md", format="doc", sizeLabel="1 KB", initiative="ssf_research")
    mine = workflow.submit(inp, b"# mine\n", contributor="Lore", owner="user_lore", background=False)
    admin = auth("admin", user="user_lore")
    assert client.post(f"/submissions/{mine.id}/open-review", headers=admin).status_code == 200
    draft = workflow.get(mine.id).draft.model_dump(by_alias=True)
    assert client.patch(f"/submissions/{mine.id}/draft", json=draft, headers=admin).status_code == 200
    assert client.post(f"/submissions/{mine.id}/approve", headers=admin).status_code == 200
    r = client.post(f"/submissions/{mine.id}/curator-approve", headers=admin)
    assert r.status_code == 200 and r.json()["state"] == "QUEUED"
    assert workflow.get(mine.id).curator_edited is False

    theirs = workflow.submit(inp.model_copy(update={"filename": "theirs.md"}), b"# t\n",
                             contributor="Amina", owner="user_amina", background=False)
    assert client.post(f"/submissions/{theirs.id}/open-review", headers=admin).status_code == 403


def test_only_the_owner_takes_the_contributor_steps(client, workflow, auth):
    from wdb_ingest.models import SubmissionInput

    inp = SubmissionInput(filename="amina.md", format="doc", sizeLabel="1 KB", initiative="ssf_research")
    sub = workflow.submit(inp, b"# a\n", contributor="Amina", owner="user_amina", background=False)
    bob = auth(user="user_bob")
    assert client.post(f"/submissions/{sub.id}/open-review", headers=bob).status_code == 403
    amina = auth(user="user_amina")
    assert client.post(f"/submissions/{sub.id}/open-review", headers=amina).status_code == 200
    draft = workflow.get(sub.id).draft.model_dump(by_alias=True)
    assert client.patch(f"/submissions/{sub.id}/draft", json=draft, headers=bob).status_code == 403
    assert client.post(f"/submissions/{sub.id}/approve", headers=bob).status_code == 403


def test_a_contributor_edit_is_recorded_in_the_history(client, workflow, auth):
    from wdb_ingest.models import SubmissionInput

    inp = SubmissionInput(filename="e.md", format="doc", sizeLabel="1 KB", initiative="ssf_research")
    sub = workflow.submit(inp, b"# e\n", contributor="Amina", owner="user_amina", background=False)
    amina = auth(user="user_amina", name="Amina")
    client.post(f"/submissions/{sub.id}/open-review", headers=amina)
    draft = workflow.get(sub.id).draft.model_dump(by_alias=True)
    r = client.patch(f"/submissions/{sub.id}/draft", json=draft, headers=amina)
    last = r.json()["history"][-1]
    assert r.json()["state"] == last["state"] == "UNDER_REVIEW"
    assert last["actor"] == "Amina" and last["note"] == "Edited the note"
