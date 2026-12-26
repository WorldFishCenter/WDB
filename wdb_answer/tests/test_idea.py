"""The link sections of a consultation's opening (T27), offline: three written ideas over the
in-memory knowledge base."""

import pytest

from wdb_answer.fixtures import BOBS, DATA, DOC, memory_backends, memory_kb
from wdb_answer.idea import QUESTIONS, link_sections, related_ideas
from wdb_answer.passages import search
from wdb_contract import UnansweredCode, Verdict
from wdb_store.models import Item, Link, Passage, State, Thing
from wdb_store.store import _doc

COVERED, BARE, OTHER = "i" * 32, "j" * 32, "o" * 32
LINK = dict(rule_version=1, basis="extracted", model="m")


def _idea(store, id, title, owner="ana", text="x"):
    store._insert("items", [_doc(Item(id=id, owner=owner, owner_name=owner.title(), state=State.PRIVATE,
                                      visibility="private", kind="idea", title=title, summary=title, text=text))])
    return store.get_item(id)


@pytest.fixture
def kb():
    store, files = memory_kb()
    store.add_things([
        Thing(id="wf", rule_version=1, category="organisation", name="WorldFish", visibility="org"),
        Thing(id="joana", rule_version=1, category="person", name="Joana", visibility="org"),
        Thing(id="seaweed", rule_version=1, category="species", name="Seaweed", owners=["ana"]),
        Thing(id="bobsfriend", rule_version=1, category="person", name="Bob's friend", owners=["bob"])])
    store.add_links(DOC, [Link(id="l5", subject=DOC, relation="about", object="joana", quote="Joana", **LINK),
                          Link(id="l6", subject="wf", relation="runs", object="peskas", quote="WorldFish runs", **LINK)])
    store.add_links(DATA, [Link(id="l7", subject=DATA, relation="about", object="mz", quote="Mozambique", **LINK),
                           Link(id="l10", subject=DATA, relation="about", object="joana", quote="Joana", **LINK)])
    # Bob's private note names a person about Mozambique: never in Ana's check.
    store.add_links(BOBS, [Link(id="l8", subject=BOBS, relation="about", object="mz", quote="q", **LINK),
                           Link(id="l9", subject=BOBS, relation="about", object="bobsfriend", quote="q", **LINK)])
    # Ana's ideas: one covered (Peskas, Mozambique, and seaweed, which nothing else mentions),
    # one naming nothing, and an older one about Mozambique, which is never evidence.
    for id, title, about in [(COVERED, "Seaweed with Peskas in Mozambique", ["peskas", "mz", "seaweed"]),
                             (BARE, "Ask fishers what they want", []),
                             (OTHER, "Count boats in Mozambique", ["mz", "joana"])]:
        _idea(store, id, title)
        store.add_passages(id, [Passage(id=f"p{id[0]}", rule_version=1, text=title, embedding=[1.0, 0.0])])
        store.add_links(id, [Link(id=f"{id[0]}{t}", subject=id, relation="about", object=t, quote=t, **LINK)
                             for t in about])
    return store, files


def _run(kb, idea_id, user="ana"):
    store, _ = kb
    named = [lk.object for lk in store.item_links(idea_id) if lk.relation == "about"]
    anchors = store.things(user, "both", thing_ids=named)
    return dict(zip(QUESTIONS, link_sections(store, user, anchors, [])))


def cited(section):
    return {c.item for cl in section.claims for c in cl.citations}


def test_a_covered_idea_gets_every_section_each_citing_its_items(kb):
    s = _run(kb, COVERED)
    (ds,) = s["datasets"].claims
    assert ds.text == "Mozambique catch covers Mozambique" and cited(s["datasets"]) == {DATA}
    # One stated link outranks being named alongside more of the idea's things in more items.
    people = [c.text for c in s["people"].claims]
    assert people == ["WorldFish runs Peskas", "Joana is named in 2 items about Mozambique, Peskas"]
    assert [(c.subject, c.relation, c.object) for c in s["people"].claims[0].citations] == [("WorldFish", "runs", "Peskas")]
    assert [(u.part, u.code) for u in s["gaps"].unanswered] == [("Seaweed", UnansweredCode.NO_COVERAGE)]


def test_no_idea_is_ever_evidence(kb):
    s = _run(kb, COVERED)
    assert all(not cited(sec) & {COVERED, OTHER} for sec in s.values())
    store, _ = kb
    b = memory_backends(kb)
    hits, _ = search(store, "ana", "both", "Mozambique", b.embedder, b.reranker,
                     exclude=frozenset({COVERED, BARE, OTHER}))
    assert hits and {p.item for p, _ in hits} == {DOC}


def test_another_users_private_items_never_reach_the_check(kb):
    s = _run(kb, COVERED)
    assert all(BOBS not in cited(sec) for sec in s.values())
    assert all("Bob" not in c.text for sec in s.values() for c in sec.claims)


def test_an_idea_naming_nothing_says_so_in_every_section(kb):
    s = _run(kb, BARE)
    assert [u.code for u in s["datasets"].unanswered] == [UnansweredCode.NO_ENTITY_MATCH]
    assert [u.code for u in s["people"].unanswered] == [UnansweredCode.NO_RELATIONSHIP]
    assert [u.code for u in s["gaps"].unanswered] == [UnansweredCode.NO_ENTITY_MATCH]
    assert all(sec.verdict is Verdict.UNGROUNDED for sec in s.values())


def test_a_place_with_no_dataset_is_stated(kb):
    store, _ = kb
    store.replace_links(DATA, [])
    s = _run(kb, COVERED)
    (u,) = s["datasets"].unanswered
    assert u.code is UnansweredCode.NO_RELATIONSHIP and "Mozambique" in u.detail


def _ideas(kb, idea_id, user="ana"):
    store, _ = kb
    named = [lk.object for lk in store.item_links(idea_id) if lk.relation == "about"]
    return related_ideas(store, user, store.things(user, "both", thing_ids=named), frozenset({idea_id}))


def test_the_readers_own_ideas_are_listed_and_marked_but_not_the_one_consulted(kb):
    assert [(i.item, i.by, i.shares, i.own) for i in _ideas(kb, COVERED)] == [(OTHER, "Ana", ("Mozambique",), True)]


def test_a_proposal_is_credited_to_its_authors_not_to_who_added_it(kb):
    store, _ = kb
    sent = "p" * 32
    store._insert("items", [_doc(Item(id=sent, owner="bob", owner_name="Bob", state=State.ORG, visibility="org",
                                      kind="idea", type="proposal", title="Peskas in Kenya", summary="x",
                                      authors=["Rui Costa", "Joana"]))])
    store.add_links(sent, [Link(id="pp", subject=sent, relation="about", object="peskas", quote="Peskas", **LINK)])
    assert {(i.title, i.by, i.own) for i in _ideas(kb, COVERED)} == {("Count boats in Mozambique", "Ana", True),
                                                                     ("Peskas in Kenya", "Rui Costa, Joana", False)}


def test_one_ranking_weighs_rare_shared_things_above_common_ones_and_cuts_nothing(kb):
    """Seventy-seven proposals from one person about Peskas and Mozambique, which most items name,
    push no one out: one idea about seaweed, which almost nothing names, ranks above them all (each
    shared thing counts 1/log(1 + the items naming it)); the reader's own is ranked with the rest,
    marked as hers; and every idea is listed."""
    store, _ = kb

    def add(id, owner, title, about):
        store._insert("items", [_doc(Item(id=id, owner=owner, owner_name=owner.title(), state=State.ORG,
                                          visibility="org", kind="idea", type="proposal", title=title, summary="x"))])
        store.add_links(id, [Link(id=f"{id}{t}", subject=id, relation="about", object=t, quote=t, **LINK)
                             for t in about])

    for n in range(77):
        add(f"{n:032x}", "bob", f"Bob's proposal {n:02d}", ("peskas", "mz"))
    add("s" * 32, "cara", "Farm seaweed", ("seaweed",))
    listed = _ideas(kb, COVERED)
    assert [i.title for i in listed] == ["Farm seaweed", *(f"Bob's proposal {n:02d}" for n in range(77)),
                                         "Count boats in Mozambique"]
    assert [i.own for i in listed] == [False] * 78 + [True]
