"""The map's data (T40): what a reader may see, through the one scope filter, offline."""

from wdb_answer.fixtures import BOBS, DOC, memory_backends, memory_kb


def test_the_map_holds_only_what_the_reader_may_see(make_client, auth):
    ana = make_client(memory_backends(memory_kb()))
    bob = make_client(memory_backends(memory_kb()))
    ana.headers.update(auth(user="ana"))
    bob.headers.update(auth(user="bob"))

    seen = ana.get("/graph").json()
    things = {t["id"]: t for t in seen["things"]}
    assert set(things) == {"peskas", "mz", "timor", "kenya"}
    assert "owners" not in things["peskas"] and "embedding" not in things["peskas"]
    # Items mention a thing through their "about" links and the links they state; "about" is no edge.
    assert things["peskas"]["items"] == [DOC] and things["mz"]["items"] == [DOC]
    assert [(l["subject"], l["relation"], l["object"], l["item"]) for l in seen["links"]] == [
        ("peskas", "operates in", "mz", DOC)]
    assert seen["items"] == {DOC: {"title": "Peskas overview", "kind": "document"}}
    # Bob's private link and note never reach Ana's map.
    assert things["timor"]["items"] == [] and BOBS not in str(seen)

    mine = bob.get("/graph").json()
    assert {(l["subject"], l["object"]) for l in mine["links"]} == {("peskas", "mz"), ("timor", "kenya")}
    assert mine["items"][BOBS] == {"title": "Bob's notes", "kind": "note"}


def test_the_map_needs_a_signed_in_reader(make_client):
    client = make_client(memory_backends(memory_kb()))
    client.headers.pop("Authorization")
    assert client.get("/graph").status_code == 401
