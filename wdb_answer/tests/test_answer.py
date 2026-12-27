"""Answering on the new store, offline: a small knowledge base in memory and recorded model answers."""

import pytest

from wdb_answer import answer, numbers
from wdb_answer.fixtures import DATA, DOC, QUOTE, memory_backends, memory_kb, parquet
from wdb_answer.numbers import QueryError, chart, run
from wdb_contract import Proposed, UnansweredCode, Verdict, render
from wdb_store.models import Item, Link, Passage, State
from wdb_store.store import _doc


@pytest.fixture
def kb():
    return memory_kb()


backends = memory_backends


def entity(name, english=None, code="", category="place"):
    return {"as_written": name, "english": english or name, "code": code, "category": category}


def test_a_portuguese_name_finds_its_thing_and_only_the_routed_modes_run(kb):
    q = "Que projetos operam em Moçambique?"
    ans = answer(q, "ana", "both", backends(kb, routes={q: {"modes": ["A"], "entities": [entity("Moçambique")]}}))
    assert [r.mode for r in ans.routes] == ["A"]
    assert "Mozambique" in ans.routes[0].reason
    # offline, the reasoner has no answer: the links are listed, each citing the item that states it
    assert ans.verdict is Verdict.GROUNDED
    assert {c.item for cl in ans.claims for c in cl.citations} == {DOC}
    assert {c.source_file for cl in ans.claims for c in cl.citations} == {"peskas.pdf"}
    # a listed link's text is its names joined: read-ui's statedLink shows it as the link
    assert all(cl.text == f"{c.subject} {c.relation} {c.object}" for cl in ans.claims for c in cl.citations)


def test_a_cited_link_passes_the_cite_check(kb):
    q = "Where does Peskas operate?"
    reasoned = {q: {"answer": "The knowledge base records Peskas operating in Mozambique.", "connected": True,
                    "cited_edges": [{"source": "Peskas", "relation": "operates in", "target": "n3",
                                     "confidence": "EXTRACTED"}], "inferred_flags": []}}
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["A"], "entities": [
        entity("Peskas", category="project")]}}, reasoned=reasoned))
    assert ans.path == "reasoning"
    (claim,) = ans.claims
    c = claim.citations[0]
    assert (c.subject, c.relation, c.object) == ("Peskas", "operates in", "Mozambique")


def test_a_fabricated_link_is_never_surfaced(kb):
    q = "Where does Peskas operate?"
    reasoned = {q: {"answer": "Peskas operates in Kenya.", "connected": True, "inferred_flags": [],
                    "cited_edges": [{"source": "n1", "relation": "operates in", "target": "n9",
                                     "confidence": "EXTRACTED"}]}}
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["A"], "entities": [
        entity("Peskas", category="project")]}}, reasoned=reasoned))
    assert "cite-check failed" in ans.path
    assert all("Kenya" not in c.text for c in ans.claims)


def test_no_path_is_a_verified_negative_and_another_users_links_do_not_count(kb):
    q = "How is Timor-Leste connected to Kenya?"
    ans = answer(q, "ana", "both", backends(kb, routes={q: {"modes": ["A"], "entities": [
        entity("Timor-Leste"), entity("Kenya")]}}))
    assert ans.verdict is Verdict.VERIFIED_NEGATIVE
    assert [u.code for u in ans.unanswered] == [UnansweredCode.NOT_CONNECTED]


def test_a_question_naming_nothing_held_is_refused_by_connections(kb):
    q = "What does Norway do?"
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["A"], "entities": [entity("Norway")]}},
                                           score=0.1))
    assert [u.code for u in ans.unanswered] == [UnansweredCode.NO_ENTITY_MATCH]


def _written(quote):
    return [{"text": "In short, ", "citations": []},
            {"text": "Peskas records catch in Mozambique.", "citations": [{"index": 0, "cited_text": quote}]}]


def test_a_passage_answer_cites_the_item_and_keeps_its_lead_in(kb):
    q = "How does Peskas record catch?"
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["B"], "entities": [
        entity("Peskas", category="project")]}}, written={q: _written(QUOTE)}))
    (claim,) = ans.claims
    assert claim.text == "In short, Peskas records catch in Mozambique."
    assert (claim.citations[0].item, claim.citations[0].location) == (DOC, "page 2")


def test_a_passage_answer_s_claims_are_whole_sentences_that_join_back_into_its_text(kb):
    # The Citations API cuts a cited span off its sentence's full stop and the break after it; the
    # claims keep both, so the reader shows one text, not a row per span with a lone ".".
    q = "How does Peskas record catch?"
    cite = [{"index": 0, "cited_text": QUOTE}]
    written = [{"text": "## Peskas\n\nPeskas records catch", "citations": cite},
               {"text": ".\n\n", "citations": []},
               {"text": "It does so in Mozambique.", "citations": cite}]
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["B"], "entities": []}}, written={q: written}))
    assert [c.text for c in ans.claims] == ["## Peskas\n\nPeskas records catch.", "\n\nIt does so in Mozambique."]
    assert "".join(c.text for c in ans.claims) == "".join(b["text"] for b in written)


def test_a_quote_not_in_its_passage_is_dropped(kb):
    q = "How does Peskas record catch?"
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["B"], "entities": []}},
                                           written={q: _written("Peskas records catch by satellite.")}))
    assert [u.code for u in ans.unanswered] == [UnansweredCode.NO_CITABLE_PASSAGE]


@pytest.mark.parametrize("entities,score,code", [
    ([], 0.1, UnansweredCode.THIN_RETRIEVAL),
    ([entity("Norway")], 0.9, UnansweredCode.NO_COVERAGE),        # named, held nowhere, in no passage
    ([entity("Kenya")], 0.9, UnansweredCode.NO_COVERAGE),         # held, but no passage's item is about it
])
def test_the_passage_gate_refuses(kb, entities, score, code):
    q = "What are the findings?"
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["B"], "entities": entities}},
                                           written={q: _written(QUOTE)}, score=score))
    assert [u.code for u in ans.unanswered] == [code]


def test_the_passage_gate_checks_item_title_and_summary_for_missing_entities(kb):
    store, _ = kb
    store.update_item(DOC, {"summary": "Small-scale fisheries monitoring across East Africa."})
    q = "How does Peskas support African stakeholders?"
    ans = answer(q, "ana", "org", backends(
        kb,
        routes={q: {"modes": ["B"], "entities": [
            entity("Peskas", category="project"),
            entity("africani", english="Africa", category="place"),
        ]}},
        written={q: _written(QUOTE)},
        score=0.9,
    ))
    assert ans.verdict is Verdict.GROUNDED


def plan(sql, **kw):
    return {"outcome": "query", "item": DATA, "sql": sql, "description": "Average catch per trip in Beira:",
            "assumptions": [], "reason": "", "candidates": []} | kw


def test_numbers_cite_the_query_and_its_rows(kb):
    q = "Average catch per trip in Beira?"
    sql = "SELECT COUNT(*) AS n, ROUND(AVG(catch_kg), 2) AS avg_catch_kg FROM t WHERE site = 'Beira'"
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["C"], "entities": []}}, plans={q: plan(sql)}))
    (claim,) = ans.claims
    assert claim.citations[0].result == [{"n": 2, "avg_catch_kg": 3.0}]
    assert claim.citations[0].item == DATA
    assert claim.citations[0].as_of == "2025-06"  # when the dataset is from, shown with the citation


def test_numbers_aggregate_at_the_datasets_grain_and_say_it(kb):
    store, _ = kb
    store.update_item(DATA, {"grain": "one landing at a site"})
    q = "Average catch per trip in Beira?"
    sql = "SELECT COUNT(*) AS n, ROUND(AVG(catch_kg), 2) AS avg_catch_kg FROM t WHERE site = 'Beira'"
    b = backends(kb, routes={q: {"modes": ["C"], "entities": []}}, plans={q: plan(sql)})
    ans = answer(q, "ana", "org", b)
    (sent,) = [s for job, _, s in b.claude.calls if job == "numbers"]
    assert "One row is: one landing at a site" in sent["system"][0]["text"]  # the catalog the writer reads
    assert ans.claims[0].citations[0].grain == "one landing at a site"
    assert "grain  : one row is one landing at a site" in render(ans)  # what the scorecard's judge reads


def test_a_charted_answer_makes_the_same_claude_calls_and_charts_the_cited_rows(kb):
    one, many = "Average catch in Beira?", "Average catch by site?"
    sqls = {one: "SELECT COUNT(*) AS n, ROUND(AVG(catch_kg), 2) AS avg_catch_kg FROM t WHERE site = 'Beira'",
            many: "SELECT site, COUNT(*) AS n, ROUND(AVG(catch_kg), 2) AS avg_catch_kg FROM t GROUP BY site"}
    calls = {}
    for q, sql in sqls.items():
        b = backends(kb, routes={q: {"modes": ["C"], "entities": []}}, plans={q: plan(sql)})
        calls[q] = (answer(q, "ana", "org", b), [job for job, _, _ in b.claude.calls])
    (plain, plain_jobs), (charted, charted_jobs) = calls[one], calls[many]
    assert plain.figures == [] and plain_jobs == charted_jobs == ["route", "numbers"]
    assert "avg_catch_kg = 3.0" in plain.claims[0].text and "=" not in charted.claims[0].text  # rows stay a table
    (fig,) = charted.figures
    cite = charted.claims[0].citations[0]
    assert fig.spec == {"kind": "bar", "x": "site", "y": "avg_catch_kg", "top": 10}
    assert (fig.query, fig.result) == (cite.sql, cite.result)  # the chart is the cited query and rows
    assert "FIGURE" in render(charted) and cite.sql.splitlines()[0] in render(charted).split("FIGURE")[1]


@pytest.mark.parametrize("rows,spec", [
    ([{"site": "Beira", "n": 2}, {"site": "Pemba", "n": 1}], {"kind": "bar", "x": "site", "y": "n", "top": 10}),
    ([{"year": 2021, "n": 4, "avg_kg": 2.5}, {"year": 2022, "n": 3, "avg_kg": 3.1}],
     {"kind": "line", "x": "year", "y": "avg_kg"}),
    ([{"landing_month": "2024-01", "total_kg": 9.0}, {"landing_month": "2024-02", "total_kg": 7.5}],
     {"kind": "line", "x": "landing_month", "y": "total_kg"}),
    ([{"county": "Lamu", "avg_kg": 72.0, "n_trips": 81, "n": 85}, {"county": "Kwale", "avg_kg": 31.9, "n_trips": 503, "n": 504}],
     {"kind": "bar", "x": "county", "y": "avg_kg", "top": 10}),                       # counts behind the value
    ([{"site": "Beira", "n_trips": 2, "n": 5}, {"site": "Pemba", "n_trips": 1, "n": 2}],
     {"kind": "bar", "x": "site", "y": "n_trips", "top": 10}),
    ([{"n": 3, "avg_kg": 2.5}], None),                                                   # one row
    ([{"site": "Beira", "avg_kg": 2.5, "max_kg": 4}, {"site": "Pemba", "avg_kg": 9, "max_kg": 9}],
     {"kind": "bar", "x": "site", "y": "avg_kg", "top": 10}),                         # two numbers: the first
    ([{"year": 2001, "n": 12, "total_catch_kg": 340.5, "avg_catch_per_trip_kg": 28.4},
      {"year": 2002, "n": 15, "total_catch_kg": 410.0, "avg_catch_per_trip_kg": 27.3}],
     {"kind": "line", "x": "year", "y": "total_catch_kg"}),
    ([{"site": "Beira", "gear": "net", "avg_kg": 2}, {"site": "Pemba", "gear": "line", "avg_kg": 9}], None),  # two categories
    ([{"site": "Beira", "year": 2021, "avg_kg": 2}, {"site": "Pemba", "year": 2021, "avg_kg": 9}], None),  # a series per site
    ([{"site": "Beira", "avg_kg": None}, {"site": "Pemba", "avg_kg": 9}], None),          # a missing number
])
def test_the_rows_shape_alone_decides_the_chart(rows, spec):
    fig = chart(rows, " SELECT 1 ")
    assert (fig.spec if fig else None) == spec
    assert fig is None or (fig.result is rows and fig.query == "SELECT 1")


@pytest.mark.parametrize("sql,code", [
    ("SELECT COUNT(*) AS n FROM t WHERE site = 'Quelimane'", UnansweredCode.EMPTY_RESULT),
    ("SELECT nope FROM t", UnansweredCode.EXECUTION_FAILED),
])
def test_numbers_refuse_rather_than_guess(kb, sql, code):
    q = "Average catch in Quelimane?"
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["C"], "entities": []}}, plans={q: plan(sql)}))
    assert [u.code for u in ans.unanswered] == [code]


@pytest.mark.parametrize("sql", ["DROP TABLE t", "SELECT 1; SELECT 2", "SELECT * FROM read_csv('/etc/hosts')"])
def test_only_one_select_over_the_dataset_runs(sql):
    with pytest.raises(QueryError):
        run(parquet(), sql)


def test_a_query_running_past_the_limit_is_stopped(monkeypatch):
    monkeypatch.setattr(numbers, "TIMEOUT", 0.2)
    with pytest.raises(QueryError, match="ran longer"):
        run(parquet(), "SELECT sum(a.range * b.range) FROM range(100000) a, range(100000) b")


def test_a_reasoned_no_with_no_direct_link_is_a_verified_negative(kb):
    store, _ = kb
    store.add_links(DOC, [Link(id="l4", subject="timor", relation="near", object="peskas", quote="q",
                               rule_version=1, basis="extracted", model="m")])
    q = "Is Timor-Leste connected to Mozambique?"
    reasoned = {q: {"answer": "Only through Peskas.", "connected": False, "cited_edges": [], "inferred_flags": []}}
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["A"], "entities": [
        entity("Timor-Leste"), entity("Mozambique")]}}, reasoned=reasoned))
    assert ans.verdict is Verdict.VERIFIED_NEGATIVE and ans.claims == []
    (u,) = ans.unanswered
    assert u.code is UnansweredCode.NOT_CONNECTED and "through Peskas" in u.detail


def test_a_passage_naming_the_thing_covers_it_without_a_link(kb):
    store, _ = kb
    store.replace_links(DOC, [])  # the extraction missed every link of the item
    q = "How does Peskas record catch?"
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["B"], "entities": [
        entity("Peskas", category="project")]}}, written={q: _written(QUOTE)}))
    assert ans.verdict is Verdict.GROUNDED


def _curated(id, subject, object, relation="works with"):
    return Link(id=id, subject=subject, relation=relation, object=object, note="Both teams told me so.",
                basis="curated", model="", author="ana", author_name="Ana", at="2026-12-18T10:00:00Z",
                rule_version=1)


def test_a_curated_link_is_cited_as_stated_with_who_added_it(kb):
    store, _ = kb
    store.put_curated_link(DOC, _curated("c1", "timor", "kenya"))
    q = "How is Timor-Leste connected to Kenya?"
    reasoned = {q: {"answer": "Timor-Leste works with Kenya.", "connected": True, "inferred_flags": [],
                    "cited_edges": [{"source": "n1", "relation": "works with", "target": "n2",
                                     "confidence": "EXTRACTED"}]}}
    ans = answer(q, "ana", "org", backends(kb, routes={q: {"modes": ["A"], "entities": [
        entity("Timor-Leste"), entity("Kenya")]}}, reasoned=reasoned))
    assert ans.path == "reasoning" and ans.verdict is Verdict.GROUNDED and not ans.negative
    (c,) = ans.claims[0].citations
    assert (c.item, c.confidence, c.subject, c.relation, c.object) == (DOC, "EXTRACTED", "Timor-Leste", "works with", "Kenya")
    assert c.note == "Curated by Ana, 2026-12-18: Both teams told me so."


def test_a_curated_link_on_a_private_item_never_reaches_another_user(kb):
    from wdb_answer.fixtures import BOBS
    from wdb_answer.idea import link_sections
    store, _ = kb
    store.put_curated_link(BOBS, _curated("c2", "peskas", "kenya"))
    q = "How is Peskas connected to Kenya?"
    route = {q: {"modes": ["A"], "entities": [entity("Peskas", category="project"), entity("Kenya")]}}
    for scope in ("org", "mine", "both"):
        ans = answer(q, "ana", scope, backends(kb, routes=route))
        cited = [c for cl in ans.claims for c in cl.citations]
        assert all(c.item != BOBS for c in cited), scope
        assert "Both teams" not in str(cited) + str(ans.associations), scope
    assert all(lk.id != "c2" for scope in ("org", "mine", "both") for lk in store.links("ana", scope))
    peskas, kenya = store.things_by_ids(["peskas", "kenya"])
    sections = link_sections(store, "ana", [peskas, kenya], [])
    assert "Both teams" not in str(sections)
    # Bob, its owner, has it: listed offline as a stated link.
    ans = answer(q, "bob", "both", backends(kb, routes=route))
    assert any(c.note.startswith("Curated by") for cl in ans.claims for c in cl.citations)


IDEA = "e" * 32
IDEA_QUOTE = "Peskas could record catch in Kenya too."


def test_an_idea_is_never_evidence_when_asked(kb):
    """Ask leaves ideas out as consulting does (architecture §7). Mode C reads only datasets."""
    store, _ = kb
    store._insert("items", [_doc(Item(id=IDEA, owner="ana", state=State.ORG, visibility="org",
                                      title="Peskas in Kenya?", kind="idea", text=IDEA_QUOTE))])
    store.add_passages(IDEA, [Passage(id="pi", rule_version=1, text=IDEA_QUOTE, embedding=[1.0, 0.0])])
    store.add_links(IDEA, [Link(id="li", subject="peskas", relation="operates in", object="kenya",
                                quote=IDEA_QUOTE, rule_version=1, basis="extracted", model="m")])
    q = "Where does Peskas operate, and how does it record catch?"
    b = backends(kb, routes={q: {"modes": ["A", "B"], "entities": [entity("Peskas", category="project")]}},
                 written={q: _written(QUOTE)})
    ans = answer(q, "ana", "both", b)
    (sent,) = [s for job, _, s in b.claude.calls if job == "passages"]
    offered = [r["content"][0] for r in sent["messages"][0]["content"] if r["type"] == "search_result"]
    assert {cl.mode for cl in ans.claims} == {"A", "B"}
    assert IDEA not in {c.item for cl in ans.claims for c in cl.citations}
    assert offered and all(IDEA_QUOTE not in d["text"] for d in offered)
    assert all("Kenya" not in (e["source"], e["target"]) for e in ans.associations)


def test_what_ideas_say_comes_apart_with_or_without_a_refusal_and_is_never_cited(kb):
    """Mode B's proposals search (architecture §7): an idea's passages beside the answer, never in it."""
    store, _ = kb
    store._insert("items", [_doc(Item(id=IDEA, owner="ana", state=State.ORG, visibility="org", kind="idea",
                                      title="Peskas in Kenya?", authors=["Carol"], date="2021-03")),
                            _doc(Item(id="f" * 32, owner="bob", state=State.PRIVATE, visibility="private",
                                      kind="idea", title="Bob's plan"))])
    store.add_passages(IDEA, [Passage(id="pi", rule_version=1, text=IDEA_QUOTE, location={"page": 3},
                                      embedding=[1.0, 0.0])])
    store.add_passages("f" * 32, [Passage(id="pf", rule_version=1, text="Bob's Peskas plan.", embedding=[1.0, 0.0])])
    q = "How does Peskas record catch?"

    def ask(entities=(), score=0.9):
        return answer(q, "ana", "both", backends(kb, routes={q: {"modes": ["B"], "entities": list(entities)}},
                                                 written={q: _written(QUOTE)}, score=score))

    ans = ask()
    assert ans.proposals == [Proposed(item=IDEA, title="Peskas in Kenya?", authors=("Carol",), date="2021-03",
                                      quote=IDEA_QUOTE, location="page 3", score=0.9)]  # Bob's private one: never
    assert {c.item for cl in ans.claims for c in cl.citations} == {DOC}
    assert IDEA_QUOTE not in render(ans)  # the judge grades the cited answer alone
    refused = ask([entity("Norway")])
    assert [u.code for u in refused.unanswered] == [UnansweredCode.NO_COVERAGE]
    assert refused.verdict is Verdict.UNGROUNDED and refused.proposals == ans.proposals  # beside it, never in it
    uncited = answer(q, "ana", "both", backends(kb, routes={q: {"modes": ["B"], "entities": []}}))
    assert [u.code for u in uncited.unanswered] == [UnansweredCode.NO_CITABLE_PASSAGE]
    assert uncited.proposals == ans.proposals


def test_a_result_past_the_row_cap_is_an_error_never_cut():
    assert len(run(parquet(), "SELECT * FROM range(50)")) == 50
    with pytest.raises(QueryError):
        run(parquet(), "SELECT * FROM range(51)")
