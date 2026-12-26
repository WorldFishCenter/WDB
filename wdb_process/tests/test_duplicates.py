"""Versioned duplicates cache, filtering (disagreeing codes, homonym thresholds, LLM review)
and admin pair dismissal."""

import json

from wdb_process.claude import JsonReply
from wdb_process.duplicates import CACHE_KEY, CACHE_SCHEMA, cached_duplicates, peek_counts, possible_duplicates
from wdb_process.things import undo_merge
from wdb_store.models import Thing
from wdb_store.store import MemoryStore


class _SameEmbedder:
    model = "flat"
    dimensions = 2

    def __call__(self, texts, *, query=False):
        return [[1.0, 0.0] for _ in texts]


class _MappedEmbedder:
    model = "mapped"
    dimensions = 2

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.vectors = vectors
        self.calls = 0

    def __call__(self, texts, *, query=False):
        self.calls += 1
        return [next((v for k, v in self.vectors.items() if k in t), [1.0, 0.0]) for t in texts]


def test_duplicates_cache_persists_domain_ids_and_misses_on_legacy_schema():
    store = MemoryStore()
    store.add_things([
        Thing(id="t1", rule_version=1, category="place", name="Mozambique", visibility="org"),
        Thing(id="t2", rule_version=1, category="place", name="Moçambique", visibility="org"),
    ])
    # Legacy HTTP-shaped cache entry (no schema == CACHE_SCHEMA) must be treated as a cache miss.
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


def test_disagreeing_codes_and_low_similarity_alias_homonyms_are_excluded():
    store = MemoryStore()
    store.add_things([
        # Disagreeing codes: never a duplicate even with identical name.
        Thing(id="p1", rule_version=1, category="place", name="Pemba", codes=["iso3166:MZ"],
              description="District in Cabo Delgado, Mozambique.", visibility="org"),
        Thing(id="p2", rule_version=1, category="place", name="Pemba Island", aliases=["Pemba"],
              codes=["iso3166:TZ"], description="Island of the Zanzibar archipelago.", visibility="org"),
        # Without codes, alias-only homonym at 0.74 cosine (< 0.80) is also excluded.
        Thing(id="q1", rule_version=1, category="place", name="San Jose",
              description="City in Costa Rica.", visibility="org"),
        Thing(id="q2", rule_version=1, category="place", name="San Jose Island", aliases=["San Jose"],
              description="Island in California.", visibility="org"),
        # Sibling country deployment (0.85 cosine >= 0.80) IS kept for review.
        Thing(id="k1", rule_version=1, category="project", name="Peskas Kenya data pipeline",
              aliases=["Peskas Kenya"], description="Pipeline for Kenya.", visibility="org"),
        Thing(id="k2", rule_version=1, category="project", name="Peskas Kenya",
              description="Dashboard for Kenya.", visibility="org"),
    ])
    # cos([1,0], [0.74, 0.6726]) ≈ 0.74; cos([1,0], [0.85, 0.5268]) ≈ 0.85
    # Pemba pair has identical vectors (1.0) yet disagreeing codes, orthogonal to San Jose.
    emb = _MappedEmbedder({
        "Pemba": [0.0, 1.0],
        "San Jose Island": [0.74, 0.6726],
        "San Jose (place)": [1.0, 0.0],
        "Peskas Kenya data pipeline": [0.85, 0.5268],
        "Peskas Kenya (project)": [1.0, 0.0],
    })
    found = possible_duplicates(store, emb)
    assert [(p["a"].id, p["b"].id) for p in found["things"]] == [("k1", "k2")]


def test_llm_review_filters_false_positives_and_attaches_reason():
    store = MemoryStore()
    store.add_things([
        Thing(id="a1", rule_version=1, category="place", name="Pemba",
              description="District in Mozambique.", visibility="org"),
        Thing(id="a2", rule_version=1, category="place", name="Pemba",
              description="Island in Zanzibar.", visibility="org"),
        Thing(id="k1", rule_version=1, category="project", name="Peskas Kenya data pipeline",
              aliases=["Peskas Kenya"], description="Pipeline.", visibility="org"),
        Thing(id="k2", rule_version=1, category="project", name="Peskas Kenya",
              description="Dashboard.", visibility="org"),
    ])

    class _Reviewer:
        def __init__(self) -> None:
            self.calls = 0

        def json(self, job, key, **kw):
            assert job == "duplicates"
            self.calls += 1
            return JsonReply(data={"decisions": [
                {"pair": 0, "duplicate": False, "reason": "Different countries: Mozambique vs Zanzibar"},
                {"pair": 1, "duplicate": True, "reason": "Same country deployment (pipeline and dashboard)"},
            ]}, model="claude-sonnet-5-5")

    reviewer = _Reviewer()
    found = cached_duplicates(store, _SameEmbedder(), claude=reviewer)
    assert reviewer.calls == 1
    assert len(found["things"]) == 1
    assert {found["things"][0]["a"].id, found["things"][0]["b"].id} == {"k1", "k2"}
    assert found["things"][0]["reason"] == "Same country deployment (pipeline and dashboard)"

    # Cache hit reuses the stored reason without calling Claude again.
    again = cached_duplicates(store, _SameEmbedder(), claude=reviewer)
    assert reviewer.calls == 1 and again["things"][0]["reason"] == "Same country deployment (pipeline and dashboard)"


def test_dismissing_pair_hides_it_and_drops_count_without_recomputing_cache():
    store = MemoryStore()
    store.add_things([
        Thing(id="t1", rule_version=1, category="project", name="Peskas", visibility="org"),
        Thing(id="t2", rule_version=1, category="project", name="peskas", visibility="org"),
    ])
    emb = _MappedEmbedder({})
    assert len(cached_duplicates(store, emb)["things"]) == 1 and emb.calls == 1
    v_before = store.store_version()

    doc = store.dismiss_duplicate("thing", "t2", "t1", "admin")
    assert store.store_version() == v_before  # dismissing does not invalidate the cache
    assert peek_counts(store)[:2] == (0, True)
    assert cached_duplicates(store, emb)["things"] == [] and emb.calls == 1

    store.undismiss_duplicate(doc["_id"])
    assert peek_counts(store)[:2] == (1, True)
    assert len(cached_duplicates(store, emb)["things"]) == 1 and emb.calls == 1


def test_one_name_under_two_categories_is_reviewed_merges_into_the_kept_category_and_undoes():
    store = MemoryStore()
    store.add_things([
        Thing(id="c1", rule_version=1, category="project", name="Reef Census", visibility="org"),
        Thing(id="c2", rule_version=1, category="dataset", name="reef census", aliases=["Reef census table"],
              visibility="org"),
        # Alike in meaning but named otherwise: across categories only the same name is listed.
        Thing(id="c3", rule_version=1, category="topic", name="Reef census methods", visibility="org"),
    ])
    assert [{p["a"].id, p["b"].id} for p in possible_duplicates(store, _SameEmbedder())["things"]] == [{"c1", "c2"}]

    class _Review:  # a system and its dataset of one name are two things: the review drops such a pair
        def __init__(self, duplicate):
            self.duplicate = duplicate

        def json(self, job, key, **kw):
            (pair,) = json.loads(kw["messages"][0]["content"])
            assert {pair["a"]["category"], pair["b"]["category"]} == {"project", "dataset"}
            return JsonReply(data={"decisions": [{"pair": 0, "duplicate": self.duplicate, "reason": ""}]}, model="m")

    assert possible_duplicates(store, _SameEmbedder(), claude=_Review(False))["things"] == []
    assert len(possible_duplicates(store, _SameEmbedder(), claude=_Review(True))["things"]) == 1

    merge = store.merge_things("c1", "c2", "admin")
    kept, = store.things_by_ids(["c1"])
    assert (kept.category, kept.aliases) == ("project", ["Reef census table"])
    undo_merge(store, _SameEmbedder(), merge.id, "admin")
    back, = store.things_by_ids(["c2"])
    assert (back.category, back.name) == ("dataset", "reef census")
    assert store.things_by_ids(["c1"])[0].aliases == []


def test_a_part_and_its_whole_are_never_possible_duplicates():
    # T51's review kept a country deployment and its pipeline as one record (architecture §4.4).
    from wdb_store.models import Item, Link, State
    from wdb_store.store import _doc

    store = MemoryStore()
    store._insert("items", [_doc(Item(id="doc", owner="ana", state=State.ORG, visibility="org"))])
    store.add_things([
        Thing(id="ke", rule_version=1, category="project", name="Peskas Kenya", visibility="org"),
        Thing(id="pipe", rule_version=1, category="project", name="Peskas Kenya data pipeline",
              aliases=["Peskas Kenya"], visibility="org")])
    assert len(possible_duplicates(store, _SameEmbedder())["things"]) == 1
    store.add_links("doc", [Link(id="p", rule_version=1, subject="pipe", relation="part of", object="ke",
                                 quote="q", basis="extracted", model="m")])
    assert possible_duplicates(store, _SameEmbedder())["things"] == []
