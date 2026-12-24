import pytest

from wdb_store import gate
from wdb_store.gate import Caller
from wdb_store.files import MemoryFiles, object_path
from wdb_store.models import Link, Merge, Passage, Thing
from wdb_store.scope import scope_filter
from wdb_store.store import MongoStore

ID = "0" * 32


def test_reads_see_only_the_current_rule_version(store):
    item = gate.receive("u")
    store.add_item(item)
    store.add_passages(item.id, [Passage(rule_version=1, text="old"), Passage(rule_version=2, text="new")])
    gate.apply(store, item.id, "ready", by=None)

    assert [p.text for p in store.passages("u", "mine")] == ["old"]
    store.set_setting("rule_version", 2)
    assert [p.text for p in store.passages("u", "mine")] == ["new"]


def test_scoped_reads_leave_the_vectors_behind_and_the_store_keeps_them(store):
    store.add_things([Thing(id="t", rule_version=1, category="place", name="Kenya", owners=["u"],
                            embedding=[1.0, 0.0])])
    assert [(t.name, t.embedding) for t in store.things("u", "mine")] == [("Kenya", None)]
    assert [t.id for t in store.search_things("u", "mine", [1.0, 0.0], 1)] == ["t"]


def test_an_unknown_scope_is_refused():
    with pytest.raises(ValueError):
        scope_filter("u", "everyone")


@pytest.mark.parametrize("name", ["", ".", "..", "a/b", "../x", "a\\b", "a\0b"])
def test_a_file_name_cannot_leave_its_item_folder(name):
    with pytest.raises(ValueError):
        object_path(ID, name)


def test_an_item_id_must_be_one():
    with pytest.raises(ValueError):
        object_path("../items", "report.pdf")
    assert object_path(ID, "report 2024.pdf") == f"items/{ID}/report 2024.pdf"


def test_an_original_is_never_overwritten():
    files = MemoryFiles()
    url = files.upload_url(ID, "a.csv", content_type="text/csv", size=3)
    files.put(url, b"a,b")
    with pytest.raises(FileExistsError):
        files.put(url, b"x,y")
    assert files.read(ID, "a.csv") == b"a,b"


def _ready_item(store, owner, **kw):
    item = gate.receive(owner, **kw)
    store.add_item(item)
    gate.apply(store, item.id, "ready", by=None)
    return item


def test_a_kept_read_is_never_stale_nor_another_readers(store):
    item = _ready_item(store, "a")
    store.add_things([Thing(id="t", rule_version=1, category="place", name="Kenya", owners=["a"])])
    store.add_links(item.id, [Link(rule_version=1, subject=item.id, relation="about", object="t", basis="extracted", model="m")])
    assert [t.name for t in store.things("a", "both")] == ["Kenya"]
    assert store.things("b", "both") == []  # the same query for another reader is its own read
    assert store.named("a", "both") == {item.id: {item.id, "t"}} and store.named("b", "both") == {}

    store.add_things([Thing(id="u", rule_version=1, category="place", name="Malawi", owners=["a"])])
    store.add_links(item.id, [Link(rule_version=1, subject="t", relation="borders", object="u", basis="extracted", model="m")])
    assert sorted(t.name for t in store.things("a", "both")) == ["Kenya", "Malawi"]
    assert store.named("a", "both") == {item.id: {item.id, "t", "u"}}


def test_a_conversation_written_leaves_what_was_kept(store):
    from wdb_store.models import Conversation, Turn

    v = store._version()
    store.add_conversation(Conversation(owner="a", turns=[Turn(message="hi")]))
    assert store._version() == v


def test_a_list_reads_an_item_without_its_bulk_but_an_untitled_one_keeps_its_text(store):
    named = _ready_item(store, "a", text="a long note", kind="note")
    store.update_item(named.id, {"title": "A note", "table": [{"x": 1}]})
    bare = _ready_item(store, "a", text="untitled note", kind="note")
    got = {i.id: i for i in store.items("a", "both", brief=True)}
    assert (got[named.id].text, got[named.id].table) == (None, None)
    assert got[bare.id].text == "untitled note"
    assert store.items("a", "both")[0].text  # read in full otherwise
    assert {i.id for i in store.open_items("a", False, brief=True)} == {named.id, bare.id}


def test_the_conversation_list_reads_neither_drafts_nor_replies(store):
    from wdb_store.models import Conversation, Turn

    c = Conversation(owner="a", document="my draft", document_name="Draft",
                     turns=[Turn(message="hi", reply={"parts": ["long"]}, asked=[{"q": 1}])])
    store.add_conversation(c)
    listed, = store.conversations("a")
    assert (listed.document, listed.document_name) == ("", "Draft")
    assert (listed.turns[0].message, listed.turns[0].reply, listed.turns[0].asked) == ("hi", {}, [])
    assert store.conversation("a", c.id).turns[0].reply == {"parts": ["long"]}


# ---- Atlas Local only ----

def _atlas(store):
    if not isinstance(store, MongoStore):
        pytest.skip("Atlas enforces this, the in-memory store does not")


def test_two_organisation_things_cannot_share_a_standard_code(store):
    _atlas(store)
    from pymongo.errors import BulkWriteError

    def mz(**kw):
        return Thing(rule_version=1, category="place", name="Mozambique", codes=["iso3166:MZ"], **kw)

    # Two users' private brains may each hold one; the organisation's may not hold two.
    store.add_things([mz(owners=["a"]), mz(owners=["b"]), mz(visibility="org")])
    store.add_things([Thing(rule_version=1, category="place", name="no code", visibility="org"),
                      Thing(rule_version=1, category="place", name="also no code", visibility="org")])
    with pytest.raises(BulkWriteError):
        store.add_things([mz(visibility="org")])
    store.add_things([Thing(rule_version=2, category="place", name="Mozambique", codes=["iso3166:MZ"],
                            visibility="org")])


def test_index_setup_replaces_the_code_index_an_earlier_version_made(store):
    _atlas(store)
    from pymongo import ASCENDING
    from pymongo.operations import IndexModel

    things = store.collections["things"]
    things.drop_indexes()
    things.create_indexes([IndexModel([("rule_version", ASCENDING), ("codes", ASCENDING)], unique=True,
                                      partialFilterExpression={"codes.0": {"$exists": True}})])
    store.ensure_indexes()
    code_index = things.index_information()["rule_version_1_codes_1"]
    assert code_index["partialFilterExpression"]["visibility"] == "org"


def test_the_search_index_definitions_are_accepted(store):
    _atlas(store)
    store.ensure_search_indexes(dimensions=8)
    names = {i["name"] for c in ("passages", "things")
             for i in store.collections[c].list_search_indexes()}
    assert names == {"passages_vector", "passages_text", "things_vector"}


def _curated(subject, object, **kw):
    return Link(rule_version=1, subject=subject, relation="works with", object=object, note="why",
                basis="curated", model="", **kw)


def test_reprocessing_and_undoing_a_merge_keep_curated_links(store):
    item = gate.receive("u")
    store.add_item(item)
    a, b = (Thing(rule_version=1, category="place", name=n, owners=["u"]) for n in "ab")
    store.add_things([a, b])
    curated = _curated(a.id, b.id)
    store.put_curated_link(item.id, curated)
    store.replace_links(item.id, [Link(rule_version=1, subject=item.id, relation="about", object=a.id,
                                       basis="extracted", model="m")])
    assert {lk.basis for lk in store.item_links(item.id)} == {"curated", "extracted"}

    merge = Merge(item=item.id, thing=a.id, mention={}, method="model", rule_version=1, at="t",
                  aliases=[], codes=[])
    store._insert("merges", [merge.model_dump(mode="json")])
    new = Thing(rule_version=1, category="place", name="a'", owners=["u"])
    store.undo_merge(merge, new, "admin", "t")
    by_basis = {lk.basis: lk for lk in store.item_links(item.id)}
    assert by_basis["extracted"].object == new.id and by_basis["curated"].subject == a.id


def _twins(store, *owners, visibility="org"):
    """Two items, each about its own "Peskas Kenya"; the second also says it feeds the first's."""
    items, things = [], []
    for n, owner in enumerate(owners):
        item = gate.receive(owner)
        store.add_item(item)
        t = Thing(rule_version=1, category="project", name="Peskas Kenya", aliases=[f"pk{n}"],
                  codes=[f"x:{n}"], owners=[owner], visibility=visibility, embedding=[1.0, 0.0])
        store.add_things([t])
        links = [Link(rule_version=1, subject=item.id, relation="about", object=t.id, basis="extracted", model="m")]
        if things:
            links.append(Link(rule_version=1, subject=t.id, relation="feeds", object=things[0].id,
                              basis="extracted", model="m"))
        store.replace_links(item.id, links)
        items.append(item)
        things.append(t)
    return items, things


def _state(store):
    return {c: sorted(map(repr, store.data[c].values())) for c in ("things", "links", "removed_links")}


def test_an_admin_merges_two_things_and_undoing_it_puts_everything_back(store):
    (one, two), (keep, gone) = _twins(store, "u", "v")
    store._insert("merges", [Merge(item=two.id, thing=gone.id, mention={}, method="model", rule_version=1,
                                   at="t", aliases=[], codes=[]).model_dump(mode="json")])
    before = _state(store) if hasattr(store, "data") else None

    merge = store.merge_things(keep.id, gone.id, "admin")
    assert store.things_by_ids([gone.id]) == []
    kept, = store.things_by_ids([keep.id])
    assert (kept.aliases, kept.codes, sorted(kept.owners)) == (["pk0", "pk1"], ["x:0", "x:1"], ["u", "v"])
    assert {(lk.relation, lk.object) for lk in store.item_links(two.id)} == {("about", keep.id)}  # "feeds" set aside
    assert [m.thing for m in store.merges(two.id)] == [keep.id]
    assert [m.id for m in store.thing_merges()] == [merge.id] and merge.by == "admin"

    store.unmerge_things(store.get_merge(merge.id), "admin", "t2")
    if before is not None:
        assert _state(store) == before
    assert {lk.object for lk in store.item_links(two.id)} == {gone.id, keep.id}
    assert [m.thing for m in store.merges(two.id)] == [gone.id] and store.thing_merges() == []
    assert store.things_by_ids([keep.id])[0].aliases == ["pk0"]


def test_two_things_merge_only_when_the_same_readers_read_both(store):
    _, (ana, bea) = _twins(store, "ana", "bea", visibility="private")
    _, (org,) = _twins(store, "cy")
    for a, b in ((ana, bea), (ana, org), (org, ana)):
        with pytest.raises(ValueError):
            store.merge_things(a.id, b.id, "admin")
    _, (one, two) = _twins(store, "ana", "ana", visibility="private")
    store.merge_things(one.id, two.id, "admin")  # one owner's two
    with pytest.raises(LookupError):
        store.merge_things(one.id, two.id, "admin")


def test_only_things_nothing_names_are_dropped_and_never_while_an_item_is_read(store):
    (item,), (linked,) = _twins(store, "u")
    merged, aside, alone = (Thing(rule_version=1, category="topic", name=n, owners=["u"]) for n in "mal")
    store.add_things([merged, aside, alone])
    store._insert("merges", [Merge(item=item.id, thing=merged.id, mention={}, method="name", rule_version=1,
                                   at="t", aliases=[], codes=[]).model_dump(mode="json")])
    store._insert("removed_links", [Link(rule_version=1, subject=linked.id, relation="feeds", object=aside.id,
                                         basis="extracted", model="m").model_dump(mode="json")])
    assert [d["_id"] for d in store.unnamed_things()] == [alone.id]

    with pytest.raises(ValueError):  # the item is still being read
        store.drop_unnamed_things([alone.id])
    store._update("items", {"_id": item.id}, {"$set": {"state": "private"}})
    assert store.drop_unnamed_things([alone.id, linked.id]) == [alone.id]
    assert store.things_by_ids([alone.id]) == [] and len(store.things_by_ids([linked.id, merged.id, aside.id])) == 3


def test_putting_a_curated_link_again_replaces_it_and_only_curated_links_are_put(store):
    item = gate.receive("u")
    store.add_item(item)
    a, b = (Thing(rule_version=1, category="place", name=n, owners=["u"]) for n in "ab")
    store.add_things([a, b])
    curated = _curated(a.id, b.id)
    store.put_curated_link(item.id, curated)
    store.put_curated_link(item.id, curated.model_copy(update={"relation": "funds"}))
    assert [lk.relation for lk in store.item_links(item.id)] == ["funds"]
    with pytest.raises(ValueError):
        store.put_curated_link(item.id, curated.model_copy(update={"basis": "extracted"}))


def test_a_removed_link_comes_back_as_the_item_is_now_and_reading_again_drops_it(store):
    item = gate.receive("u")
    store.add_item(item)
    a = Thing(rule_version=1, category="place", name="Kenya", owners=["u"])
    store.add_things([a])
    found = Link(rule_version=1, subject=item.id, relation="about", object=a.id, basis="extracted", model="m")
    store.replace_links(item.id, [found])
    assert store.remove_link(item.id, found.id) and store.item_links(item.id) == []

    gate.apply(store, item.id, "ready", by=None)  # it became visible while the link was away
    assert store.restore_link(item.id, found.id) and not store.restore_link(item.id, found.id)
    (back,) = store.item_links(item.id)
    assert (back.id, back.quote, back.visibility) == (found.id, found.quote, "private")

    store.remove_link(item.id, found.id)
    store.replace_links(item.id, [])
    assert store.removed_link(item.id, found.id) is None


def test_erasing_a_deleted_item_leaves_no_orphans_and_a_shared_thing_stays(store):
    """The item, its passages, links and merges go, with the thing only it names; the thing another
    item names stays, without the names the erased item's merge gave it nor its owner as a reader."""
    shared = Thing(rule_version=1, category="place", name="Mozambique")
    own = Thing(rule_version=1, category="person", name="named only by the erased item")
    store.add_things([shared, own])

    def approved(owner, h, ends, merge=None):
        item = gate.receive(owner, share=True, content_hash=h)
        store.add_item(item)
        store.add_passages(item.id, [Passage(rule_version=1, text="words")])
        store.add_links(item.id, [Link(rule_version=1, subject=item.id, relation="about", object=t.id,
                                       basis="extracted", model="m") for t in ends])
        if merge:  # held back until the item is approved, then applied
            store.merge_thing(Merge(item=item.id, thing=shared.id, mention={"name": "Moçambique"},
                                    method="code", rule_version=1, at="t", **merge))
        gate.apply(store, item.id, "ready", by=None)
        gate.apply(store, item.id, "approve", by=Caller("admin", admin=True))
        return item

    keep = approved("user_b", "k", [shared])
    gone = approved("user_a", "g", [shared, own], merge={"aliases": ["Moçambique"], "codes": ["iso3166:MZ"]})
    (named,) = store.things_by_ids([shared.id])
    assert (named.aliases, named.codes, sorted(named.owners)) == (["Moçambique"], ["iso3166:MZ"], ["user_a", "user_b"])

    with pytest.raises(ValueError):
        store.erase_item(gone.id)  # only a deleted item
    gate.apply(store, gone.id, "delete", by=Caller("user_a"))
    store.erase_item(gone.id)

    assert store.get_item(gone.id) is None
    for coll in ("passages", "links", "removed_links", "merges"):
        assert store._find(coll, {"item": gone.id}) == [], coll
    assert store.things_by_ids([own.id]) == []
    (left,) = store.things_by_ids([shared.id])
    assert (left.aliases, left.codes, left.owners, left.visibility) == ([], [], ["user_b"], "org")
    assert [lk.object for lk in store.item_links(keep.id)] == [shared.id]
    assert [p.item for p in store.passages("user_b", "org")] == [keep.id]


def test_memo_is_isolated_per_store_instance():
    from wdb_store.store import MemoryStore

    a, b = MemoryStore(), MemoryStore()
    a.add_things([Thing(rule_version=1, category="place", name="Kenya", visibility="org", owners=["ana"])])
    b.add_things([Thing(rule_version=1, category="place", name="Mozambique", visibility="org", owners=["ana"])])
    assert [t.name for t in a.things("ana", "org")] == ["Kenya"]
    assert [t.name for t in b.things("ana", "org")] == ["Mozambique"]
    assert a._memo_store is not b._memo_store


def test_mongo_version_coalesces_reads_and_invalidates_on_write():
    from wdb_store.store import COLLECTIONS, MongoStore

    calls = {"find": 0, "inc": 0, "val": 7}

    class FakeSettings:
        def find_one(self, query):
            calls["find"] += 1
            return {"_id": "store_version", "value": calls["val"]}

        def update_one(self, query, update, upsert=False):
            calls["inc"] += 1
            calls["val"] += 1

        def replace_one(self, query, doc, upsert=False, session=None):
            pass

    fake_db = {c: FakeSettings() for c in COLLECTIONS}
    ms = MongoStore(db=fake_db, version_ttl=5.0)

    assert ms.store_version() == 7 and ms.store_version() == 7 and calls["find"] == 1
    ms.set_setting("rule_version", 2)
    assert ms.store_version() == 8 and calls["find"] == 2 and calls["inc"] == 1


def test_mongo_run_tx_uses_retryable_with_transaction_and_bumps_version_once():
    from wdb_store.store import COLLECTIONS, MongoStore

    events = {"with_tx": 0, "attempts": 0, "inc": 0}

    class FakeSession:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def with_transaction(self, fn):
            events["with_tx"] += 1
            # Simulate a transient WriteConflict retry before succeeding.
            for attempt in range(2):
                events["attempts"] += 1
                res = fn(self)
                if attempt == 1:
                    return res

    class FakeClient:
        def start_session(self): return FakeSession()

    class FakeColl:
        def update_one(self, *a, **kw): events["inc"] += 1

    fake_db = {c: FakeColl() for c in COLLECTIONS}
    ms = MongoStore(db=fake_db)
    ms.client = FakeClient()
    out = ms._run_tx(lambda s: ("ok", s is not None))

    assert out == ("ok", True)
    assert events == {"with_tx": 1, "attempts": 2, "inc": 1}


def test_gcs_download_url_reuses_valid_credentials():
    from types import SimpleNamespace

    from wdb_store.files import GcsFiles

    refreshes = 0

    class FakeCreds:
        service_account_email = "sa@example.iam.gserviceaccount.com"
        token = None
        valid = False

        def refresh(self, req):
            nonlocal refreshes
            refreshes += 1
            self.token = f"tok-{refreshes}"
            self.valid = True

    creds = FakeCreds()
    signed = []

    class FakeBlob:
        def generate_signed_url(self, **kw):
            signed.append(kw["access_token"])
            return "https://signed"

    fake_client = SimpleNamespace(bucket=lambda name: SimpleNamespace(blob=lambda path: FakeBlob()))
    gf = GcsFiles(client=fake_client, credentials_provider=lambda: creds)

    assert gf.download_url("a" * 32, "r.pdf", filename="r.pdf") == "https://signed"
    assert gf.download_url("a" * 32, "r.pdf", filename="r.pdf") == "https://signed"
    assert refreshes == 1 and signed == ["tok-1", "tok-1"]
    # Once expired, refreshes cleanly.
    creds.valid = False
    assert gf.download_url("a" * 32, "r.pdf", filename="r.pdf") == "https://signed"
    assert refreshes == 2 and signed[-1] == "tok-2"


def test_a_new_rule_version_keeps_passages_curated_links_and_step_records_and_drops_merges(store):
    # T57's rebuild (architecture §4.4): reading the items again then makes every thing afresh.
    item = gate.receive("u")
    store.add_item(item)
    store.add_passages(item.id, [Passage(rule_version=1, text="t")])
    whole, part = (Thing(rule_version=1, category="project", name=n, owners=["u"]) for n in ("Peskas", "Peskas Kenya"))
    store.add_things([whole, part])
    store.add_links(item.id, [
        Link(id="found", rule_version=1, subject=item.id, relation="about", object=whole.id, basis="extracted", model="m"),
        Link(id="mine", rule_version=1, subject=part.id, relation="part of", object=whole.id, basis="curated",
             model="", note="n", author="u", at="2026-12-20")])
    store._update("items", {"_id": item.id}, {"$set": {"steps": {"passages": {"rule_version": 1},
                                                                  "things": {"rule_version": 1}}}})
    store._insert("merges", [Merge(item=item.id, thing=whole.id, mention={}, method="name", rule_version=1,
                                   at="t", aliases=[], codes=[]).model_dump(mode="json")])
    with pytest.raises(ValueError):  # the item is still being read
        store.next_rule_version()
    gate.apply(store, item.id, "ready", by=None)

    assert store.next_rule_version() == 2 and store.rule_version() == 2
    assert store.all_things() == [] and [lk.id for lk in store.all_links()] == ["mine"]
    assert [p.text for p in store.all_passages()] == ["t"]
    steps = store.get_item(item.id).steps
    assert (steps["passages"]["rule_version"], steps["things"]["rule_version"]) == (2, 1)
    assert store.merges(item.id) == []
