import pytest

from wdb_store import gate
from wdb_store.files import MemoryFiles, object_path
from wdb_store.models import Passage, Thing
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
