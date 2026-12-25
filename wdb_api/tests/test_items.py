"""Add and review over HTTP (T22): offline, on the in-memory store and Replay backends, signed in
with real session tokens."""


from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from wdb_api.app import create_app
from wdb_answer.fixtures import memory_backends
from wdb_process.receive import Unreadable, content_hash, fetch, receive_link
from wdb_store.files import MemoryFiles
from wdb_store.models import Merge, Thing
from wdb_store.store import MemoryStore

ORIGIN = "http://localhost:3000"
NOTE = "Peskas monitors small-scale fisheries in Mozambique."
IDEA = "Peskas could also count fishers in Moçambique."
CSV = b"site,catch_kg\nA,1\nB,2\n"


def _desc(type_="note", title="t"):
    return {"type": type_, "title": title, "summary": "s", "authors": [], "date": "", "language": "en",
            "columns": []}


def _thing(category, name, quote, codes=()):
    return {"category": category, "name": name, "aliases": [], "codes": list(codes),
            "description": f"A {category}.", "quote": quote}


EXTRACTIONS = {
    content_hash(NOTE.encode()): {"things": [_thing("project", "Peskas", "Peskas monitors"),
                                             _thing("place", "Mozambique", "Mozambique", ["iso3166:MZ"])],
                                  "relations": []},
    content_hash(IDEA.encode()): {"things": [_thing("place", "Moçambique", "Moçambique", ["iso3166:MZ"])],
                                  "relations": []},
    content_hash(CSV): {"things": [], "relations": []},
}


@pytest.fixture
def setup():
    # Describe calls an idea a note: the writer's choice must win.
    described = {h: _desc() for h in EXTRACTIONS} | {content_hash(CSV): _desc("dataset", "catches")}
    matched = {h: {"decisions": []} for h in EXTRACTIONS}
    return memory_backends((MemoryStore(), MemoryFiles()), described=described,
                           extracted=EXTRACTIONS, matched=matched)


@pytest.fixture
def as_(setup, auth):
    """``as_(user, admin=False)`` → a client signed in as that user."""
    app = create_app(backends_factory=lambda: setup)
    clients = []

    def client(user, admin=False):
        c = TestClient(app, headers=auth("admin" if admin else "member", user, name=user.title()))
        c.__enter__()
        clients.append(c)
        return c

    yield client
    for c in clients:
        c.__exit__(None, None, None)


def test_add_review_and_approve_end_to_end(as_, setup):
    ana, bea, admin = as_("ana"), as_("bea"), as_("root", admin=True)

    # Add: a note, private by default, processed at once; the writer's kind stands.
    r = ana.post("/items", json={"kind": "note", "text": NOTE}).json()
    assert r["new"] and r["upload_url"] is None
    note = ana.get(f"/items/{r['item']['id']}").json()
    assert (note["item"]["state"], note["item"]["kind"]) == ("private", "note")
    assert {t["name"] for t in note["things"].values()} == {"Peskas", "Mozambique"}
    assert note["can"] == {"edit": True, "share": True, "review": False, "retry": False, "revise": False,
                           "consult": False, "delete": True, "restore": False, "erase": False,
                           "download": False, "merges": False, "upload": False}

    # Nobody else opens it, or finds it in their list; adding it again finds it.
    assert bea.get(f"/items/{note['item']['id']}").status_code == 404
    assert bea.get("/items").json()["items"] == []
    assert ana.post("/items", json={"kind": "note", "text": NOTE}).json()["new"] is False

    # An idea that shares the place: merged by code into the note's Mozambique.
    idea_id = ana.post("/items", json={"kind": "idea", "text": IDEA, "share": True}).json()["item"]["id"]
    idea = ana.get(f"/items/{idea_id}").json()
    assert (idea["item"]["state"], idea["item"]["kind"]) == ("pending", "idea")
    # Its merge log is the admin's, who alone undoes a merge.
    assert idea["merges"] == [] and not idea["can"]["merges"]
    (merge,) = admin.get(f"/items/{idea_id}").json()["merges"]
    assert merge["mention"]["name"] == "Moçambique" and merge["method"] == "code"

    # The owner edits; a member cannot review.
    assert ana.patch(f"/items/{idea_id}", json={"title": "Counting fishers"}).status_code == 200
    assert bea.patch(f"/items/{idea_id}", json={"title": "x"}).status_code == 404
    assert ana.get("/review").status_code == 403
    assert ana.post(f"/items/{idea_id}/approve", json={}).status_code == 403

    # The admin queue; returning needs a reason; the owner shares again.
    assert [i["id"] for i in admin.get("/review").json()] == [idea_id]
    assert admin.post(f"/items/{idea_id}/return", json={}).status_code == 409
    returned = admin.post(f"/items/{idea_id}/return", json={"note": "Say which district."}).json()
    assert returned["item"]["state"] == "returned"
    assert returned["item"]["history"][-1]["note"] == "Say which district."
    # People are shown by name, as their session token gives it; the id stays behind the scenes.
    assert (returned["item"]["owner_name"], returned["item"]["history"][-1]["name"]) == ("Ana", "Root")
    assert ana.post(f"/items/{idea_id}/share", json={}).json()["item"]["state"] == "pending"

    # The admin undoes the merge: the idea's own Moçambique; the note's Mozambique keeps its code.
    page = admin.get(f"/items/{idea_id}").json()
    assert page["can"]["review"] and page["merges"]
    # Only its owner consults about a private idea: an admin opens it to review, not as a reader.
    assert not page["can"]["consult"] and ana.get(f"/items/{idea_id}").json()["can"]["consult"]
    assert all(lk["can_remove"] for lk in page["links"])
    assert not any(lk["can_remove"] for lk in ana.get(f"/items/{idea_id}").json()["links"])
    new = admin.post(f"/merges/{merge['id']}/undo").json()["thing"]
    assert (new["name"], new["codes"]) == ("Moçambique", [])
    page = admin.get(f"/items/{idea_id}").json()
    assert page["merges"] == [] and {l["object"] for l in page["links"]} == {new["id"]}
    assert admin.post(f"/merges/{merge['id']}/undo").status_code == 404

    # Removing a wrong link, then approving.
    (link,) = page["links"]
    assert bea.delete(f"/items/{idea_id}/links/{link['id']}").status_code == 404  # she cannot open it
    assert admin.delete(f"/items/{idea_id}/links/{link['id']}").json() == {"removed": link["id"]}
    assert admin.get(f"/items/{idea_id}").json()["links"] == []
    assert admin.post(f"/items/{idea_id}/approve", json={}).json()["item"]["state"] == "org"

    # Now anyone opens it; they see no merges, and things never show who holds them.
    seen = bea.get(f"/items/{note['item']['id']}")
    assert seen.status_code == 404  # the note itself is still ana's alone
    org = bea.get(f"/items/{idea_id}").json()
    assert org["item"]["title"] == "Counting fishers" and org["merges"] == []
    assert org["can"] == {"edit": False, "share": False, "review": False, "retry": False, "revise": False,
                          "consult": True, "delete": False, "restore": False, "erase": False,
                          "download": False, "merges": False, "upload": False}
    for t in ana.get(f"/items/{note['item']['id']}").json()["things"].values():
        assert "owners" not in t and "embedding" not in t


def test_curated_links_are_added_edited_and_removed_by_who_may_edit_the_item(as_, setup):
    ana, bea, admin = as_("ana"), as_("bea"), as_("root", admin=True)
    note = ana.post("/items", json={"kind": "note", "text": NOTE}).json()["item"]["id"]
    idea = bea.post("/items", json={"kind": "idea", "text": IDEA}).json()["item"]["id"]
    beas = next(iter(bea.get(f"/items/{idea}").json()["things"]))  # Bea's private Moçambique

    # The picker: the item's own things, or a search over what every reader of the item may read.
    things = {t["name"]: t["id"] for t in ana.get(f"/items/{note}/things").json()}
    assert set(things) == {"Peskas", "Mozambique"}
    assert [t["name"] for t in ana.get(f"/items/{note}/things", params={"q": "mo"}).json()] == ["Mozambique"]
    assert bea.get(f"/items/{note}/things").status_code == 404

    body = {"subject": things["Peskas"], "relation": "works in", "object": things["Mozambique"],
            "note": "I ran its Pemba survey."}
    # "Part of" joins two projects (architecture §4.4): Mozambique is a place, however it is written.
    for bad in ({"relation": "same format as"}, {"relation": "similar to"}, {"note": " "},
                {"relation": "part of"}, {"relation": "Is  Part Of"},
                {"object": things["Peskas"]}, {"object": beas}, {"object": "no such thing"}):
        assert ana.post(f"/items/{note}/links", json=body | bad).status_code == 400, bad
    assert bea.post(f"/items/{note}/links", json=body).status_code == 404
    assert admin.post(f"/items/{note}/links", json=body).status_code == 403  # private: the owner's alone

    link = ana.post(f"/items/{note}/links", json=body).json()["link"]
    assert (link["basis"], link["author_name"], link["note"]) == ("curated", "Ana", "I ran its Pemba survey.")
    assert "author" not in link
    edited = ana.patch(f"/items/{note}/links/{link['id']}", json=body | {"relation": "monitors catch in"})
    assert edited.json()["link"]["relation"] == "monitors catch in"
    links = ana.get(f"/items/{note}").json()["links"]
    curated = [lk for lk in links if lk["basis"] == "curated"]
    assert [lk["relation"] for lk in curated] == ["monitors catch in"]
    found = next(lk for lk in links if lk["basis"] == "extracted")
    assert ana.patch(f"/items/{note}/links/{found['id']}", json=body).status_code == 404
    assert ana.delete(f"/items/{note}/links/{found['id']}").status_code == 403

    # In the organisation the owner no longer changes it; an admin does, between organisation things.
    ana.post(f"/items/{note}/share", json={})
    admin.post(f"/items/{note}/approve", json={})
    assert ana.post(f"/items/{note}/links", json=body).status_code == 403
    assert ana.delete(f"/items/{note}/links/{link['id']}").status_code == 403
    assert admin.post(f"/items/{note}/links", json=body | {"object": beas}).status_code == 400
    assert admin.delete(f"/items/{note}/links/{link['id']}").json() == {"removed": link["id"]}
    # A wrong link WDB found is often noticed after approval: an admin still removes it.
    assert next(lk for lk in admin.get(f"/items/{note}").json()["links"] if lk["id"] == found["id"])["can_remove"]
    assert admin.delete(f"/items/{note}/links/{found['id']}").json() == {"removed": found["id"]}
    assert admin.delete(f"/items/{note}/links/{found['id']}").status_code == 404
    # Undo: only who may remove it puts it back, once.
    assert ana.post(f"/items/{note}/links/{found['id']}/restore").status_code == 403
    assert admin.post(f"/items/{note}/links/{found['id']}/restore").json() == {"restored": found["id"]}
    assert found["id"] in {lk["id"] for lk in bea.get(f"/items/{note}").json()["links"]}
    assert admin.post(f"/items/{note}/links/{found['id']}/restore").status_code == 404
    added = admin.post(f"/items/{note}/links", json=body).json()["link"]
    assert added["author_name"] == "Root"
    assert [lk["id"] for lk in bea.get(f"/items/{note}").json()["links"] if lk["basis"] == "curated"] == [added["id"]]


def test_a_file_is_uploaded_by_the_browser_then_processed(as_, setup):
    ana = as_("ana")
    body = {"kind": "file", "name": "catches.csv", "hash": content_hash(CSV), "size": len(CSV),
            "content_type": "text/csv", "origin": ORIGIN}
    assert ana.post("/items", json=body | {"origin": "https://evil.example"}).status_code == 400
    r = ana.post("/items", json=body).json()
    item_id = r["item"]["id"]
    assert r["new"] and r["item"]["state"] == "processing"
    assert as_("bea").post(f"/items/{item_id}/uploaded").status_code == 404

    setup.files.put(r["upload_url"], CSV)
    assert ana.post(f"/items/{item_id}/uploaded").status_code == 200
    page = ana.get(f"/items/{item_id}").json()
    assert (page["item"]["state"], page["item"]["kind"], page["item"]["title"]) == ("private", "dataset", "catches")
    assert ana.post(f"/items/{item_id}/uploaded").status_code == 409


def test_with_a_queue_processing_waits_for_the_queue_and_only_the_queue_may_call(as_, setup, monkeypatch):
    from google.oauth2 import id_token

    url, account = "https://wdb-api.example", "wdb-api@p.iam.gserviceaccount.com"
    monkeypatch.setenv("WDB_TASKS_URL", url)
    monkeypatch.setenv("WDB_TASKS_SA", account)
    tokens = {"queue": {"email": account, "email_verified": True},
              "other": {"email": "someone@example.com", "email_verified": True}}

    def verify(token, request, audience):
        if audience != url or token not in tokens:
            raise ValueError("bad token")
        return tokens[token]

    monkeypatch.setattr(id_token, "verify_oauth2_token", verify)
    queued = []
    setup.queue = queued.append
    ana = as_("ana")
    item_id = ana.post("/items", json={"kind": "note", "text": NOTE}).json()["item"]["id"]
    assert queued == [item_id]
    assert ana.get(f"/items/{item_id}").json()["item"]["state"] == "processing"

    task = f"/tasks/process/{item_id}"
    assert ana.post(task).status_code == 401  # a Clerk session is not the queue
    for token in ("other", "forged"):
        assert ana.post(task, headers={"authorization": f"Bearer {token}"}).status_code == 401
    r = ana.post(task, headers={"authorization": "Bearer queue"})
    assert r.status_code == 200 and r.json() == {"state": "private"}


def test_the_queues_last_attempt_fails_the_item_and_its_owner_tries_again(as_, setup, monkeypatch):
    import anthropic
    import httpx
    from google.oauth2 import id_token

    monkeypatch.setenv("WDB_TASKS_URL", "https://wdb-api.example")
    monkeypatch.setenv("WDB_TASKS_SA", "wdb-api@p.iam.gserviceaccount.com")
    monkeypatch.setattr(id_token, "verify_oauth2_token", lambda token, request, audience: {
        "email": "wdb-api@p.iam.gserviceaccount.com", "email_verified": True})
    queued = []
    setup.queue = queued.append
    ana, bea = as_("ana"), as_("bea")
    item_id = ana.post("/items", json={"kind": "note", "text": NOTE}).json()["item"]["id"]
    task, claude = f"/tasks/process/{item_id}", setup.claude

    class Overloaded:
        def json(self, *args, **kwargs):
            response = httpx.Response(529, request=httpx.Request("POST", "https://api.anthropic.com"))
            raise anthropic.InternalServerError("overloaded", response=response, body=None)

    setup.claude = Overloaded()
    for retries in ("0", "1"):  # an error that may pass answers 500: Cloud Tasks retries
        with pytest.raises(anthropic.InternalServerError):
            ana.post(task, headers={"authorization": "Bearer q", "X-CloudTasks-TaskRetryCount": retries})
    r = ana.post(task, headers={"authorization": "Bearer q", "X-CloudTasks-TaskRetryCount": "2"})
    assert r.status_code == 200 and r.json() == {"state": "failed"}

    (row,) = ana.get("/items").json()["items"]
    assert row["state"] == "failed" and row["can"]["retry"] and "Try again later" in row["history"][-1]["note"]
    assert bea.post(f"/items/{item_id}/retry", json={}).status_code == 404
    assert ana.post(f"/items/{item_id}/retry", json={}).json()["item"]["state"] == "processing"
    assert queued == [item_id, item_id]
    setup.claude = claude
    r = ana.post(task, headers={"authorization": "Bearer q"})
    assert r.json() == {"state": "private"}
    assert ana.post(f"/items/{item_id}/retry", json={}).status_code == 409


def test_an_admin_requeues_items_left_being_read(as_, setup, monkeypatch):
    from wdb_store import gate

    queued = []
    setup.queue = queued.append
    ana, admin = as_("ana"), as_("root", admin=True)
    with monkeypatch.context() as m:
        m.setattr(gate, "_now", lambda: "2026-12-18T08:00:00Z")
        stuck = ana.post("/items", json={"kind": "note", "text": NOTE}).json()["item"]["id"]
    fresh = ana.post("/items", json={"kind": "idea", "text": IDEA}).json()["item"]["id"]
    assert queued == [stuck, fresh]

    assert [i["id"] for i in admin.get("/review?state=processing").json()] == [stuck, fresh]
    assert ana.post("/requeue").status_code == 403
    assert admin.post("/requeue").json() == {"requeued": [stuck]}
    assert queued == [stuck, fresh, stuck]


def test_undo_refuses_a_merge_logged_before_it_recorded_what_it_added(as_, setup):
    ana, admin = as_("ana"), as_("root", admin=True)
    item_id = ana.post("/items", json={"kind": "note", "text": NOTE}).json()["item"]["id"]
    thing = next(iter(ana.get(f"/items/{item_id}").json()["things"]))
    old = Merge(item=item_id, thing=thing, mention={"name": "x"}, method="code", rule_version=1, at="t")
    setup.store._insert("merges", [old.model_dump(mode="json", exclude={"aliases", "codes"})])
    r = admin.post(f"/merges/{old.id}/undo")
    assert r.status_code == 409 and "cannot be undone safely" in r.json()["detail"]


def test_an_admin_lists_possible_duplicates_merges_two_things_and_undoes_it(as_, setup):
    ana, admin = as_("ana"), as_("root", admin=True)
    item_id = ana.post("/items", json={"kind": "note", "text": NOTE, "share": True}).json()["item"]["id"]
    admin.post(f"/items/{item_id}/approve", json={})
    peskas = next(t for t in ana.get(f"/items/{item_id}").json()["things"].values() if t["name"] == "Peskas")
    twin = Thing(rule_version=1, category="project", name="PESKAS", aliases=["PeskAAS"], visibility="org",
                 owners=["bea"])
    private = Thing(rule_version=1, category="project", name="Peskas", owners=["bea"])
    setup.store.add_things([twin, private])

    assert ana.get("/duplicates").status_code == 403
    assert ana.post(f"/things/{peskas['id']}/merge", json={"other": twin.id}).status_code == 403
    (pair,) = admin.get("/duplicates").json()["things"]  # bea's private one pairs with nothing
    assert {pair["a"]["id"], pair["b"]["id"]} == {peskas["id"], twin.id} and pair["name"] == "peskas"
    assert "owners" not in pair["a"] and "embedding" not in pair["a"]
    counts = {pair["a"]["id"]: pair["a"]["items"], pair["b"]["id"]: pair["b"]["items"]}
    assert counts == {peskas["id"]: 1, twin.id: 0}

    # Admin can remove a misplaced alias directly; non-admins get 403.
    assert ana.delete(f"/things/{twin.id}/aliases", params={"alias": "PeskAAS"}).status_code == 403
    removed = admin.delete(f"/things/{twin.id}/aliases", params={"alias": "PeskAAS"})
    assert removed.status_code == 200 and removed.json()["thing"]["aliases"] == []
    assert admin.delete(f"/things/{twin.id}/aliases", params={"alias": "PeskAAS"}).status_code == 404
    # Re-add alias so the merge check below still verifies alias transfer.
    setup.store._update("things", {"_id": twin.id}, {"$addToSet": {"aliases": "PeskAAS"}})

    assert admin.post(f"/things/{peskas['id']}/merge", json={"other": private.id}).status_code == 409
    assert admin.post(f"/things/{peskas['id']}/merge", json={"other": "nope"}).status_code == 404
    merge_id = admin.post(f"/things/{peskas['id']}/merge", json={"other": twin.id}).json()["merge"]
    listed = admin.get("/duplicates").json()
    assert listed["things"] == []
    assert [(m["kept"]["name"], m["gone"]["name"]) for m in listed["merged"]] == [("Peskas", "PESKAS")]
    assert ana.get(f"/items/{item_id}").json()["things"][peskas["id"]]["aliases"] == ["PeskAAS"]

    assert admin.post(f"/merges/{merge_id}/undo").json()["thing"]["name"] == "PESKAS"
    listed = admin.get("/duplicates").json()
    assert len(listed["things"]) == 1 and listed["merged"] == []

    # Admin can dismiss a pair as "not duplicates" (hiding it from /duplicates and /admin/counts) and restore it.
    assert ana.post("/duplicates/dismiss", json={"kind": "thing", "a": peskas["id"], "b": twin.id}).status_code == 403
    dismissal_id = admin.post("/duplicates/dismiss", json={"kind": "thing", "a": peskas["id"], "b": twin.id}).json()["dismissed"]
    after_dismiss = admin.get("/duplicates").json()
    assert after_dismiss["things"] == [] and len(after_dismiss["dismissed"]) == 1
    assert admin.get("/admin/counts").json()["duplicates"] == 0

    assert ana.delete(f"/duplicates/dismiss/{dismissal_id}").status_code == 403
    assert admin.delete(f"/duplicates/dismiss/{dismissal_id}").status_code == 200
    assert admin.delete(f"/duplicates/dismiss/{dismissal_id}").status_code == 404
    assert len(admin.get("/duplicates").json()["things"]) == 1
    assert admin.get("/admin/counts").json()["duplicates"] == 1


def test_with_atlas_but_no_model_keys_items_fail_honestly_and_asking_is_off(auth, monkeypatch):
    """One setup decides both: processing replays nothing recorded, answering says what it needs."""
    store, files = MemoryStore(), MemoryFiles()
    monkeypatch.setenv("WDB_MONGODB_URI", "mongodb://atlas")
    for key in ("ANTHROPIC_API_KEY", "VOYAGE_API_KEY", "WDB_KEY_SECRET"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr("wdb_store.store.MongoStore", lambda uri: store)
    monkeypatch.setattr("wdb_store.files.GcsFiles", lambda: files)
    with TestClient(create_app(), headers=auth()) as c:
        item = c.post("/items", json={"kind": "note", "text": NOTE}).json()["item"]
        assert c.get(f"/items/{item['id']}").json()["item"]["state"] == "failed"
        assert c.post("/conversations", json={"message": "Anything?"}).status_code == 503


def test_without_atlas_the_routes_say_so(auth, monkeypatch):
    monkeypatch.delenv("WDB_MONGODB_URI", raising=False)
    with TestClient(create_app(), headers=auth()) as c:
        assert c.get("/items").status_code == 503


# ---- links ----

@pytest.mark.parametrize("url, reason", [
    ("http://127.0.0.1/admin", "private network"),
    ("http://localhost:8000/", "private network"),
    ("http://169.254.169.254/computeMetadata/v1/", "private network"),
    ("ftp://example.org/a.pdf", "Only http and https"),
    ("not a link", "Only http and https"),
])
def test_a_link_into_a_private_network_or_not_on_the_web_is_refused(url, reason):
    with pytest.raises(Unreadable, match=reason):
        fetch(url)


def served(ctype: str, body: bytes, **headers):
    """A fake fetcher serving one response, whatever is asked."""
    return lambda url, ask=None: ({"content-type": ctype, **headers}, body)


def test_a_page_becomes_text_and_a_pdf_link_a_file():
    page = served("text/html; charset=utf-8", b"<html><head><style>p{}</style><script>x()</script></head>"
                  b"<body><h1>Peskas</h1><p>Catches in <b>Mozambique</b> rose.<br>Effort fell.</p></body></html>",
                  **{"last-modified": "Tue, 03 Mar 2026 10:00:00 GMT", "etag": '"v1"'})
    assert fetch("https://e.org/x", get=page) == {
        "text": "Peskas\nCatches in Mozambique rose.\nEffort fell.", "date": "2026-03-03T10:00:00Z", "etag": '"v1"'}
    pdf = served("application/pdf", b"%PDF")
    assert fetch("https://e.org/files/Annual%20report.pdf", get=pdf) == {
        "name": "Annual report.pdf", "data": b"%PDF", "date": None, "etag": ""}
    assert fetch("https://e.org/download?id=3", get=pdf)["name"] == "link.pdf"
    with pytest.raises(Unreadable, match="image/png"):
        fetch("https://e.org/a.png", get=served("image/png", b""))


def test_a_linked_file_is_stored_as_the_items_original():
    store, files = MemoryStore(), MemoryFiles()
    item, new = receive_link(store, files, "ana", "https://e.org/catches.csv",
                             get=served("text/csv", CSV))
    assert new and item.url == "https://e.org/catches.csv" and files.read(item.id, "catches.csv") == CSV
    again, new = receive_link(store, files, "ana", "https://mirror.org/c.csv", get=served("text/csv", CSV))
    assert (again.id, new) == (item.id, False)


def test_a_datasets_grain_is_confirmed_or_edited_as_a_subject_never_a_shape(as_, setup):
    ana, bea = as_("ana"), as_("bea")
    body = {"kind": "file", "name": "catches.csv", "hash": content_hash(CSV), "size": len(CSV),
            "content_type": "text/csv", "origin": ORIGIN}
    r = ana.post("/items", json=body).json()
    setup.files.put(r["upload_url"], CSV)
    data = r["item"]["id"]
    ana.post(f"/items/{data}/uploaded")
    note = ana.post("/items", json={"kind": "note", "text": NOTE}).json()["item"]["id"]

    for shape in ("one row per record", "long format", "tidy table"):
        assert ana.patch(f"/items/{data}", json={"grain": shape}).status_code == 400, shape
    assert ana.patch(f"/items/{note}", json={"grain": "one note"}).status_code == 400
    assert bea.patch(f"/items/{data}", json={"grain": "one catch"}).status_code == 404

    item = ana.patch(f"/items/{data}", json={"grain": " one catch item of a trip "}).json()["item"]
    assert (item["grain"], item["grain_by"]) == ("one catch item of a trip", "Ana")
    assert ana.get(f"/items/{data}").json()["item"]["grain_by"] == "Ana"


def test_the_owner_changes_the_type_an_admin_at_review_and_the_kind_follows(as_, setup):
    ana, bea, admin = as_("ana"), as_("bea"), as_("root", admin=True)
    note = ana.post("/items", json={"kind": "note", "text": NOTE, "share": True}).json()["item"]["id"]

    # The Add page's list and the review queue say who may change each item's type.
    (row,) = ana.get("/items").json()["items"]
    assert (row["id"], row["type"], row["type_by"], row["can"]["edit"]) == (note, "note", "", True)
    assert admin.get("/review").json()[0]["can"]["edit"]

    assert ana.patch(f"/items/{note}", json={"type": "paper"}).status_code == 422  # not on the list
    assert bea.patch(f"/items/{note}", json={"type": "report"}).status_code == 404
    item = ana.patch(f"/items/{note}", json={"type": "idea"}).json()["item"]
    assert (item["type"], item["type_by"], item["kind"]) == ("idea", "Ana", "idea")

    item = admin.patch(f"/items/{note}", json={"type": "report"}).json()["item"]
    assert (item["type"], item["type_by"], item["kind"]) == ("report", "Root", "document")
    admin.post(f"/items/{note}/approve", json={})
    assert ana.patch(f"/items/{note}", json={"type": "idea"}).status_code == 403
    assert not ana.get("/items").json()["items"][0]["can"]["edit"]
    assert bea.get(f"/items/{note}").json()["item"]["kind"] == "document"


def test_an_owner_deletes_their_item_and_an_admin_restores_or_erases_it(as_, setup):
    ana, bea, admin = as_("ana"), as_("bea"), as_("root", admin=True)
    note = ana.post("/items", json={"kind": "note", "text": NOTE}).json()["item"]["id"]
    # An idea merged by code into the note's Mozambique, giving it the name "Moçambique".
    idea = ana.post("/items", json={"kind": "idea", "text": IDEA}).json()["item"]["id"]

    assert bea.post(f"/items/{note}/delete", json={}).status_code == 404  # she cannot open it
    assert ana.post(f"/items/{note}/restore", json={}).status_code == 403
    assert ana.delete(f"/items/{note}").status_code == 403
    moved = ana.post(f"/items/{idea}/delete", json={}).json()["item"]
    assert (moved["state"], moved["visibility"], moved["history"][-1]["name"]) == ("deleted", "hidden", "Ana")

    # Gone for its owner: no page, not in their list, and adding it again makes a new item.
    assert ana.get(f"/items/{idea}").status_code == 404
    assert [i["id"] for i in ana.get("/items").json()["items"]] == [note]
    assert ana.post(f"/items/{idea}/restore", json={}).status_code == 404

    # Review lists it for admins, who see it and may restore or erase it.
    assert admin.get("/review").json() == []
    assert [i["id"] for i in admin.get("/review?state=deleted").json()] == [idea]
    can = admin.get(f"/items/{idea}").json()["can"]
    assert (can["delete"], can["restore"], can["erase"], can["edit"]) == (False, True, True, False)
    assert admin.post(f"/items/{idea}/restore", json={}).json()["item"]["state"] == "private"
    assert ana.get(f"/items/{idea}").status_code == 200
    assert admin.delete(f"/items/{idea}").status_code == 409  # erase only what is deleted

    # Erased: the note's Mozambique stays, without the name the idea gave it.
    admin.post(f"/items/{idea}/delete", json={})
    assert admin.delete(f"/items/{idea}").json() == {"erased": idea}
    assert admin.get(f"/items/{idea}").status_code == 404
    (mz,) = [t for t in ana.get(f"/items/{note}").json()["things"].values() if t["name"] == "Mozambique"]
    assert "Moçambique" not in mz["aliases"] and mz["codes"] == ["iso3166:MZ"]
    assert setup.store.merges(idea) == [] and setup.store.item_links(idea) == []
    assert ana.post("/items", json={"kind": "idea", "text": IDEA}).json()["new"]


def test_an_item_deleted_while_waiting_to_be_read_is_not_read_and_erase_takes_its_files(as_, setup):
    from wdb_api.items import _process

    ana, admin = as_("ana"), as_("root", admin=True)
    r = ana.post("/items", json={"kind": "file", "name": "catches.csv", "hash": content_hash(CSV),
                                 "size": len(CSV), "content_type": "text/csv", "origin": ORIGIN}).json()
    item_id = r["item"]["id"]
    setup.files.put(r["upload_url"], CSV)
    assert ana.post(f"/items/{item_id}/delete", json={}).json()["item"]["state"] == "deleted"
    assert ana.post(f"/items/{item_id}/uploaded").status_code == 404
    assert _process(setup, item_id).state == "deleted"  # the queue's call, had it been queued
    assert setup.store.item_passages(item_id) == []

    # Restored while it was being read: it is read now.
    assert admin.post(f"/items/{item_id}/restore", json={}).json()["item"]["state"] == "processing"
    assert ana.get(f"/items/{item_id}").json()["item"]["state"] == "private"
    assert [p for p in setup.files.objects if item_id in p]  # the original and the table WDB derived

    admin.post(f"/items/{item_id}/delete", json={})
    admin.delete(f"/items/{item_id}")
    assert [p for p in setup.files.objects if item_id in p] == []
    assert _process(setup, item_id) is None  # a queued call for an erased item does nothing


# ---- new versions and the weekly check (T50) ----

DOC = b"# Peskas\n\nPeskas monitors catch in Mozambique."
DOC2 = b"# Peskas\n\nPeskas monitors catch in Kenya."


def test_a_new_version_of_a_file_replaces_it_for_answers_and_keeps_the_curated_links(as_, setup):
    ana, bea, admin = as_("ana"), as_("bea"), as_("root", admin=True)
    for data, place, code in ((DOC, "Mozambique", "iso3166:MZ"), (DOC2, "Kenya", "iso3166:KE")):
        h = content_hash(data)
        setup.claude.recorded.setdefault("describe", {})[h] = _desc("report", "Peskas")
        setup.claude.recorded.setdefault("extract", {})[h] = {
            "things": [_thing("project", "Peskas", "Peskas monitors"), _thing("place", place, place, [code])],
            "relations": []}
        setup.claude.recorded.setdefault("match", {})[h] = {"decisions": []}
    r = ana.post("/items", json={"kind": "file", "name": "peskas.md", "hash": content_hash(DOC), "size": len(DOC),
                                 "origin": ORIGIN}).json()
    item_id = r["item"]["id"]
    setup.files.put(r["upload_url"], DOC)
    ana.post(f"/items/{item_id}/uploaded")
    ana.post(f"/items/{item_id}/share", json={})
    admin.post(f"/items/{item_id}/approve", json={})
    things = {t["name"]: t["id"] for t in ana.get(f"/items/{item_id}").json()["things"].values()}
    admin.post(f"/items/{item_id}/links", json={"subject": things["Peskas"], "relation": "works in",
                                                "object": things["Mozambique"], "note": "Its team says so."})

    # Its owner keeps the organisation's copy current; another member cannot.
    body = {"name": "peskas.md", "hash": content_hash(DOC2), "size": len(DOC2), "origin": ORIGIN}
    assert ana.get(f"/items/{item_id}").json()["can"]["revise"]
    assert not bea.get(f"/items/{item_id}").json()["can"]["revise"]
    assert bea.post(f"/items/{item_id}/versions", json=body).status_code == 403
    assert ana.post(f"/items/{item_id}/versions", json=body | {"hash": content_hash(DOC)}).status_code == 400
    r = ana.post(f"/items/{item_id}/versions", json=body).json()
    uploaded = {"file": r["file"], "hash": content_hash(DOC2)}
    assert ana.post(f"/items/{item_id}/versions/uploaded", json=uploaded).status_code == 409  # not uploaded yet
    assert ana.post(f"/items/{item_id}/versions/uploaded", json=uploaded | {"file": "../x/" + r["file"]}).status_code == 400
    setup.files.put(r["upload_url"], DOC2)
    assert bea.post(f"/items/{item_id}/versions/uploaded", json=uploaded).status_code == 403
    assert ana.post(f"/items/{item_id}/versions/uploaded", json=uploaded).json()["item"]["state"] == "processing"

    page = bea.get(f"/items/{item_id}").json()  # read at once, there being no queue here
    item = page["item"]
    assert (item["state"], item["file"].rsplit("/", 1)[1]) == ("org", r["file"])
    (old,) = item["versions"]  # sent without its text or hash
    assert set(old) == {"file", "source_date", "received", "replaced"} and old["file"].endswith("/peskas.md")
    assert item["as_of"] == item["received"][:10]  # no date of its own: when WDB read it
    named = {page["things"][lk["object"]]["name"] for lk in page["links"] if lk["subject"] == item_id}
    assert named == {"Peskas", "Kenya"}
    assert [lk["note"] for lk in page["links"] if lk["basis"] == "curated"] == ["Its team says so."]

    # No review: an admin sees the new version among what changed.
    (row,) = admin.get("/refreshes").json()["uploaded"]
    assert (row["id"], row["uploaded"]["actor"], row["uploaded"]["at"]) == (item_id, "ana", item["received"])
    assert as_("bea").get("/refreshes").status_code == 403


def test_the_weekly_check_queues_one_task_per_link_and_an_admin_sees_what_it_found(as_, setup, monkeypatch):
    from google.oauth2 import id_token

    from wdb_api.items import _process
    from wdb_process import refresh as refresh_module

    monkeypatch.setenv("WDB_TASKS_URL", "https://wdb-api.example")
    monkeypatch.setenv("WDB_TASKS_SA", "wdb-api@p.iam.gserviceaccount.com")

    def verify(token, request, audience):
        if token != "queue":
            raise ValueError("bad token")
        return {"email": "wdb-api@p.iam.gserviceaccount.com", "email_verified": True}

    monkeypatch.setattr(id_token, "verify_oauth2_token", verify)
    ana, admin = as_("ana"), as_("root", admin=True)
    ana.post("/items", json={"kind": "note", "text": NOTE})  # not a link: never asked
    item, _ = receive_link(setup.store, setup.files, "ana", "https://e.org/c.csv", get=served("text/csv", CSV))
    _process(setup, item.id)
    queued = []
    setup.queue = lambda item_id, task="process": queued.append((item_id, task))
    queue = {"authorization": "Bearer queue"}

    assert admin.get("/refreshes").json() == {"last": None, "items": [], "uploaded": []}  # no check has run
    assert ana.post("/tasks/refresh").status_code == 401  # a Clerk session is not the scheduler
    assert ana.post("/tasks/refresh", headers=queue).json() == {"queued": 1}
    assert queued == [(item.id, "refresh")]

    monkeypatch.setattr(refresh_module, "_get", served("text/csv", CSV + b"C,3\n"))
    assert ana.post(f"/tasks/refresh/{item.id}").status_code == 401
    assert ana.post(f"/tasks/refresh/{item.id}", headers=queue).json() == {"outcome": "changed"}
    assert queued[-1] == (item.id, "process")  # read again on the queue, like anything added
    assert as_("bea").get("/refreshes").status_code == 403
    found = admin.get("/refreshes").json()
    (row,) = found["items"]
    assert (row["id"], row["state"], row["refresh"]["outcome"]) == (item.id, "processing", "changed")
    assert found["last"] == row["refresh"]["at"]


def test_an_original_is_downloaded_by_who_may_see_it_and_never_from_a_private_item_of_someone_else(as_, setup):
    ana, bea, admin = as_("ana"), as_("bea"), as_("root", admin=True)

    def download(who, item_id):
        r = who.get(f"/items/{item_id}/original", follow_redirects=False)
        return unquote(r.headers["location"]) if r.status_code == 307 else r.status_code

    body = {"kind": "file", "name": "Captura Moçambique.csv", "hash": content_hash(CSV), "size": len(CSV),
            "content_type": "text/csv", "origin": ORIGIN}
    r = ana.post("/items", json=body).json()
    item_id = r["item"]["id"]
    setup.files.put(r["upload_url"], CSV)
    ana.post(f"/items/{item_id}/uploaded")
    saved = (f"memory://items/{item_id}/Captura Moçambique.csv?attachment; filename=\"Captura Mocambique.csv\"; "
             "filename*=UTF-8''Captura Moçambique.csv")

    # Private: its owner only; an admin opens the page but not a file never offered to the organisation.
    assert download(ana, item_id) == saved and ana.get(f"/items/{item_id}").json()["can"]["download"]
    assert download(bea, item_id) == 404
    assert download(admin, item_id) == 404 and not admin.get(f"/items/{item_id}").json()["can"]["download"]

    # Waiting for review: the admin too. The organisation's: every member.
    ana.post(f"/items/{item_id}/share", json={})
    assert (download(admin, item_id), download(bea, item_id)) == (saved, 404)
    admin.post(f"/items/{item_id}/approve", json={})
    assert download(bea, item_id) == saved

    # A new version is saved under the name it was uploaded with, not the name WDB stores it under.
    h = content_hash(DOC)
    setup.claude.recorded.setdefault("describe", {})[h] = _desc("report", "Peskas")
    setup.claude.recorded.setdefault("extract", {})[h] = {"things": [], "relations": []}
    setup.claude.recorded.setdefault("match", {})[h] = {"decisions": []}
    v = ana.post(f"/items/{item_id}/versions", json={"name": "peskas.md", "hash": content_hash(DOC),
                                                     "size": len(DOC), "origin": ORIGIN}).json()
    setup.files.put(v["upload_url"], DOC)
    ana.post(f"/items/{item_id}/versions/uploaded", json={"file": v["file"], "hash": content_hash(DOC)})
    assert download(bea, item_id).endswith('filename="peskas.md"; filename*=UTF-8\'\'peskas.md')

    # Deleted: admins only.
    ana.post(f"/items/{item_id}/delete", json={})
    assert (download(ana, item_id), download(bea, item_id)) == (404, 404)
    assert download(admin, item_id).startswith(f"memory://items/{item_id}/{v['file']}?")

    # A deleted item never offered stays its owner's, even for an admin.
    note = ana.post("/items", json={"kind": "note", "text": NOTE}).json()["item"]["id"]
    ana.post(f"/items/{note}/delete", json={})
    assert download(admin, note) == 404

    # A note or idea has no file; a link's original is its source.
    idea = ana.post("/items", json={"kind": "idea", "text": IDEA}).json()["item"]["id"]
    assert download(ana, idea) == 404
    link, _ = receive_link(setup.store, setup.files, "ana", "https://e.org/catches.csv", get=served("text/csv", CSV))
    assert download(ana, link.id) == "https://e.org/catches.csv"
    assert download(bea, link.id) == 404


def test_admin_counts_reports_pending_reviews_and_caches_duplicates_by_store_version(as_, setup):
    from wdb_store.models import Conversation, Thing

    ana, admin = as_("ana"), as_("root", admin=True)
    assert ana.get("/admin/counts").status_code == 403

    # One private item and one shared (pending) item.
    ana.post("/items", json={"kind": "note", "text": NOTE})
    shared = ana.post("/items", json={"kind": "idea", "text": IDEA, "share": True}).json()["item"]["id"]

    # Two org things with the same folded name -> 1 duplicate thing pair.
    t1 = Thing(rule_version=1, category="project", name="Peskas Kenya", visibility="org", owners=["ana"])
    t2 = Thing(rule_version=1, category="project", name="peskas.kenya", visibility="org", owners=["ana"])
    setup.store.add_things([t1, t2])

    embed_calls = 0

    class CountingEmbedder:
        model = "counting"
        dimensions = 2

        def __call__(self, texts, *, query):
            nonlocal embed_calls
            embed_calls += 1
            return [[1.0, 0.0] for _ in texts]

    setup.embedder = CountingEmbedder()

    # First call: cold cache -> immediate review count, schedules background refresh (which TestClient runs).
    first = admin.get("/admin/counts").json()
    assert first["review"] == 1 and first["duplicates"] is None and first["duplicates_stale"] is True
    assert embed_calls == 1

    # Second call: warm cache -> fresh duplicate count with zero extra embedder calls.
    second = admin.get("/admin/counts").json()
    assert second == {"review": 1, "duplicates": 1, "duplicates_stale": False}
    assert embed_calls == 1

    # Opening /duplicates reuses the exact same versioned cache without calling the embedder again.
    dups = admin.get("/duplicates").json()
    assert len(dups["things"]) == 1 and embed_calls == 1

    # Conversations never move store_version, so they never invalidate the duplicates cache.
    setup.store.add_conversation(Conversation(owner="ana", title="Hello"))
    assert admin.get("/admin/counts").json() == {"review": 1, "duplicates": 1, "duplicates_stale": False}
    assert embed_calls == 1

    # Merging the duplicate pair moves store_version -> cache refreshes and count drops to 0.
    admin.post(f"/things/{t1.id}/merge", json={"other": t2.id})
    after_merge = admin.get("/admin/counts").json()
    assert after_merge["duplicates_stale"] is True and embed_calls == 2
    fresh = admin.get("/admin/counts").json()
    assert fresh == {"review": 1, "duplicates": 0, "duplicates_stale": False} and embed_calls == 2

    # Approving the pending item drops the review count to 0.
    admin.post(f"/items/{shared}/approve", json={})
    assert admin.get("/admin/counts").json()["review"] == 0

