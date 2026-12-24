"""Making every thing again on a copy of the database (T57, architecture §4.4)."""

import pytest

from wdb_process.rebuild import carry, main
from wdb_store.models import Item, Link, Merge, Passage, State, Thing
from wdb_store.store import MemoryStore, _doc

LINK = dict(basis="extracted", model="m", quote="q")


def _kb():
    store = MemoryStore()
    store._insert("items", [_doc(Item(id="doc", owner="ana", state=State.ORG, visibility="org", steps={
        "passages": {"rule_version": 1, "content_hash": "h"}, "things": {"rule_version": 1}}))])
    store.add_things([Thing(id=i, rule_version=1, category="project", name=n, aliases=a, visibility="org")
                      for i, n, a in [("old-peskas", "Peskas", ["Peskas Kenya"]), ("old-coasts", "Peskas Coasts", []),
                                      ("old-x", "Gone", [])]])
    store.add_passages("doc", [Passage(id="p", rule_version=1, text="t")])
    store.add_links("doc", [Link(id="f", rule_version=1, subject="old-coasts", relation="part of", object="old-peskas", **LINK)])
    for id, s, o in [("c1", "old-coasts", "old-peskas"), ("c2", "old-x", "old-peskas")]:
        store.add_links("doc", [Link(id=id, rule_version=1, subject=s, relation="part of", object=o, basis="curated",
                                     model="", note="n", author="ana", at="2026-12-20")])
    store._insert("merges", [_doc(Merge(item="doc", thing="old-peskas", mention={}, method="name", rule_version=1, at="t"))])
    return store


def test_curated_links_follow_their_ends_names_to_the_new_things_and_the_rest_are_left():
    store = _kb()
    store.next_rule_version()
    # Read again: the whole no longer holds its part's name, and "Gone" is not found again.
    store.add_things([Thing(id="peskas", rule_version=2, category="project", name="Peskas", visibility="org"),
                      Thing(id="ke", rule_version=2, category="project", name="Peskas Kenya", visibility="org"),
                      Thing(id="coasts", rule_version=2, category="project", name="Peskas Coasts", visibility="org")])
    moved, left = carry(store)
    assert [(n.subject, n.object) for _, n in moved] == [("coasts", "peskas")] and [lk.id for lk in left] == ["c2"]
    assert {lk.id: lk.subject for lk in store.all_links()}["c1"] == "old-coasts"  # a dry run changes nothing
    carry(store, go=True)
    c1 = next(lk for lk in store.all_links() if lk.id == "c1")
    assert (c1.subject, c1.object, c1.basis, c1.note) == ("coasts", "peskas", "curated", "n")
    assert carry(store) == ([], left)  # carried once


def test_the_rebuild_never_runs_on_the_live_database(monkeypatch):
    monkeypatch.setenv("WDB_MONGODB_URI", "mongodb://localhost:1/wdb")

    class Live:
        collections = {"items": type("C", (), {"database": type("D", (), {"name": "wdb"})()})()}

    monkeypatch.setattr("wdb_store.store.MongoStore", lambda uri: Live())
    with pytest.raises(SystemExit, match="Never on the live database"):
        main(["start", "--go"])
