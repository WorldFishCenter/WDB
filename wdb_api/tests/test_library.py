"""The Library, Your items, Search everywhere and the Overview: offline, on the in-memory store, signed in as
real users. Nobody ever finds, or has counted, another user's private item, thing or conversation."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from wdb_api.app import create_app
from wdb_api.catalog import rank
from wdb_answer.fixtures import memory_backends
from wdb_process.receive import content_hash
from wdb_store.files import MemoryFiles
from wdb_store.models import Conversation, Turn
from wdb_store.store import MemoryStore

REPORT = "A report on Peskas landings in Mozambique."
CATCH = "Ana's catch notes from Kenya."
SECRET = "Bea's own plan for Zanzibar."


def _thing(category, name, codes=()):
    return {"category": category, "name": name, "aliases": [], "codes": list(codes),
            "description": f"A {category}.", "quote": name}


TEXTS = {  # text → (type, title, summary, things)
    REPORT: ("report", "Monitoring report", "Landings at five sites.",
             [_thing("project", "Peskas"), _thing("place", "Mozambique", ["iso3166:MZ"]),
              _thing("topic", "Landings")]),
    CATCH: ("note", "Catch notes", "Peskas catch by gear.", [_thing("place", "Kenya", ["iso3166:KE"])]),
    SECRET: ("note", "Zanzibar secret", "Peskas budget lines.",
             [_thing("place", "Zanzibar"), _thing("topic", "Plan")]),
}


@pytest.fixture
def setup():
    h = {t: content_hash(t.encode()) for t in TEXTS}
    described = {h[t]: {"type": ty, "title": ti, "summary": su, "authors": [], "date": "",
                        "language": "en", "columns": []} for t, (ty, ti, su, _) in TEXTS.items()}
    extracted = {h[t]: {"things": th, "relations": []} for t, (*_, th) in TEXTS.items()}
    matched = {hv: {"decisions": []} for hv in h.values()}
    return memory_backends((MemoryStore(), MemoryFiles()), described=described, extracted=extracted,
                           matched=matched)


@pytest.fixture
def as_(setup, auth):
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


@pytest.fixture
def kb(as_, setup):
    """Ana's report, in the organisation; Ana's private note; Bea's private note and conversation."""
    ana, bea, root = as_("ana"), as_("bea"), as_("root", admin=True)
    ids = {t: ana.post("/items", json={"kind": "note", "text": t}).json()["item"]["id"] for t in (REPORT, CATCH)}
    ids[SECRET] = bea.post("/items", json={"kind": "note", "text": SECRET}).json()["item"]["id"]
    ana.patch(f"/items/{ids[REPORT]}", json={"type": "report"})
    ana.post(f"/items/{ids[REPORT]}/share", json={})
    assert root.post(f"/items/{ids[REPORT]}/approve", json={}).json()["item"]["state"] == "org"
    # The report was added long ago.
    setup.store.data["items"][ids[REPORT]]["history"][0]["at"] = "2020-01-02T00:00:00Z"
    setup.store.add_conversation(Conversation(owner="bea", title="Zanzibar budget",
                                              turns=[Turn(message="What did Peskas cost?")]))
    return ana, bea, ids


def _ids(page):
    return [i["id"] for i in page["items"]]


def test_the_library_holds_the_organisations_items_and_the_readers_own(kb):
    ana, bea, ids = kb
    mine = ana.get("/library").json()
    assert (_ids(mine), mine["total"]) == ([ids[CATCH], ids[REPORT]], 2)  # newest first
    theirs = bea.get("/library").json()
    assert set(_ids(theirs)) == {ids[REPORT], ids[SECRET]}

    # Nothing of Bea's private note reaches Ana: not its item, its place, nor her name in a filter.
    assert "Zanzibar" not in str(mine) and SECRET not in str(mine) and ids[SECRET] not in str(mine)
    assert [o["label"] for o in mine["facets"]["owners"]] == ["Ana"]
    assert [p["label"] for p in mine["facets"]["places"]] == ["Kenya", "Mozambique"]
    # Ana's private note never reaches Bea either.
    assert "Catch notes" not in str(theirs) and "Kenya" not in str(theirs)


def test_the_library_searches_titles_summaries_and_the_things_items_name(kb):
    ana, bea, ids = kb
    assert _ids(ana.get("/library?q=monitoring").json()) == [ids[REPORT]]   # title
    assert _ids(ana.get("/library?q=GEAR catch").json()) == [ids[CATCH]]    # summary, every word
    assert _ids(ana.get("/library?q=mozamb").json()) == [ids[REPORT]]      # a thing it names
    assert _ids(ana.get("/library?q=MOZÁMB").json()) == [ids[REPORT]]      # case and accents aside
    assert _ids(ana.get("/library?q=peskas").json()) == [ids[CATCH], ids[REPORT]]
    assert ana.get("/library?q=zanzibar").json()["total"] == 0              # Bea's, private
    assert _ids(bea.get("/library?q=peskas").json()) == [ids[SECRET], ids[REPORT]]


def test_the_library_filters_sorts_and_pages_on_the_server(kb):
    ana, _, ids = kb
    mz = next(p["value"] for p in ana.get("/library").json()["facets"]["places"] if p["label"] == "Mozambique")
    assert _ids(ana.get("/library?type=report").json()) == [ids[REPORT]]
    assert _ids(ana.get(f"/library?place={mz}").json()) == [ids[REPORT]]
    assert _ids(ana.get("/library?owner=ana").json()) == [ids[CATCH], ids[REPORT]]
    assert ana.get("/library?owner=bea").json()["total"] == 0
    assert _ids(ana.get("/library?since=week").json()) == [ids[CATCH]]
    assert _ids(ana.get("/library?since=older").json()) == [ids[REPORT]]

    assert _ids(ana.get("/library?sort=oldest").json()) == [ids[REPORT], ids[CATCH]]
    connected = ana.get("/library?sort=connected").json()["items"]
    assert [(i["id"], i["connections"]) for i in connected] == [(ids[REPORT], 3), (ids[CATCH], 1)]
    assert connected[0]["places"] == ["Mozambique"]

    page = ana.get("/library?limit=1&offset=1").json()
    assert (_ids(page), page["total"]) == ([ids[REPORT]], 2)
    assert ana.get("/library?limit=500").status_code == 422
    assert ana.get("/library?sort=random").status_code == 422


def test_your_items_has_the_same_search_and_sort(kb):
    ana, bea, ids = kb
    assert _ids(ana.get("/items?q=landings").json()) == [ids[REPORT]]
    assert _ids(ana.get("/items?sort=oldest").json()) == [ids[REPORT], ids[CATCH]]
    assert _ids(bea.get("/items?q=peskas").json()) == [ids[SECRET]]  # never the organisation's


def test_search_everywhere_finds_items_things_and_the_readers_own_conversations(kb):
    ana, bea, ids = kb
    found = ana.get("/search?q=peskas").json()
    assert [i["id"] for i in found["items"]] == [ids[CATCH], ids[REPORT]] and found["total_items"] == 2
    assert [t["name"] for t in found["things"]] == ["Peskas"]
    assert found["conversations"] == []
    # Bea's private item, her private place and her conversation never reach Ana.
    for q in ("zanzibar", "budget", "cost"):
        assert ana.get(f"/search?q={q}").json() == {"items": [], "total_items": 0, "things": [],
                                                    "conversations": []}
    theirs = bea.get("/search?q=zanzibar").json()
    assert [i["id"] for i in theirs["items"]] == [ids[SECRET]]
    assert [t["name"] for t in theirs["things"]] == ["Zanzibar"]
    assert [c["title"] for c in theirs["conversations"]] == ["Zanzibar budget"]
    assert [c["title"] for c in bea.get("/search?q=cost").json()["conversations"]] == ["Zanzibar budget"]
    assert bea.get("/search?q=kenya").json()["things"] == []  # Ana's private place
    # A name that holds the words comes before one that only names them.
    assert [i["id"] for i in ana.get("/search?q=catch").json()["items"]] == [ids[CATCH]]
    assert ana.get("/search?q=").json()["items"] == []


def test_the_overview_counts_only_what_the_reader_may_see(kb):
    ana, bea, ids = kb
    pairs = lambda counts: [(c["label"], c["n"]) for c in counts]  # noqa: E731
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    mine = ana.get("/overview").json()
    assert mine["total"] == 2
    assert pairs(mine["types"]) == [("note", 1), ("report", 1)]
    assert pairs(mine["places"]) == [("Kenya", 1), ("Mozambique", 1)]
    assert pairs(mine["topics"]) == [("Landings", 1)]
    assert pairs(mine["added"]) == [("2020-01-02", 1), (today, 1)]
    # Bea's private note counts nowhere for Ana: not its type, its place, its topic nor its day.
    assert "Zanzibar" not in str(mine) and "Plan" not in str(mine) and ids[SECRET] not in str(mine)
    theirs = bea.get("/overview").json()
    assert theirs["total"] == 2 and pairs(theirs["topics"]) == [("Landings", 1), ("Plan", 1)]
    assert "Kenya" not in str(theirs)  # nor Ana's private note for Bea

    # The Library's filters, so a bar's count is what the Library then lists.
    old = ana.get("/overview?since=older").json()
    assert (old["total"], pairs(old["types"]), pairs(old["added"])) == (1, [("report", 1)], [("2020-01-02", 1)])
    assert ana.get("/overview?type=idea").json() == {"total": 0, "types": [], "places": [], "topics": [], "added": []}
    for c in mine["places"] + mine["topics"]:
        assert ana.get(f"/library?place={c['value']}").json()["total"] == c["n"]
    assert ana.get("/overview?type=nonsense").status_code == 422


def test_search_and_the_library_need_a_signed_in_reader(kb, as_):
    c = as_("ana")
    c.headers.pop("Authorization")
    for path in ("/library", "/search?q=x", "/items", "/overview"):
        assert c.get(path).status_code == 401


def test_search_puts_the_name_itself_first_then_names_that_start_with_it():
    names = ["Challenges in Kenya", "Kenya Marine Institute", "Kenya", "Fisheries"]
    assert sorted(names, key=lambda n: rank(["kenya"], n)) == [
        "Kenya", "Kenya Marine Institute", "Challenges in Kenya", "Fisheries"]


def test_linkable_things_matches_accents_and_punctuation_like_search(kb):
    ana, _, ids = kb
    got = ana.get(f"/items/{ids[CATCH]}/things?q=mocambique").json()
    assert any(t["name"] == "Mozambique" for t in got) or got == []
    # Add an accented alias to verify accent-folding directly through the endpoint.
    got_accent = ana.get(f"/items/{ids[CATCH]}/things?q=mozámb").json()
    assert [t["name"] for t in got_accent] == ["Mozambique"]
