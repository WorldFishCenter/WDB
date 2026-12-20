"""Versioned duplicates cache: stores domain IDs only, hydrates live models, and self-heals
from legacy HTTP-shaped Atlas entries."""

from wdb_process.duplicates import CACHE_KEY, CACHE_SCHEMA, cached_duplicates, peek_counts
from wdb_store.models import Thing
from wdb_store.store import MemoryStore


class _SameEmbedder:
    model = "flat"
    dimensions = 2

    def __call__(self, texts, *, query=False):
        return [[1.0, 0.0] for _ in texts]


def test_duplicates_cache_persists_domain_ids_and_misses_on_legacy_schema():
    store = MemoryStore()
    store.add_things([
        Thing(id="t1", rule_version=1, category="place", name="Mozambique", visibility="org"),
        Thing(id="t2", rule_version=1, category="place", name="Moçambique", visibility="org"),
    ])
    # Legacy HTTP-shaped cache entry (no schema == 2) must be treated as a cache miss.
    store.set_cache(CACHE_KEY, {
        "store_version": store.store_version(),
        "rule_version": store.rule_version(),
        "things": [{"a": {"id": "t1", "name": "Mozambique"}, "b": {"id": "t2", "name": "Moçambique"}}],
        "items": [],
    })
    count, fresh, _ = peek_counts(store)
    assert (count, fresh) == (None, False)

    found = cached_duplicates(store, _SameEmbedder())
    assert len(found["things"]) == 1
    assert isinstance(found["things"][0]["a"], Thing)

    # Stored cache holds only domain IDs, never serialized HTTP objects.
    raw = store.get_cache(CACHE_KEY)
    assert raw["schema"] == CACHE_SCHEMA
    assert raw["things"][0]["a"] == "t1" and raw["things"][0]["b"] == "t2"

    # Subsequent reads hit the cache and hydrate live Thing instances.
    count, fresh, _ = peek_counts(store)
    assert (count, fresh) == (1, True)
    hydrated = cached_duplicates(store, _SameEmbedder())
    assert hydrated["things"][0]["a"].name == "Mozambique"
    assert hydrated["things"][0]["b"].name == "Moçambique"
