import json
from types import SimpleNamespace

import pytest

from wdb_process import process
from wdb_process.claude import JsonReply, LiveClaude, ReplayClaude
from wdb_process.extract import SCHEMA, SYSTEM, format_blind, quoted
from wdb_process.receive import content_hash
from wdb_process.duplicates import possible_duplicates
from wdb_process.things import connection_checks
from wdb_store import gate
from wdb_store.gate import Caller
from wdb_store.models import Link, Thing

MD = (b"# Peskas in Mozambique\n\nPeskas monitors small-scale fisheries in Mozambique. Catches of "
      b"Nile tilapia (Oreochromis niloticus) rose.\n\nThe data are stored in long format.")
PT = b"# Pesca em Mocambique\n\nA pesca de tilapia-do-Nilo em Mocambique e no lago Kariba cresceu."


def _desc(title):
    return {"type": "report", "title": title, "summary": "s", "authors": [], "date": "",
            "language": "en", "columns": []}


def _thing(category, name, quote, codes=(), aliases=()):
    return {"category": category, "name": name, "aliases": list(aliases), "codes": list(codes),
            "description": f"A {category}.", "quote": quote}


EXTRACT_MD = {
    "things": [
        _thing("project", "Peskas", "Peskas monitors small-scale fisheries"),
        _thing("place", "Mozambique", "in Mozambique", codes=["iso3166:mz"]),
        _thing("species", "Nile tilapia", "Nile tilapia (Oreochromis niloticus)",
               codes=["asfis:tln"], aliases=["Oreochromis niloticus"]),
        _thing("topic", "Long-format table", "stored in long format"),  # shape: refused
        _thing("species", "Octopus", "octopus catches doubled"),        # not in the text: dropped
    ],
    "relations": [
        {"subject": "Peskas", "relation": "operates in", "object": "Mozambique", "basis": "extracted",
         "quote": "Peskas monitors small-scale fisheries in Mozambique"},
        {"subject": "Peskas", "relation": "is similar to", "object": "Nile tilapia", "basis": "inferred",
         "quote": "Peskas"},                                            # similarity: refused
        {"subject": "Peskas", "relation": "stores", "object": "Long-format table", "basis": "extracted",
         "quote": "long format"},                                       # names a refused thing
    ],
}
EXTRACT_PT = {
    "things": [
        _thing("place", "Moçambique", "Mocambique", codes=["iso3166:MZ"]),
        _thing("species", "Tilápia-do-Nilo", "tilapia-do-Nilo"),
        _thing("place", "Lago Kariba", "lago Kariba"),
    ],
    "relations": [],
}


class Matcher:
    """Decides as told by name: ``same`` maps a mention's name to the candidate name it is."""

    def __init__(self, same=None, bogus=()):
        self.same, self.bogus, self.asked, self.offered = same or {}, set(bogus), [], []

    def __call__(self, model, content_hash, prompt):
        decisions = []
        for m in json.loads(prompt):
            self.asked.append(m["name"])
            self.offered += [c["name"] for c in m["candidates"]]
            pick = next((c["id"] for c in m["candidates"] if c["name"] == self.same.get(m["name"])), "")
            decisions.append({"mention": m["mention"], "same_as": "x" if m["name"] in self.bogus else pick})
        return {"decisions": decisions}, "claude-match"


class _StepClaude(ReplayClaude):
    """ReplayClaude whose ``match`` job delegates to a :class:`Matcher`."""

    def __init__(self, recorded, store, matcher):
        super().__init__(recorded, store=store)
        self._matcher = matcher

    def json(self, job, key, **sent):
        if job == "match":
            self.calls.append((job, key, sent))
            data, served = self._matcher("claude-match", key, sent["messages"][0]["content"])
            return JsonReply(data=data, model=served)
        return super().json(job, key, **sent)


@pytest.fixture
def run(store, files, add, embedder):
    """``run(owner, name, data, extraction, matcher) -> item``, processed end to end."""
    def run(owner, name, data, extraction, matcher=None, extracted=None):
        h = content_hash(data)
        ext = extracted if extracted is not None else {h: extraction}
        claude = _StepClaude({"describe": {h: _desc(name)}, "extract": ext}, store, matcher or Matcher())
        return process(store, files, add(owner, name, data).id, claude, embedder)
    return run


def _links(store, item):
    return [l for l in store.all_links() if l.item == item.id]


def _names(store):
    return {t.id: t.name for t in store.all_things()}


def test_an_item_gets_its_things_and_links_with_evidence_and_both_checks_hold(store, run):
    item = run("ana", "peskas.md", MD, EXTRACT_MD)
    assert item.state.value == "private"
    step = item.steps["things"]
    assert step["dropped"] == {"format_blind": 2, "unquoted": 1}

    things = {t.name: t for t in store.all_things()}
    assert set(things) == {"Peskas", "Mozambique", "Nile tilapia"}
    assert things["Mozambique"].codes == ["iso3166:MZ"] and things["Nile tilapia"].codes == ["asfis:TLN"]
    assert all(t.owners == ["ana"] and t.visibility == "private" for t in things.values())
    assert all(d["embedding"] for d in store.data["things"].values())

    names = _names(store)
    links = _links(store, item)
    assert sorted((names.get(l.subject, "item"), l.relation, names[l.object]) for l in links) == [
        ("Peskas", "operates in", "Mozambique"),
        ("item", "about", "Mozambique"), ("item", "about", "Nile tilapia"), ("item", "about", "Peskas")]
    assert all(l.basis == "extracted" and l.model == step["served_by"] and l.rule_version == 1
               and l.quote and l.passage and l.visibility == "private" for l in links)

    # Visibility follows the item through the gate; nobody else reads its things or links.
    assert store.links("bea", "both") == [] and store.things("bea", "both") == []
    gate.apply(store, item.id, "share", by=Caller("ana"))
    gate.apply(store, item.id, "approve", by=Caller("admin", admin=True))
    assert len(store.links("bea", "org")) == 4 and len(store.things("bea", "org")) == 3


def test_matching_on_arrival_by_code_then_by_claude_and_every_merge_is_logged(store, run):
    run("ana", "peskas.md", MD, EXTRACT_MD)
    matcher = Matcher(same={"Tilápia-do-Nilo": "Nile tilapia"})
    item = run("ana", "pesca.md", PT, EXTRACT_PT, matcher)

    things = {t.name: t for t in store.all_things()}
    assert set(things) == {"Peskas", "Mozambique", "Nile tilapia", "Lago Kariba"}  # Kariba is new
    assert things["Mozambique"].aliases == ["Moçambique"]
    assert things["Nile tilapia"].aliases == ["Oreochromis niloticus", "Tilápia-do-Nilo"]
    # Code matches never reach Claude; the rest see what the owner may read.
    assert matcher.asked == ["Tilápia-do-Nilo", "Lago Kariba"] and "Nile tilapia" in matcher.offered

    merges = {m.mention["name"]: m for m in store.merges(item.id)}
    assert set(merges) == {"Moçambique", "Tilápia-do-Nilo"}
    assert (merges["Moçambique"].method, merges["Moçambique"].model) == ("code", None)
    assert (merges["Tilápia-do-Nilo"].method, merges["Tilápia-do-Nilo"].model) == ("model", "claude-match")
    assert merges["Tilápia-do-Nilo"].thing == things["Nile tilapia"].id
    assert item.steps["things"]["matched_by"] == "claude-match"

    # Both items now meet on Mozambique and Nile tilapia.
    assert connection_checks(store) == {"shared_codes": 0, "things_connecting_items": 2, "shape_links": 0}


def _peskas(*names, aliases=()):
    """An extraction of projects named in "# Peskas\\n\\n<names, one sentence>"."""
    return {"things": [_thing("project", n, n, aliases=aliases) for n in names], "relations": []}


def test_a_name_the_owner_already_knows_as_a_things_name_or_alias_is_that_thing(store, run):
    # Live bug, 2026-12-19: three items each made their own "Peskas Kenya". A thing's known name now
    # settles it before Claude; a project known only by an alias goes to Claude, because a part held
    # its whole's name as one (live, 2026-12-24: "Peskas Mozambique" on the pipeline, T57).
    run("ana", "a.md", b"# Peskas\n\nPeskas Mozambique data pipeline.",
        _peskas("Peskas Mozambique data pipeline", aliases=["peskas-mz", "Peskas Mozambique"]))
    matcher = Matcher(same={"peskas-mz": "Peskas Mozambique data pipeline"})
    item = run("ana", "b.md", b"# Peskas\n\nPESKAS Mozambique data-pipeline, peskas-mz and Peskas Mozambique.",
               _peskas("PESKAS Mozambique data-pipeline", "peskas-mz", "Peskas Mozambique"), matcher)
    assert sorted(t.name for t in store.all_things()) == ["Peskas Mozambique", "Peskas Mozambique data pipeline"]
    assert matcher.asked == ["peskas-mz", "Peskas Mozambique"]
    assert sorted(m.method for m in store.merges(item.id)) == ["model", "name"]


def test_a_known_name_never_reaches_another_users_private_thing_nor_one_whose_codes_differ(store, run):
    run("bea", "a.md", b"# Peskas\n\nPeskas Kenya.", _peskas("Peskas Kenya"))
    run("ana", "b.md", b"# Peskas\n\nPeskas Kenya.", _peskas("Peskas Kenya"))
    assert sorted(t.owners[0] for t in store.all_things()) == ["ana", "bea"]

    georgia = {"things": [_thing("place", "Georgia", "Georgia", codes=["iso3166:GE"])], "relations": []}
    state = {"things": [_thing("place", "Georgia", "Georgia", codes=["iso3166:US"])], "relations": []}
    run("ana", "c.md", b"# Places\n\nGeorgia.", georgia)
    run("ana", "d.md", b"# Places\n\nGeorgia, again.", state)
    assert sum(t.name == "Georgia" for t in store.all_things()) == 2


def test_a_thing_a_concurrent_run_made_while_claude_decided_is_used_not_made_again(store, run, embedder):
    # Live bug, 2026-12-18: three items read at once each made their own "Peskas Kenya".
    class Concurrent(Matcher):
        def __call__(self, model, content_hash, prompt):
            store.add_things([Thing(rule_version=1, category="project", name="Peskas Kenya",
                                    owners=["ana"], embedding=[1.0, 0.0])])
            return super().__call__(model, content_hash, prompt)

    run("ana", "a.md", b"# Peskas\n\nPeskas Coasts.", _peskas("Peskas Coasts"))
    item = run("ana", "b.md", b"# Peskas\n\nPeskas Kenya.", _peskas("Peskas Kenya"), Concurrent())
    assert sorted(t.name for t in store.all_things()) == ["Peskas Coasts", "Peskas Kenya"]
    assert [m.method for m in store.merges(item.id)] == ["name"]


def test_things_the_same_readers_read_with_a_name_in_common_or_alike_are_possible_duplicates(store):
    def thing(name, category="project", visibility="org", owners=("ana",)):
        return Thing(rule_version=1, category=category, name=name, visibility=visibility, owners=list(owners))

    store.add_things([thing("Peskas Kenya"), thing("peskas.kenya"), thing("Water quality", "topic"),
                      thing("Water-quality monitoring", "topic"), thing("Peskas Kenya", "place"),
                      thing("Peskas Kenya", visibility="private", owners=["bea"])])

    def water_apart(texts, *, query):
        return [[1.0, 0.0] if "Water" in t else [0.0, 1.0] for t in texts]

    pairs = possible_duplicates(store, water_apart)["things"]
    # The place is paired with both projects by its name alone (T56); Bea's private one with none.
    assert sorted((p["a"].category, p["b"].category, p["name"]) for p in pairs) == [
        ("project", "place", "peskas kenya"), ("project", "place", "peskas kenya"),
        ("project", "project", "peskas kenya"), ("topic", "topic", None)]
    assert pairs[-1]["alike"] == 1.0


def test_items_sharing_most_of_their_wording_are_listed_as_possible_duplicates(store, run, embedder):
    text = " ".join(f"Catches at landing site {i} rose in month {i}." for i in range(40))
    none = {"things": [], "relations": []}
    v1 = run("ana", "v1.md", f"# Report\n\n{text}".encode(), none)
    v2 = run("ana", "v2.md", f"# Report v2\n\n{text} One more line.".encode(), none)
    run("ana", "other.md", b"# Other\n\nNutrition of small pelagic fish.", none)
    (pair,) = possible_duplicates(store, embedder)["items"]
    assert {pair["a"].id, pair["b"].id} == {v1.id, v2.id} and pair["text"] > 0.9
    gate.apply(store, v2.id, "delete", by=Caller("ana"))
    assert possible_duplicates(store, embedder)["items"] == []


def test_an_id_claude_was_not_offered_counts_as_new(store, run):
    run("ana", "peskas.md", MD, EXTRACT_MD)
    run("ana", "pesca.md", PT, EXTRACT_PT, Matcher(bogus={"Tilápia-do-Nilo"}))
    assert "Tilápia-do-Nilo" in {t.name for t in store.all_things()}


def test_another_users_private_things_are_never_candidates(store, run):
    bea = {"things": [_thing("project", "Kariba fishers", "Kariba fishers' cooperative")],
           "relations": []}
    run("bea", "bea.md", b"# Notes\n\nKariba fishers' cooperative met in May.", bea)
    matcher = Matcher(same={"Lago Kariba": "Kariba fishers"})
    run("ana", "pesca.md", PT, EXTRACT_PT, matcher)
    assert "Kariba fishers" not in matcher.offered
    assert {t.name for t in store.things("ana", "both")} == {"Moçambique", "Tilápia-do-Nilo", "Lago Kariba"}


def test_a_code_match_never_reaches_another_users_private_thing(store, run):
    run("bea", "peskas.md", MD, EXTRACT_MD)
    run("ana", "pesca.md", PT, EXTRACT_PT)
    mz = {t.owners[0]: t for t in store.all_things() if "iso3166:MZ" in t.codes}
    assert set(mz) == {"bea", "ana"} and mz["bea"].owners == ["bea"] and mz["ana"].owners == ["ana"]
    assert mz["bea"].aliases == []  # ana's name for it stays in ana's brain
    for scope in ("org", "mine", "both"):
        assert mz["bea"].id not in {t.id for t in store.things("ana", scope)}
        assert mz["ana"].id not in {t.id for t in store.things("bea", scope)}
    assert connection_checks(store)["shared_codes"] == 0  # no reader sees two


def test_a_private_items_names_reach_an_organisation_thing_only_once_it_is_approved(store, run):
    admin = Caller("admin", admin=True)
    bea = run("bea", "peskas.md", MD, EXTRACT_MD)
    gate.apply(store, bea.id, "share", by=Caller("bea"))
    gate.apply(store, bea.id, "approve", by=admin)

    ana = run("ana", "pesca.md", PT, EXTRACT_PT, Matcher(same={"Tilápia-do-Nilo": "Nile tilapia"}))

    def names_bea_reads():
        return {n for t in store.things("bea", "both") for n in (t.name, *t.aliases)}

    assert {"Moçambique", "Tilápia-do-Nilo"}.isdisjoint(names_bea_reads())
    merges = {m.mention["name"]: m for m in store.merges(ana.id)}
    assert (merges["Moçambique"].aliases, merges["Moçambique"].applied) == (["Moçambique"], False)
    assert merges["Tilápia-do-Nilo"].applied is False

    gate.apply(store, ana.id, "share", by=Caller("ana"))
    assert {"Moçambique", "Tilápia-do-Nilo"}.isdisjoint(names_bea_reads())  # pending is private
    gate.apply(store, ana.id, "approve", by=admin)
    assert {"Moçambique", "Tilápia-do-Nilo"} <= names_bea_reads()
    assert all(m.applied for m in store.merges(ana.id))


def test_things_run_once_per_content_rule_version_and_model_and_replace_their_links(store, files, add, embedder):
    h = content_hash(MD)
    claude = _StepClaude({"describe": {h: _desc("peskas.md")}, "extract": {h: EXTRACT_MD}},
                         store, Matcher({"Peskas": "Peskas"}))
    item = process(store, files, add("ana", "peskas.md", MD).id, claude, embedder)
    process(store, files, item.id, claude, embedder)
    assert sum(1 for j, _, _ in claude.calls if j == "extract") == 1

    store.set_setting("models", {"extract": "claude-sonnet-5-5"})
    again = process(store, files, item.id, claude, embedder)
    assert sum(1 for j, _, _ in claude.calls if j == "extract") == 2
    assert again.steps["things"]["model"] == "claude-sonnet-5-5"
    assert len(_links(store, item)) == 4 and len(store.all_things()) == 3  # matched to themselves


def test_an_item_whose_extraction_fails_fails_with_its_reason(run):
    item = run("ana", "peskas.md", MD, None, extracted={})
    assert item.state.value == "failed" and "nothing recorded" in item.history[-1].note


@pytest.mark.parametrize("relation, refused", [
    ("operates in", False), ("funds", False), ("records catches of", False),
    ("is similar to", True), ("is related to", True), ("has the same structure as", True),
    ("is stored in long format like", True), ("shares the CSV file type with", True),
])
def test_the_format_blind_rule_refuses_similarity_and_shape_relations(relation, refused):
    assert bool(format_blind(relation, relation=True)) is refused


@pytest.mark.parametrize("topic, refused", [
    ("Gillnet", False), ("Catch per trip", False), ("Iron content", False),
    ("Tidy data", True), ("Wide-format table", True), ("One row per catch item", True),
    ("Entity-attribute-value", True), ("UTF-8 encoding", True),
])
def test_the_format_blind_rule_refuses_shape_topics_and_keeps_grain_subjects(topic, refused):
    assert bool(format_blind(topic, relation=False)) is refused


@pytest.mark.parametrize("quote, found", [
    ("small-scale fisheries in Timor-Leste", True),   # PDF: line-break hyphen, en dash
    ("the \"Peskas\" system", True),                   # PDF: curly quotes
    ("fisheries in Timor", True),
    ("fisheries of Timor", False), ("", False),
])
def test_the_quote_check_ignores_what_pdf_text_does_to_words_but_not_the_words(quote, found):
    pdf = "Small-\nscale fish-\neries in Timor\u2013Leste use the \u201cPeskas\u201d system."
    assert quoted(quote, pdf) is found


def test_the_quote_check_ignores_markdown_emphasis():
    # A Markdown item's central subject was dropped, and its 23 relations with it, over "**".
    md = "- **Peskas** (formerly PeskAAS) runs on `KoboToolbox`."
    assert quoted("Peskas (formerly PeskAAS) runs on KoboToolbox", md)


def test_connection_checks_count_shared_codes_connections_and_shape_links(store):
    a, b = (gate.receive(o, content_hash=o) for o in ("ana", "bea"))
    for item in (a, b):
        store.add_item(item)
    mz1, mz2, tidy = (Thing(rule_version=1, category=c, name=n, codes=k) for c, n, k in (
        ("place", "Mozambique", ["iso3166:MZ"]), ("place", "Moçambique", ["iso3166:MZ"]),
        ("topic", "Tidy data", [])))
    store.add_things([mz1, mz2, tidy])
    about = dict(rule_version=1, relation="about", basis="extracted", model="m")
    store.add_links(a.id, [Link(subject=a.id, object=mz1.id, **about),
                           Link(subject=a.id, object=tidy.id, **about)])
    store.add_links(b.id, [Link(subject=b.id, object=mz1.id, **about),
                           Link(rule_version=1, subject=mz1.id, relation="same format as",
                                object=mz2.id, basis="inferred", model="m")])
    assert connection_checks(store) == {"shared_codes": 1, "things_connecting_items": 1,
                                        "shape_links": 2}


def test_the_live_extractor_asks_for_structured_output(store):
    sent = {}

    def create(**kw):
        sent.update(kw)
        return SimpleNamespace(stop_reason="end_turn", model="claude-opus-5-5",
                               content=[SimpleNamespace(type="text", text='{"things": [], "relations": []}')])

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    reply = LiveClaude(store, lambda job: client).json(
        "extract", "sha256:x", system=SYSTEM, messages=[{"role": "user", "content": "A note."}],
        schema=SCHEMA, max_tokens=16000, effort="medium", fallback=True)
    assert reply.data == {"things": [], "relations": []}
    assert sent["system"] == [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}]
    assert sent["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}


def test_a_datasets_grain_names_a_subject_extraction_may_connect_on(store, files, add):
    from wdb_process.describe import build_prompt
    from wdb_process.extract import check, prompt
    from wdb_process.read import read

    item = read(store, files, add("ana", "catch.csv", b"trip_id,species,catch_kg\n1,Tuna,3.5\n").id)
    store.update_item(item.id, {"grain": "one catch item of a fishing trip"})
    source = prompt(store.get_item(item.id), build_prompt(files, store.get_item(item.id)))
    assert "One row is: one catch item of a fishing trip" in source

    def topic(name, quote):
        return {"category": "topic", "name": name, "aliases": [], "codes": [], "description": "",
                "quote": quote}

    things, _, dropped = check({"things": [topic("Fishing trip", "one catch item of a fishing trip"),
                                           topic("Long-format catch table", "catch_kg")],
                                "relations": []}, source)
    assert [t["name"] for t in things] == ["Fishing trip"] and dropped["format_blind"] == 1


def test_a_relation_joins_the_things_it_names_not_their_neighbours():
    # Live, relations named things by position in a long list and Claude miscounted, so a link
    # joined the thing listed just before the one its quote names.
    from wdb_process.extract import check

    source = "Peskas reads two surveys: the catch survey and, from 2024, the market survey."
    found = {"things": [_thing("project", "Peskas", "Peskas reads two surveys"),
                        _thing("dataset", "Gear survey", "the gear survey"),        # not in the text: dropped
                        _thing("dataset", "Catch survey", "the catch survey"),
                        _thing("dataset", "Market survey", "the market survey")],
             "relations": [{"subject": "PESKAS", "relation": "reads", "object": "market  survey",
                            "basis": "extracted", "quote": "from 2024, the market survey"},
                           {"subject": "Peskas", "relation": "reads", "object": "Gear survey",  # dropped thing
                            "basis": "extracted", "quote": "Peskas reads two surveys"},
                           {"subject": "Peskas", "relation": "reads", "object": "Price survey",  # not listed
                            "basis": "extracted", "quote": "Peskas reads two surveys"}]}
    things, relations, dropped = check(found, source)
    assert [(things[r["subject"]]["name"], r["relation"], things[r["object"]]["name"]) for r in relations] == [
        ("Peskas", "reads", "Market survey")]
    assert dropped == {"format_blind": 0, "unquoted": 1}


def test_an_unchanged_item_is_read_again_only_when_forced(store, files, run, embedder):
    from wdb_process.things import things

    item = run("ana", "peskas.md", MD, EXTRACT_MD)
    again = _StepClaude({"extract": {item.content_hash: {**EXTRACT_MD, "relations": []}}}, store, Matcher())

    def relations():
        return [lk.relation for lk in _links(store, item) if lk.relation != "about"]

    things(store, files, item.id, again, embedder)
    assert relations() == ["operates in"] and again.calls == []
    things(store, files, item.id, again, embedder, force=True)
    assert relations() == []


def test_a_tool_an_item_only_uses_is_a_topic_not_a_project():
    # A project is work WorldFish or its partners run: a survey app or a data repository is not one,
    # so it never counts as an initiative a draft connects to (wdb_answer.idea).
    one = " ".join(SYSTEM.split())
    assert "project (initiatives, programmes and platforms that WorldFish or its partners run, and their parts" in one
    assert "a tool or service an item only uses, such as a survey app or a data repository" in one


def test_possible_duplicates_caches_thing_vectors_incrementally(store, files):
    from wdb_process.duplicates import possible_duplicates

    t1 = Thing(rule_version=1, category="project", name="Peskas Kenya", visibility="org", owners=["ana"])
    t2 = Thing(rule_version=1, category="project", name="peskas.kenya", visibility="org", owners=["ana"])
    store.add_things([t1, t2])
    embedded: list[list[str]] = []

    class CountingEmbedder:
        model = "test-embed"
        dimensions = 2

        def __call__(self, texts, *, query):
            embedded.append(list(texts))
            return [[1.0, 0.0] for _ in texts]

    emb = CountingEmbedder()
    first = possible_duplicates(store, emb, files=files)
    assert len(first["things"]) == 1 and len(embedded) == 1 and len(embedded[0]) == 2

    # Second run with no new things makes zero embedder calls.
    second = possible_duplicates(store, emb, files=files)
    assert len(second["things"]) == 1 and len(embedded) == 1

    # Adding one new thing embeds ONLY that new thing.
    t3 = Thing(rule_version=1, category="place", name="Mozambique", visibility="org", owners=["ana"])
    store.add_things([t3])
    possible_duplicates(store, emb, files=files)
    assert len(embedded) == 2 and len(embedded[1]) == 1 and "Mozambique" in embedded[1][0]


def test_ambiguous_homonyms_and_place_alias_matches_go_to_claude_instead_of_auto_merging(store, run):
    # Two different places share the name "Pemba" (Mozambique vs Zanzibar). A new Zanzibar mention
    # without a code must NOT silently auto-merge into Mozambique: Claude receives both candidates.
    store.add_things([
        Thing(id="mz-pemba", rule_version=1, category="place", name="Pemba",
              description="District in Cabo Delgado, Mozambique.", visibility="org", owners=["ana"]),
        Thing(id="tz-pemba", rule_version=1, category="place", name="Pemba Island", aliases=["Pemba"],
              description="Island of the Zanzibar archipelago.", visibility="org", owners=["ana"]),
    ])
    matcher = Matcher(same={"Pemba": "Pemba Island"})
    ext = {"things": [_thing("place", "Pemba", "Pemba")], "relations": []}
    item = run("ana", "zanzibar.md", b"# Zanzibar\n\nPemba fisheries survey.", ext, matcher)
    assert matcher.asked == ["Pemba"]
    assert {"Pemba", "Pemba Island"} <= set(matcher.offered)
    (merge,) = store.merges(item.id)
    assert merge.thing == "tz-pemba" and merge.method == "model"

    # A single place matched only via an alias (without a confirming code) also asks Claude,
    # and if Claude says "" (not the same), Step 3 does NOT override Claude and merge it anyway.
    store2_matcher = Matcher(same={})  # Claude rejects every candidate
    store.add_things([
        Thing(id="only-island", rule_version=1, category="place", name="Victoria Island", aliases=["Victoria"],
              description="Island in Lagos.", visibility="org", owners=["ana"]),
    ])
    ext2 = {"things": [_thing("place", "Victoria", "Victoria")], "relations": []}
    run("ana", "seychelles.md", b"# Seychelles\n\nVictoria port landings.", ext2, store2_matcher)
    assert store2_matcher.asked == ["Victoria"] and "Victoria Island" in store2_matcher.offered
    assert any(t.name == "Victoria" for t in store.all_things())


def test_part_of_is_written_one_way_and_holds_only_between_two_projects():
    # Architecture §4.4: "part of" is the one relation between things the code reads.
    from wdb_process.extract import PART_OF, check, part_of

    source = "Peskas Kenya is part of Peskas, in Kenya."
    found = {"things": [_thing("project", "Peskas", "Peskas"), _thing("project", "Peskas Kenya", "Peskas Kenya"),
                        _thing("place", "Kenya", "in Kenya")],
             "relations": [{"subject": "Peskas Kenya", "relation": "Is  Part Of", "object": "Peskas",
                            "basis": "extracted", "quote": "Peskas Kenya is part of Peskas"},
                           {"subject": "Peskas Kenya", "relation": "operates in", "object": "Kenya",
                            "basis": "extracted", "quote": "in Kenya"}]}
    _, relations, _ = check(found, source)
    assert [r["relation"] for r in relations] == [PART_OF, "operates in"]
    assert part_of(PART_OF, "project", "project")
    assert not part_of(PART_OF, "place", "place") and not part_of("includes", "project", "project")


def test_a_part_and_its_whole_one_item_states_are_never_one_thing(store, run):
    # Live, 2026-12-24: a whole held its part's name as an alias, so the part's mentions landed on it.
    run("ana", "a.md", b"# Peskas\n\nPeskas.", _peskas("Peskas", aliases=["Peskas Kenya"]))
    matcher = Matcher(same={"Peskas Kenya": "Peskas"})  # Claude takes the part for the whole
    ext = {"things": [_thing("project", "Peskas", "Peskas"), _thing("project", "Peskas Kenya", "Peskas Kenya")],
           "relations": [{"subject": "Peskas Kenya", "relation": "part of", "object": "Peskas",
                          "basis": "extracted", "quote": "Peskas Kenya is part of Peskas"}]}
    item = run("ana", "b.md", b"# Peskas\n\nPeskas Kenya is part of Peskas.", ext, matcher)
    assert matcher.asked == ["Peskas Kenya"]  # an alias alone never merges a project
    names = _names(store)
    assert sorted(names.values()) == ["Peskas", "Peskas Kenya"]
    assert [(names[lk.subject], lk.relation, names[lk.object]) for lk in _links(store, item)
            if lk.relation != "about"] == [("Peskas Kenya", "part of", "Peskas")]
    assert [m.mention["name"] for m in store.merges(item.id)] == ["Peskas"]
