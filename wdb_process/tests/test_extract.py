import pytest

from wdb_process.extract import PART_OF, curated_link, dataset_grain
from wdb_store.models import Item, Thing
from wdb_store.store import MemoryStore


def test_a_persons_connection_keeps_the_rules_of_a_link_wdb_finds():
    store = MemoryStore()
    store.add_things([Thing(id=i, rule_version=1, category=c, name=i)
                      for i, c in (("ke", "project"), ("peskas", "project"), ("kenya", "place"))])
    link = curated_link(store, "ke", " Is part of ", "peskas", " its Kenyan deployment ", author="ana",
                        author_name="Ana")
    assert (link.relation, link.note, link.basis, link.author_name) == (PART_OF, "its Kenyan deployment", "curated", "Ana")
    for subject, relation, obj, note in (("ke", "feeds", "peskas", " "),          # no note saying why
                                         ("ke", "feeds", "ke", "why"),            # one thing, not two
                                         ("ke", "similar to", "peskas", "why"),   # a similarity
                                         ("ke", "same format as", "peskas", "why"),  # a shape
                                         ("kenya", "part of", "peskas", "why")):  # a place is no part of a project
        with pytest.raises(ValueError):
            curated_link(store, subject, relation, obj, note, author="ana", author_name="Ana")


def test_a_grain_is_a_datasets_and_names_a_subject_never_a_shape():
    data, note = Item(owner="ana", table=[]), Item(owner="ana")
    assert dataset_grain(" one catch of a trip ", data) == "one catch of a trip"
    assert dataset_grain("  ", data) is None
    for text, item in (("one catch", note), ("one row per trip", data), ("wide format", data)):
        with pytest.raises(ValueError):
            dataset_grain(text, item)
