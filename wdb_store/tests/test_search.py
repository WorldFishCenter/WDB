"""Passage search: keyword and meaning, fused; always inside the scope filter and the rule version."""

import pytest

from wdb_store import gate
from wdb_store.gate import Caller
from wdb_store.models import Link, Merge, Passage, Thing
from wdb_store.store import MongoStore, search_indexes

A, B = "user_a", "user_b"
ADMIN = Caller("admin_1", admin=True)
SCOPES = ("org", "mine", "both")


def _item(store, owner, texts, *, approve=False, rule_version=1, kind=None):
    item = gate.receive(owner, content_hash=owner + texts[0][0], kind=kind)
    store.add_item(item)
    store.add_passages(item.id, [Passage(rule_version=rule_version, text=t, embedding=v)
                                 for t, v in texts])
    gate.apply(store, item.id, "ready", by=None)
    if approve:
        gate.apply(store, item.id, "share", by=Caller(owner))
        gate.apply(store, item.id, "approve", by=ADMIN)
    return item


def _searchable(store):
    """Atlas indexes what is already stored when the search indexes are built."""
    if isinstance(store, MongoStore):
        store.ensure_search_indexes(3)
        store.wait_for_search()


def _texts(found):
    return [p.text for p in found]


def test_search_finds_by_meaning_and_by_keyword(store):
    _item(store, A, [("Tilapia grow fast in warm ponds", [1, 0, 0]),
                     ("Octopus closures raise catches", [0, 1, 0]),
                     ("Seaweed farming income", [0, 0, 1])])
    _searchable(store)
    by_meaning = store.search_passages(A, "mine", "zzz", [0.9, 0.1, 0], k=3)
    assert _texts(by_meaning)[0] == "Tilapia grow fast in warm ponds"
    assert by_meaning[0].embedding is None  # vectors stay in the store
    by_keyword = store.search_passages(A, "mine", "octopus", [0, 0, 1], k=3)
    assert "Octopus closures raise catches" in _texts(by_keyword)[:2]


def test_search_never_returns_another_users_private_passages(store):
    _item(store, A, [("private octopus notes", [1, 0, 0])])
    _item(store, "user_c", [("approved octopus report", [1, 0, 0])], approve=True)
    _searchable(store)
    for scope in SCOPES:
        assert _texts(store.search_passages(B, scope, "octopus", [1, 0, 0], k=10)) == (
            [] if scope == "mine" else ["approved octopus report"]), scope
    assert set(_texts(store.search_passages(A, "both", "octopus", [1, 0, 0], k=10))) == {
        "private octopus notes", "approved octopus report"}


def test_search_reads_only_the_current_rule_version(store):
    _item(store, A, [("old octopus cut", [1, 0, 0])], rule_version=1)
    _item(store, A, [("new octopus cut", [1, 0, 0])], rule_version=2)
    _searchable(store)
    assert _texts(store.search_passages(A, "mine", "octopus", [1, 0, 0], k=10)) == ["old octopus cut"]
    store.set_setting("rule_version", 2)
    assert _texts(store.search_passages(A, "mine", "octopus", [1, 0, 0], k=10)) == ["new octopus cut"]


def test_ideas_and_evidence_are_searched_apart_each_with_its_own_candidates(store):
    # The ideas' passages rank above the report's over every item, yet take none of its places.
    _item(store, A, [(f"octopus plan {n}", [1, 0, 0]) for n in range(3)], kind="idea")
    _item(store, A, [("octopus report", [0.6, 0.8, 0])], kind="document")
    _item(store, A, [("octopus catch table", [0.6, 0.8, 0])])  # read before describe gave it a kind
    _searchable(store)
    assert set(_texts(store.search_passages(A, "mine", "octopus", [1, 0, 0], k=2))) == {
        "octopus report", "octopus catch table"}
    ideas = _texts(store.search_passages(A, "mine", "octopus", [1, 0, 0], k=2, ideas=True))
    assert len(ideas) == 2 and all(t.startswith("octopus plan") for t in ideas)


def test_a_passage_keeps_its_items_kind_when_the_type_changes(store):
    item = _item(store, A, [("octopus proposal", [1, 0, 0])], kind="document")
    store.update_item(item.id, {"type": "proposal", "kind": "idea"})
    _searchable(store)
    assert store.search_passages(A, "mine", "octopus", [1, 0, 0], k=5) == []
    assert _texts(store.search_passages(A, "mine", "octopus", [1, 0, 0], k=5, ideas=True)) == ["octopus proposal"]


def test_passages_stored_before_they_carried_a_kind_are_given_their_items(store):
    item = _item(store, A, [("octopus proposal", [1, 0, 0])], kind="idea")
    old = {"_id": "old", "item": item.id, "owner": A, "visibility": "private", "rule_version": 1,
           "text": "octopus budget", "embedding": [1, 0, 0]}
    store._insert("passages", [old])
    assert store.stamp_passage_kinds() == 1  # items
    _searchable(store)
    assert set(_texts(store.search_passages(A, "mine", "octopus", [1, 0, 0], k=5, ideas=True))) == {
        "octopus proposal", "octopus budget"}


def test_both_passage_indexes_filter_on_kind():
    vector, keyword = search_indexes(3)["passages"]
    assert {"type": "filter", "path": "kind"} in vector.document["definition"]["fields"]
    assert keyword.document["definition"]["mappings"]["fields"]["kind"] == {"type": "token"}


def test_search_indexes_are_updated_in_place_never_added(store):
    if not isinstance(store, MongoStore):
        pytest.skip("Atlas Search only")
    store.ensure_search_indexes(3)
    store.ensure_search_indexes(3)  # again, as after a definition changes
    store.wait_for_search()
    assert sorted(i["name"] for c in store.collections.values() for i in c.list_search_indexes()) == [
        "passages_text", "passages_vector", "things_vector"]


def test_replacing_passages_leaves_other_rule_versions(store):
    item = _item(store, A, [("v1 text", [1, 0, 0])])
    store.set_setting("rule_version", 2)
    store.replace_passages(item.id, [Passage(rule_version=2, text="v2 first")])
    store.replace_passages(item.id, [Passage(rule_version=2, text="v2 second")])
    assert [p.text for p in store.passages(A, "mine")] == ["v2 second"]
    store.set_setting("rule_version", 1)
    assert [p.text for p in store.passages(A, "mine")] == ["v1 text"]


def _thing(name, vector, owners, visibility="private", codes=()):
    return Thing(rule_version=1, category="place", name=name, embedding=vector, owners=owners,
                 visibility=visibility, codes=list(codes))


def test_thing_candidates_come_from_what_the_user_may_read(store):
    mine, theirs, org = (_thing("Kariba", [1, 0, 0], [A]), _thing("Kariba lake", [1, 0, 0], [B]),
                         _thing("Lake Kariba", [0.9, 0.1, 0], [B], "org"))
    store.add_things([mine, theirs, org])
    _searchable(store)
    found = store.search_things(A, "both", [1, 0, 0], k=5)
    assert [t.name for t in found] == ["Kariba", "Lake Kariba"] and found[0].embedding is None
    assert [t.name for t in store.search_things(B, "mine", [1, 0, 0], k=5)] == ["Kariba lake", "Lake Kariba"]


def test_a_merge_adds_names_and_codes_once_and_is_logged(store):
    item = gate.receive(A)
    store.add_item(item)
    mz = _thing("Mozambique", [1, 0, 0], [A], codes=["iso3166:MZ"])
    store.add_things([mz])
    for _ in range(2):
        store.merge_thing(Merge(item=item.id, thing=mz.id, mention={"name": "Moçambique"}, method="code",
                                rule_version=1, at="t", aliases=["Moçambique"], codes=["gaul:170"]))
    (got,) = store.things_by_codes(A, ["gaul:170"])
    assert (got.aliases, got.codes) == (["Moçambique"], ["iso3166:MZ", "gaul:170"])
    assert len(store.merges(item.id)) == 2 and all(m.applied for m in store.merges(item.id))
    assert store.things_by_codes(B, ["gaul:170"]) == []


def test_replacing_links_keeps_one_set_per_rule_version(store):
    item = _item(store, A, [("text", [1, 0, 0])])
    t = _thing("Mozambique", [1, 0, 0], [A])
    store.add_things([t])
    for quote in ("first", "second"):
        store.replace_links(item.id, [Link(rule_version=1, subject=item.id, relation="about",
                                           object=t.id, quote=quote, basis="extracted", model="m")])
    assert [l.quote for l in store.links(A, "mine")] == ["second"]


def test_undoing_a_merge_takes_back_what_it_added_and_moves_the_items_links(store):
    item = gate.receive(A)
    store.add_item(item)
    mz = _thing("Mozambique", [1, 0, 0], [A], codes=["iso3166:MZ"])
    store.add_things([mz])
    store.add_links(item.id, [Link(rule_version=1, subject=item.id, relation="about", object=mz.id,
                                   basis="extracted", model="m")])
    store.merge_thing(Merge(item=item.id, thing=mz.id, mention={"name": "Mosambik"}, method="model",
                            rule_version=1, at="t", aliases=["Mosambik"], codes=["gaul:170"]))
    (merge,) = store.merges(item.id)
    own = _thing("Mosambik", [0, 1, 0], [A])

    store.undo_merge(merge, own, by="admin_1", at="t2")
    (old,) = store.things_by_ids([mz.id])
    assert (old.aliases, old.codes) == ([], ["iso3166:MZ"])
    assert [l.object for l in store.item_links(item.id)] == [own.id]
    assert store.merges(item.id) == [] and store.get_merge(merge.id).undone == {"by": "admin_1", "at": "t2"}
