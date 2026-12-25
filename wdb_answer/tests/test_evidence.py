"""A mode's evidence (architecture §7), offline: what Mode A and Mode B may read, ideas left out, or
why they refuse. Answering and the Claude connector both read it."""

import pytest

from wdb_answer import connections, passages
from wdb_answer.fixtures import DOC, Flat, memory_kb
from wdb_contract import UnansweredCode as Code
from wdb_store.models import Item, Link, Passage, State, Thing
from wdb_store.store import _doc

IDEA = "e" * 32
LINK = dict(rule_version=1, basis="extracted", model="m")


@pytest.fixture
def kb():
    """The fixture's knowledge base, and an organisation idea saying Peskas could work in Kenya."""
    store, files = memory_kb()
    store._insert("items", [_doc(Item(id=IDEA, owner="ana", state=State.ORG, visibility="org",
                                      title="Peskas in Kenya?", kind="idea"))])
    store.add_passages(IDEA, [Passage(id="pi", rule_version=1, text="Peskas in Kenya.", embedding=[1.0, 0.0])])
    store.add_links(IDEA, [Link(id="li", subject="peskas", relation="could work in", object="kenya", quote="q", **LINK)])
    return store, files


def _a(store, *ids, **kw):
    return connections.evidence(store, "ana", "both", list(ids), **kw)


def test_mode_a_reads_no_idea_and_no_excluded_item(kb):
    store, _ = kb
    assert {lk.id for lk in _a(store, "peskas").links} == {"l1", "l2"}
    assert _a(store, "peskas", exclude=frozenset({DOC})).refused[0] is Code.NO_RELATIONSHIP


def test_mode_a_refuses_with_its_code_and_keeps_the_things_it_does_not_hold(kb):
    store, _ = kb
    nothing = _a(store, "nope")
    assert (nothing.refused[0], nothing.unknown) == (Code.NO_ENTITY_MATCH, ["nope"])
    assert _a(store, "kenya").refused[0] is Code.NO_RELATIONSHIP  # only the idea and Bob's note link it
    assert _a(store, "mz", "kenya").refused[0] is Code.NOT_CONNECTED
    found = _a(store, "peskas", "nope")
    assert (found.refused, found.anchors, found.unknown) == (None, ["peskas"], ["nope"])


def test_mode_a_reads_up_to_one_cap_about_one_thing_only(kb):
    store, _ = kb
    store.add_things([Thing(id=f"h{n}", rule_version=1, category="topic", name=f"Hub {n}", visibility="org")
                      for n in range(3)])
    store.add_links(DOC, [Link(id=f"l{e}{n}", subject=e, relation="uses", object=f"h{n}", quote="q", **LINK)
                          for n in range(3) for e in ("peskas", "mz")])
    assert len(_a(store, "peskas", one_cap=2).links) == 2
    assert len(_a(store, "peskas", "mz", one_cap=2).links) == 7  # between several: the paths, to MAX_EDGES


def test_things_that_meet_only_through_others_name_each_of_them_once(kb):
    store, _ = kb
    store.add_things([Thing(id="px", rule_version=1, category="project", name="Peskas", visibility="org")])
    store.add_links(DOC, [Link(id="l4", subject="kenya", relation="hosts", object="peskas", quote="q", **LINK),
                          Link(id="l5", subject="mz", relation="hosts", object="px", quote="q", **LINK),
                          Link(id="l6", subject="kenya", relation="hosts", object="px", quote="q", **LINK)])
    met = _a(store, "mz", "kenya")
    assert (met.refused, met.direct, met.via) == (None, False, ["Peskas"])
    assert connections.through(list("abcdef")) == "a, b, c, d, e and others"


def test_mode_b_reads_no_idea_and_refuses_with_its_code(kb):
    store, _ = kb

    def b(missing=(), score=0.9, exclude=frozenset()):
        flat = Flat(score)
        return passages.evidence(store, "ana", "both", "Where does Peskas record catch?", [], list(missing),
                                 flat, flat.rerank, exclude)

    assert [p.id for p, _ in b().hits] == ["p1"]
    assert b(exclude=frozenset({DOC})).refused[0] is Code.NO_PASSAGE
    assert b(score=0.5).refused[0] is Code.THIN_RETRIEVAL
    assert b([{"as_written": "Zanzibar", "english": "Zanzibar"}]).refused[0] is Code.NO_COVERAGE
