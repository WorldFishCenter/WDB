import json
import random

import pytest

from wdb_process import process
from wdb_process.claude import ReplayClaude
from wdb_process.passages import OVERLAP, SIZE, cut, passages
from wdb_process.receive import content_hash

MD = b"# Mangrove survey\n\nCover fell 4% a year.\n\n## Methods\n\nPlots were walked monthly."
CSV = b"site,catch_kg\nBeira,3.5\nPemba,1.0\n"
DOC = {"type": "report", "title": "Mangrove survey", "summary": "Mangrove cover in Inhambane.",
       "authors": [], "date": "", "language": "en", "columns": []}
TABLE = {"type": "dataset", "title": "Catch by site", "summary": "Catch weight at two sites.",
         "authors": [], "date": "", "language": "en",
         "columns": [{"name": "site", "meaning": "Landing site."},
                     {"name": "catch_kg", "meaning": "Catch weight in kg."}]}


class Recording:
    """Records what it was asked to embed."""

    def __init__(self, model="m1"):
        self.model, self.dimensions, self.seen = model, 2, []

    def __call__(self, texts, *, query):
        self.seen += texts
        return [[1.0, 0.0] for _ in texts]


@pytest.fixture
def replay(store):
    described = {content_hash(MD): DOC, content_hash(CSV): TABLE}
    empty = {h: {"things": [], "relations": []} for h in described}
    return ReplayClaude({"describe": described, "extract": empty}, store=store)


def test_cut_keeps_exact_overlapping_pieces_of_bounded_size():
    rng = random.Random(1)
    words = [rng.choice(["fish", "catch.", "Beira", "landing\n", "site\n\n", "x" * 30]) for _ in range(3000)]
    text = " ".join(words)
    pieces = cut(text)
    assert len(pieces) > 5
    assert all(len(p) <= SIZE and p in text for p in pieces)
    for a, b in zip(pieces, pieces[1:]):
        assert text.index(b) < text.index(a) + len(a)  # consecutive pieces overlap
        assert text.index(a) + len(a) - text.index(b) <= OVERLAP
    assert text.startswith(pieces[0]) and text.rstrip().endswith(pieces[-1])
    assert cut("short") == ["short"] and cut("   ") == []


def test_passages_keep_their_location_and_are_embedded_under_the_title(store, files, add, replay):
    embedder = Recording()
    item = process(store, files, add("ana", "survey.md", MD).id, replay, embedder)
    stored = sorted(store.data["passages"].values(), key=lambda d: d["text"])
    assert [(d["text"], d["location"]) for d in stored] == [
        ("Cover fell 4% a year.", {"section": "Mangrove survey"}),
        ("Plots were walked monthly.", {"section": "Methods"})]
    assert all(t.startswith("Mangrove survey\nMangrove cover in Inhambane.\n\n") for t in embedder.seen)
    assert item.steps["passages"]["model"] == "m1"


def test_a_table_is_found_by_its_columns(store, files, add, replay):
    process(store, files, add("ana", "catch.csv", CSV).id, replay, Recording())
    (doc,) = store.data["passages"].values()
    assert doc["text"] == ("site: Landing site. Values: Beira, Pemba.\n"
                           "catch_kg: Catch weight in kg. From 1 to 3.5.")


def test_passages_run_again_only_when_the_model_or_rules_change_and_replace_the_old(
        store, files, add, replay):
    item = add("ana", "survey.md", MD)
    first = Recording()
    process(store, files, item.id, replay, first)
    process(store, files, item.id, replay, first)
    assert len(first.seen) == 2 and len(store.data["passages"]) == 2

    process(store, files, item.id, replay, Recording(model="m2"))
    assert len(store.data["passages"]) == 2  # replaced, not added
    store.set_setting("rule_version", 2)
    process(store, files, item.id, replay, Recording(model="m2"))
    versions = sorted(d["rule_version"] for d in store.data["passages"].values())
    assert versions == [1, 1, 2, 2]  # the old version stays until a reprocess is published


def test_passages_need_the_describe_step_first(store, files, add):
    item = add("ana", "survey.md", MD)
    files.write(item.id, "text.json", json.dumps([{"text": "x", "location": {}}]).encode())
    with pytest.raises(RuntimeError):
        passages(store, files, item.id, Recording())


def test_reading_text_again_redoes_text_and_passages_and_keeps_the_description(store, files, add, replay):
    from wdb_process.reread import read_text_again

    item = add("ana", "survey.md", MD)
    process(store, files, item.id, replay, Recording())
    files.write(item.id, "text.json", json.dumps([{"text": "stale", "location": {}}]).encode())
    store.update_item(item.id, {"title": "Edited by Ana"})
    again = Recording()
    read_text_again(store, files, item.id, again)
    assert b"stale" not in files.read(item.id, "text.json")
    assert len(again.seen) == 2 and all(t.startswith("Edited by Ana\n") for t in again.seen)
    assert len(store.data["passages"]) == 2 and store.get_item(item.id).title == "Edited by Ana"
