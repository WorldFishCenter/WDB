import pytest

from wdb_process.receive import content_hash, receive
from wdb_store import gate
from wdb_store.gate import Caller

DATA = b"# Notes\n\nSeaweed farming in a coastal village."
H = content_hash(DATA)


def test_new_file_is_an_item_in_processing(store):
    item, new = receive(store, "ana", name="notes.md", file_hash=H)
    assert new and item.content_hash == H and item.state.value == "processing"
    assert item.file == f"items/{item.id}/notes.md"
    assert store.get_item(item.id) == item


def test_the_same_file_again_returns_the_users_item(store):
    first, _ = receive(store, "ana", name="notes.md", file_hash=H)
    again, new = receive(store, "ana", name="copy.md", file_hash=H)
    assert not new and again.id == first.id


def test_an_organisation_item_is_a_duplicate_for_everyone(store):
    item, _ = receive(store, "ana", name="notes.md", file_hash=H)
    gate.apply(store, item.id, "ready", by=None)
    gate.apply(store, item.id, "share", by=Caller("ana"))
    gate.apply(store, item.id, "approve", by=Caller("admin", admin=True))
    found, new = receive(store, "ben", name="notes.md", file_hash=H)
    assert not new and found.id == item.id


def test_another_users_private_item_is_not_revealed(store):
    mine, _ = receive(store, "ana", name="notes.md", file_hash=H)
    gate.apply(store, mine.id, "ready", by=None)
    theirs, new = receive(store, "ben", name="notes.md", file_hash=H)
    assert new and theirs.id != mine.id and theirs.owner == "ben"


def test_a_text_is_hashed_from_its_words(store):
    item, new = receive(store, "ana", text="An idea: dry the catch on solar racks.")
    assert new and item.content_hash == content_hash(b"An idea: dry the catch on solar racks.")
    _, again = receive(store, "ana", text="An idea: dry the catch on solar racks.")
    assert not again


@pytest.mark.parametrize("kw", [{}, {"name": "a.md"}, {"name": "a.md", "text": "x", "file_hash": H},
                                {"name": "table.parquet", "file_hash": H}])
def test_bad_requests_are_refused(store, kw):
    with pytest.raises(ValueError):
        receive(store, "ana", **kw)
