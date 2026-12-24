"""Wholes and their parts in answering (T57, architecture §4.4), offline: a whole is read with its
parts at any depth, never upward, and two parts of one whole are not connected by it."""

import pytest

from wdb_answer import answer, connections
from wdb_answer.fixtures import DOC, memory_backends, memory_kb
from wdb_answer.idea import link_sections
from wdb_answer.passages import gate
from wdb_contract import UnansweredCode, Verdict
from wdb_store.models import Item, Link, Passage, State, Thing
from wdb_store.store import _doc

PIPE_DOC = "k" * 32
LINK = dict(rule_version=1, basis="extracted", model="m")


@pytest.fixture
def kb():
    """Peskas → Peskas Kenya → its data pipeline, and Peskas Zanzibar; the pipeline works in Kenya,
    reads Fish Tracks and is kept by Ines, and one item is about the pipeline alone."""
    store, files = memory_kb()
    store.add_things([
        Thing(id="ke", rule_version=1, category="project", name="Peskas Kenya", visibility="org"),
        Thing(id="pipe", rule_version=1, category="project", name="Peskas Kenya data pipeline", visibility="org"),
        Thing(id="zan", rule_version=1, category="project", name="Peskas Zanzibar", visibility="org"),
        Thing(id="tracks", rule_version=1, category="project", name="Fish Tracks", visibility="org"),
        Thing(id="ines", rule_version=1, category="person", name="Ines", visibility="org"),
        Thing(id="kilifi", rule_version=1, category="place", name="Kilifi", visibility="org")])
    store.add_links(DOC, [
        Link(id="l20", subject="ke", relation="part of", object="peskas", quote="q", **LINK),
        Link(id="l21", subject="pipe", relation="part of", object="ke", quote="q", **LINK),
        Link(id="l22", subject="zan", relation="part of", object="peskas", quote="q", **LINK),
        Link(id="l23", subject="pipe", relation="operates in", object="kenya", quote="q", **LINK),
        Link(id="l24", subject="pipe", relation="reads", object="tracks", quote="q", **LINK),
        Link(id="l25", subject="ines", relation="maintains", object="pipe", quote="q", **LINK),
        Link(id="l26", subject="kilifi", relation="part of", object="kenya", quote="q", **LINK)])
    store._insert("items", [_doc(Item(id=PIPE_DOC, owner="ana", state=State.ORG, visibility="org",
                                      title="Landings pipeline", kind="document"))])
    store.add_passages(PIPE_DOC, [Passage(id="p9", rule_version=1, text="It cleans landing surveys.",
                                          embedding=[1.0, 0.0])])
    store.add_links(PIPE_DOC, [Link(id="l27", subject=PIPE_DOC, relation="about", object="pipe", quote="q", **LINK)])
    return store, files


def _said(g, links):
    return {(g.names[lk.subject], lk.relation, g.names[lk.object]) for lk in links}


def test_a_whole_is_read_with_its_parts_at_any_depth_part_of_first_and_never_upward(kb):
    store, _ = kb
    g = connections.load(store, "ana", "org")
    links = connections.subgraph(g, ["peskas"])
    assert ("Peskas Kenya data pipeline", "operates in", "Kenya") in _said(g, links)
    assert all(g.is_part(lk) for lk in links[:3]) and not g.is_part(links[3])
    below = _said(g, connections.subgraph(g, ["pipe"]))
    assert ("Peskas Kenya data pipeline", "part of", "Peskas Kenya") in below
    assert ("Peskas Zanzibar", "part of", "Peskas") not in below  # a part does not read its whole's parts
    # "part of" between places is plain text, never followed.
    assert g.family(["kenya"]) == ["kenya"]


def test_a_loop_of_parts_ends():
    lk = dict(rule_version=1, basis="extracted", model="m", quote="q", item="x")
    g = connections.Graph([Link(id="1", subject="a", relation="part of", object="b", **lk),
                           Link(id="2", subject="b", relation="part of", object="a", **lk)],
                          {"a": "A", "b": "B"}, {}, {"a": "project", "b": "project"})
    assert g.family(["a"]) == ["a", "b"] and g.family(["a"], up=True) == ["a", "b"]


def test_a_part_joins_its_whole_to_what_the_part_is_linked_to(kb):
    store, _ = kb
    g = connections.load(store, "ana", "org")
    links = connections.subgraph(g, ["peskas", "kenya"])
    assert _said(g, links) == {("Peskas Kenya data pipeline", "operates in", "Kenya"),
                               ("Peskas Kenya data pipeline", "part of", "Peskas Kenya"),
                               ("Peskas Kenya", "part of", "Peskas")}
    assert connections.direct(g, ["peskas", "kenya"], links)
    # A whole and its own part meet on the link between them.
    assert connections.direct(g, ["peskas", "ke"], connections.subgraph(g, ["peskas", "ke"]))


def test_two_parts_of_one_whole_are_not_connected_by_it(kb):
    store, _ = kb
    q = "How are Peskas Kenya and Peskas Zanzibar related?"
    g = connections.load(store, "ana", "org")
    links = connections.subgraph(g, ["ke", "zan"])
    assert _said(g, links) == {("Peskas Kenya", "part of", "Peskas"), ("Peskas Zanzibar", "part of", "Peskas")}
    assert not connections.direct(g, ["ke", "zan"], links)
    reasoned = {q: {"answer": "They meet only through Peskas.", "connected": False, "cited_edges": [],
                    "inferred_flags": []}}
    ents = [{"as_written": n, "english": n, "code": "", "category": "project"} for n in ("Peskas Kenya", "Peskas Zanzibar")]
    ans = answer(q, "ana", "org", memory_backends(kb, routes={q: {"modes": ["A"], "entities": ents}}, reasoned=reasoned))
    assert ans.verdict is Verdict.VERIFIED_NEGATIVE
    assert [u.code for u in ans.unanswered] == [UnansweredCode.NOT_CONNECTED]
    assert "through Peskas" in ans.unanswered[0].detail


def test_mode_b_counts_an_item_about_a_part_as_about_its_whole(kb):
    store, _ = kb
    hits = [(store.item_passages(PIPE_DOC)[0], 0.9)]
    items = {PIPE_DOC: store.get_item(PIPE_DOC)}
    peskas, zan = store.things("ana", "org", thing_ids=["peskas", "zan"])
    assert gate(store, "ana", "org", hits, [peskas], [], items) is None
    assert gate(store, "ana", "org", hits, [zan], [], items)[0] is UnansweredCode.NO_COVERAGE


def test_the_opening_reads_a_named_thing_with_its_parts_and_lists_no_part_or_whole_as_another_initiative(kb):
    store, _ = kb

    def sections(thing_id):
        anchors = store.things("ana", "both", thing_ids=[thing_id])
        _, people, initiatives, _ = link_sections(store, "ana", anchors, [])
        return [c.text for c in people.claims], [c.text for c in initiatives.claims]

    # Ines keeps a part of Peskas; Fish Tracks is read by one. Peskas Kenya, Zanzibar and the
    # pipeline are Peskas's parts, and Peskas is Peskas Kenya's whole: none is another initiative.
    for named in ("peskas", "ke"):
        assert sections(named) == (["Ines maintains Peskas Kenya data pipeline"],
                                   ["Peskas Kenya data pipeline reads Fish Tracks"])


def test_many_items_stating_one_part_never_crowd_out_the_wholes_own_links():
    # Live rebuild, 2026-12-24: 150 copies of a few "part of" links filled Peskas's subgraph, so
    # its own links (the datasets it produces) were cut and two scorecard questions failed.
    lk = dict(rule_version=1, basis="extracted", model="m", quote="q")
    links = [Link(id=f"p{i}", subject="ke", relation="part of", object="peskas", item=f"i{i}", **lk)
             for i in range(connections.MAX_EDGES)]
    links.append(Link(id="own", subject="peskas", relation="produces", object="trips", item="i0", **lk))
    g = connections.Graph(links, {"peskas": "Peskas", "ke": "Peskas Kenya", "trips": "Trips"}, {},
                          {"peskas": "project", "ke": "project", "trips": "dataset"})
    assert [lk.id for lk in connections.subgraph(g, ["peskas"])][:2] == ["p0", "own"]


def test_a_things_own_name_outranks_another_things_alias(kb):
    # Live rebuild, 2026-12-24: "FASA" resolved to a part holding it as an alias, so a question about
    # FASA's funders read the part and found none; live, "Peskas Kenya" resolved to its pipeline.
    from wdb_answer.route import match

    store, _ = kb
    store.add_things([Thing(id="engine", rule_version=1, category="project", name="FASA engine", aliases=["FASA"],
                            visibility="org"),
                      Thing(id="fasa", rule_version=1, category="project", name="FASA", visibility="org")])
    routed = match(store, "ana", "org", [{"as_written": "FASA", "english": "FASA", "code": ""}], None, None)
    assert [t.id for t in routed.things] == ["fasa"]


def test_mode_a_reads_a_big_wholes_parts_past_the_connectors_cut(kb):
    # Live rebuild, 2026-12-24: Peskas's own links filled the 150-link cut, so a dataset its part
    # produces never reached the reasoner and "Which datasets are produced by Peskas?" lost one.
    store, _ = kb
    store.add_things([Thing(id=f"t{i}", rule_version=1, category="topic", name=f"Topic {i}", visibility="org")
                      for i in range(connections.MAX_EDGES)])
    store.add_links(DOC, [Link(id=f"o{i}", subject="peskas", relation="covers", object=f"t{i}", quote="q", **LINK)
                          for i in range(connections.MAX_EDGES)])
    g = connections.load(store, "ana", "org")
    part = ("Peskas Kenya data pipeline", "operates in", "Kenya")
    assert part not in _said(g, connections.subgraph(g, ["peskas"]))  # the connector's cut
    q = "What does Peskas cover?"
    ans = answer(q, "ana", "org", memory_backends(kb, routes={q: {"modes": ["A"], "entities": [
        {"as_written": "Peskas", "english": "Peskas", "code": "", "category": "project"}]}}))
    assert part in {(c.subject, c.relation, c.object) for cl in ans.claims for c in cl.citations}
