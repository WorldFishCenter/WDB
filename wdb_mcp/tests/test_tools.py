"""The read tools in-process, offline: what each reader may see, ideas never as evidence, and the
honesty gates answering uses (refusals, the verified negative, the DuckDB sandbox)."""

import json

import anyio
import pytest
from mcp import Client

from wdb_answer import passages
from wdb_answer.fixtures import BOBS, DATA, DOC, TABLE, memory_backends, memory_kb, parquet
from wdb_mcp import server
from wdb_store.models import Item, Link, Passage, State, Thing
from wdb_store.store import _doc

BOBDATA, IDEA, BOBIDEA, PROPOSAL = "c" * 32, "e" * 32, "f" * 32, "0" * 32
LINK = dict(rule_version=1, basis="extracted", model="m")


@pytest.fixture
def kb():
    """The answering fixtures' knowledge base, plus Bob's private passage, thing, link and dataset,
    Carol's idea shared with the organisation, and the dataset's place."""
    store, files = memory_kb()
    store._insert("items", [_doc(Item(id=BOBDATA, owner="bob", state=State.PRIVATE, visibility="private",
                                      title="Bob's catch", kind="dataset", table=TABLE)),
                            _doc(Item(id=IDEA, owner="carol", state=State.ORG, visibility="org",
                                      title="Peskas everywhere", kind="idea", text="x", authors=["Carol"],
                                      date="2026-11"))])
    files.write(BOBDATA, "table.parquet", parquet())
    store.add_things([Thing(id="secret", rule_version=1, category="place", name="Secret Lagoon",
                            visibility="private", owners=["bob"])])
    store.add_passages(BOBS, [Passage(id="p2", rule_version=1, text="Peskas plans a pilot at Secret Lagoon.",
                                      embedding=[1.0, 0.0])])
    store.add_links(BOBS, [Link(id="l4", subject="secret", relation="near", object="mz", quote="q", **LINK)])
    store.add_passages(IDEA, [Passage(id="p3", rule_version=1, text="Peskas should cover Kenya.",
                                      embedding=[1.0, 0.0])])
    store.add_links(IDEA, [Link(id="l5", subject="peskas", relation="could expand to", object="kenya",
                                quote="Peskas should cover Kenya.", **LINK)])
    store.add_links(DATA, [Link(id="l6", subject=DATA, relation="about", object="mz", quote="Beira", **LINK)])
    for d in store.data["items"].values():  # when each was added, as the Library sorts and filters them
        d["history"] = [{"state": d["state"], "at": "2026-12-01T00:00:00+00:00", "actor": d["owner"]}]
    return store, files


def ask(kb, user, tool, score=0.9, **args):
    """``tool``'s result for ``user``: its structured content, or the error's text."""
    async def go():
        async with Client(server.build(memory_backends(kb, score=score), caller=lambda: user)) as c:
            return await c.call_tool(tool, args)
    r = anyio.run(go)
    return r.content[0].text if r.is_error else r.structured_content


def items(result, key):
    return {x["item_id"] for x in result.get(key, [])}


def test_another_users_private_material_never_reaches_a_tool(kb):
    q = "Peskas pilot"
    assert ask(kb, "ana", "wdb_resolve_entities", entities=[{"as_written": "Secret Lagoon"}])[
        "missing_entities"] == ["Secret Lagoon"]
    assert ask(kb, "ana", "wdb_query_connections", thing_ids=["secret"])["code"] == "NO_ENTITY_MATCH"
    assert BOBS not in items(ask(kb, "ana", "wdb_query_connections", thing_ids=["mz"]), "edges")
    assert BOBS not in items(ask(kb, "ana", "wdb_search_passages", question=q), "passages")
    assert BOBDATA not in items(ask(kb, "ana", "wdb_list_datasets"), "datasets")
    assert "No dataset" in ask(kb, "ana", "wdb_query_dataset", item_id=BOBDATA, sql="SELECT COUNT(*) AS n FROM t")
    assert ask(kb, "ana", "wdb_get_item", item_id=BOBS).endswith(": No such item.")
    draft = dict(text="A pilot at Secret Lagoon.", entities=[{"as_written": "Secret Lagoon"}])
    seen = lambda r: {t["id"] for t in r["named_things"] + r["near_things"]}  # noqa: E731
    assert "secret" not in seen(ask(kb, "ana", "wdb_check_draft_context", **draft))
    # Bob reads his own
    assert BOBS in items(ask(kb, "bob", "wdb_search_passages", question=q, scope="mine"), "passages")
    assert BOBS in items(ask(kb, "bob", "wdb_query_connections", thing_ids=["secret"]), "edges")
    assert ask(kb, "bob", "wdb_get_item", item_id=BOBS)["visibility"] == "private"
    assert "secret" in seen(ask(kb, "bob", "wdb_check_draft_context", **draft))


def test_ideas_are_never_evidence(kb):
    assert IDEA not in items(ask(kb, "ana", "wdb_search_passages", question="Peskas Kenya"), "passages")
    assert IDEA not in items(ask(kb, "ana", "wdb_query_connections", thing_ids=["peskas"]), "edges")
    # opened by id, it says what it is
    assert "not evidence" in ask(kb, "ana", "wdb_get_item", item_id=IDEA)["notice"]


def test_a_search_gives_what_ideas_and_proposals_say_apart_marked_not_checked(kb):
    r = ask(kb, "ana", "wdb_search_passages", question="Peskas Kenya")
    assert IDEA not in items(r, "passages")                           # still never evidence
    (p,) = r["proposals"]
    assert (p["item_id"], p["text"], p["authors"], p["date"]) == (IDEA, "Peskas should cover Kenya.", ["Carol"], "2026-11")
    assert p["url"].endswith(f"/items/{IDEA}") and p["mark"] == "proposed or claimed, not checked"
    # a refusal stands, with what proposals say beside it; below the floor they say nothing
    r = ask(kb, "ana", "wdb_search_passages", question="Peskas Kenya", entities=[{"as_written": "Atlantis"}])
    assert r["code"] == "NO_COVERAGE" and "passages" not in r and items(r, "proposals") == {IDEA}
    assert ask(kb, "ana", "wdb_search_passages", score=0.5, question="Peskas Kenya")["proposals"] == []


def test_evidence_and_proposals_each_get_their_own_candidates(kb, monkeypatch):
    # One candidate per search: proposals never take the documents' place, nor documents theirs.
    monkeypatch.setattr(passages, "CANDIDATES", 1)
    r = ask(kb, "ana", "wdb_search_passages", question="Peskas Kenya")
    assert (items(r, "passages"), items(r, "proposals")) == ({DOC}, {IDEA})


def test_a_search_gives_only_the_ideas_the_reader_may_read(kb):
    store, _ = kb
    store._insert("items", [_doc(Item(id=BOBIDEA, owner="bob", state=State.PRIVATE, visibility="private",
                                      title="Bob's plan", kind="idea", text="y"))])
    store.add_passages(BOBIDEA, [Passage(id="p4", rule_version=1, text="Peskas should cover Kenya soon.",
                                         embedding=[1.0, 0.0])])
    assert items(ask(kb, "ana", "wdb_search_passages", question="Peskas Kenya"), "proposals") == {IDEA}
    assert BOBIDEA in items(ask(kb, "bob", "wdb_search_passages", question="Peskas Kenya"), "proposals")


def test_an_idea_or_proposal_opens_with_its_text(kb, monkeypatch):
    store, files = kb
    store._insert("items", [_doc(Item(id=PROPOSAL, owner="ana", state=State.ORG, visibility="org", title="Kenya",
                                      type="proposal", kind="idea", file="items/x/kenya.pdf"))])
    files.write(PROPOSAL, "text.json", json.dumps([{"text": "We will cover Kenya.", "location": {"page": 1}},
                                                   {"text": "We trained 500 people.", "location": {"page": 2}}]).encode())
    r = ask(kb, "ana", "wdb_get_item", item_id=PROPOSAL)
    assert r["text"] == "[page 1]\nWe will cover Kenya.\n\n[page 2]\nWe trained 500 people."
    assert "proposed or claimed, not checked" in r["notice"]
    assert ask(kb, "ana", "wdb_get_item", item_id=IDEA)["text"] == "x"       # an idea written in the app
    assert "text" not in ask(kb, "ana", "wdb_get_item", item_id=DOC)         # a document's is searched, not handed over
    monkeypatch.setattr(server, "MAX_CHARS", 2_000)
    files.write(PROPOSAL, "text.json", json.dumps([{"text": "w " * 5_000, "location": {}}]).encode())
    r = ask(kb, "ana", "wdb_get_item", item_id=PROPOSAL)
    assert 0 < len(r["text"]) < 2_000 and "first" in r["notice"]


def test_without_a_signed_in_reader_nothing_is_read(kb):
    async def go():
        async with Client(server.build(memory_backends(kb))) as c:
            return await c.call_tool("wdb_list_datasets", {})
    r = anyio.run(go)
    assert r.is_error and "Sign in" in r.content[0].text


def test_names_resolve_by_alias_and_the_unknown_are_listed(kb):
    r = ask(kb, "ana", "wdb_resolve_entities", entities=[{"as_written": "Moçambique"}, {"as_written": "Atlantis"}])
    assert [t["id"] for t in r["matched_things"]] == ["mz"]
    assert r["missing_entities"] == ["Atlantis"]


def test_a_search_cites_its_passages(kb):
    r = ask(kb, "ana", "wdb_search_passages", question="Where does Peskas record catch?", scope="org")
    hit = next(p for p in r["passages"] if p["item_id"] == DOC)
    assert r["status"] == "answered" and hit["location"] == "page 2"
    assert hit["url"].endswith(f"/items/{DOC}") and hit["source_file"] == "peskas.pdf"


@pytest.mark.parametrize("user, score, args, code", [
    ("ana", 0.5, {}, "THIN_RETRIEVAL"),                                        # below the floor
    ("ana", 0.9, {"entities": [{"as_written": "Atlantis"}]}, "NO_COVERAGE"),   # names what nothing covers
    ("dora", 0.9, {"scope": "mine"}, "NO_PASSAGE"),                            # Dora owns nothing
])
def test_a_search_the_gate_refuses_returns_no_passage(kb, user, score, args, code):
    r = ask(kb, user, "wdb_search_passages", score=score, question="Peskas catch", **args)
    assert r["status"] == "refused" and r["code"] == code and "passages" not in r


def test_links_carry_their_item_and_basis(kb):
    r = ask(kb, "ana", "wdb_query_connections", thing_ids=["peskas", "mz"])
    assert r["connected"] and not r["verified_negative"] and "notice" not in r
    (e,) = r["edges"]
    assert (e["subject"], e["relation"], e["object"], e["basis"]) == ("Peskas", "operates in", "Mozambique", "extracted")
    assert e["item_id"] == DOC and e["quote"]


def test_things_with_no_path_are_a_verified_negative(kb):
    # Kenya's only links are Bob's private one and Carol's idea: Ana's knowledge base joins it to nothing.
    r = ask(kb, "ana", "wdb_query_connections", thing_ids=["peskas", "kenya"])
    assert r["verified_negative"] and r["code"] == "NOT_CONNECTED" and r["edges"] == []


def test_things_met_only_through_a_third_say_so_and_are_not_called_connected(kb):
    r = ask(kb, "ana", "wdb_query_connections", thing_ids=[DOC, "mz"])
    assert "connected" not in r and not r["verified_negative"] and "only through Peskas" in r["notice"]


def test_a_query_returns_its_rows_with_sql_grain_and_chart(kb):
    sql = "SELECT site, COUNT(*) AS n, ROUND(AVG(catch_kg), 2) AS avg_catch_kg FROM t GROUP BY site ORDER BY site"
    r = ask(kb, "ana", "wdb_query_dataset", item_id=DATA, sql=sql, assumptions=["one row is a trip"])
    assert r["status"] == "answered" and r["row_count"] == 2
    assert r["rows"][0] == {"site": "Beira", "n": 2, "avg_catch_kg": 3.0}
    assert r["chart"]["kind"] == "bar" and r["assumptions"] == ["one row is a trip"] and r["item_id"] == DATA


@pytest.mark.parametrize("sql, error", [
    ("COPY t TO 'out.csv'", "only one SELECT"),                 # no writing out
    ("SELECT 1; SELECT 2", "only one SELECT"),
    ("SELECT * FROM range(100)", "more than 50 rows"),           # never a cut result
    ("SELECT nope FROM t", "EXECUTION_FAILED: the query failed"),
])
def test_the_sandbox_refuses_anything_but_one_small_select(kb, sql, error):
    assert error in ask(kb, "ana", "wdb_query_dataset", item_id=DATA, sql=sql)


def test_no_matching_rows_is_refused(kb):
    r = ask(kb, "ana", "wdb_query_dataset", item_id=DATA, sql="SELECT COUNT(*) AS n FROM t WHERE site = 'Nowhere'")
    assert r["status"] == "refused" and r["code"] == "EMPTY_RESULT"
    assert not {"rows", "row_count", "sql", "chart"} & r.keys()       # nothing in the refusal's place


def test_datasets_list_their_columns_and_drop_values_when_too_long(kb, monkeypatch):
    (d,) = ask(kb, "ana", "wdb_list_datasets")["datasets"]
    assert d["item_id"] == DATA and d["columns"][0]["domain"]["values"] == ["Beira", "Pemba"]
    monkeypatch.setattr(server, "MAX_CHARS", 10)
    r = ask(kb, "ana", "wdb_list_datasets")
    assert "domain" not in r["datasets"][0]["columns"][0] and r["notice"]


def test_an_item_shows_its_links_by_name(kb):
    r = ask(kb, "ana", "wdb_get_item", item_id=DOC)
    assert {(lk["subject"], lk["relation"], lk["object"]) for lk in r["links"]} == {
        ("Peskas overview", "about", "Peskas"), ("Peskas", "operates in", "Mozambique")}


def test_a_draft_gets_what_wdb_holds_on_it_with_ideas_apart(kb):
    draft = dict(text="We propose to extend Peskas in Mozambique and Atlantis.",
                 entities=[{"as_written": n} for n in ("Peskas", "Mozambique", "Atlantis")])
    r = ask(kb, "ana", "wdb_check_draft_context", **draft)
    assert {t["id"] for t in r["named_things"]} == {"peskas", "mz"}
    (claim,) = r["sections"]["datasets"]["claims"]
    assert {c["item"] for c in claim["citations"]} == {DATA} and claim["citations"][0]["url"].endswith(DATA)
    assert "Atlantis" in [u["part"] for u in r["sections"]["gaps"]["unanswered_detail"]]
    cited = {c["item"] for s in r["sections"].values() for cl in s["claims"] for c in cl["citations"]}
    assert not cited & {IDEA, BOBS}                          # ideas and others' private items are no evidence
    assert [(i["item"], i["shares"]) for i in r["ideas"]] == [(IDEA, ["Peskas"])] and "not evidence" in r["notice"]
    # the draft's own item is not evidence about itself
    r = ask(kb, "ana", "wdb_check_draft_context", exclude_item_id=DATA, **draft)
    assert r["sections"]["datasets"]["unanswered_detail"][0]["code"] == "NO_RELATIONSHIP"


def test_a_drafts_ideas_come_a_page_at_a_time_with_their_total(kb):
    store, _ = kb
    for n in range(12):
        id = f"{n:032x}"
        store._insert("items", [_doc(Item(id=id, owner="bob", state=State.ORG, visibility="org",
                                          title=f"Bob's idea {n:02d}", kind="idea", text="x"))])
        store.add_links(id, [Link(id=f"i{n}", subject=id, relation="about", object="peskas", quote="Peskas", **LINK)])
    draft = dict(text="Peskas in Mozambique.", entities=[{"as_written": "Peskas"}])
    first = ask(kb, "ana", "wdb_check_draft_context", **draft)
    assert len(first["ideas"]) == 10 and first["ideas_total"] == 13 and "ideas_offset=10" in first["notice"]
    rest = ask(kb, "ana", "wdb_check_draft_context", ideas_offset=10, **draft)
    assert len(rest["ideas"]) == 3 and rest["ideas_total"] == 13 and "ideas_offset" not in rest["notice"]
    assert {i["item"] for i in first["ideas"] + rest["ideas"]} == {IDEA, *(f"{n:032x}" for n in range(12))}
    assert not any(i["own"] for i in first["ideas"] + rest["ideas"])


def test_the_library_lists_what_the_reader_may_read(kb):
    r = ask(kb, "ana", "wdb_browse_library")
    assert {i["item_id"] for i in r["items"]} == {DOC, DATA, IDEA} and r["total"] == 3
    assert "Ideas on this page: 1" in r["notice"]
    assert [i["item_id"] for i in ask(kb, "ana", "wdb_browse_library", q="catch")["items"]] == [DATA]
    assert BOBS in {i["item_id"] for i in ask(kb, "bob", "wdb_browse_library")["items"]}
    page = ask(kb, "ana", "wdb_browse_library", limit=1)
    assert page["total"] == 3 and len(page["items"]) == 1


def test_each_call_logs_its_tool_time_and_outcome_but_never_its_words(kb, caplog):
    caplog.set_level("INFO", logger="wdb_mcp")
    ask(kb, "ana", "wdb_search_passages", score=0.5, question="secret plans")
    ask(kb, "ana", "wdb_get_item", item_id=BOBS)
    lines = [r.getMessage() for r in caplog.records if r.name == "wdb_mcp"]
    assert lines[0] == "tool=wdb_search_passages started"
    assert lines[1].startswith("tool=wdb_search_passages outcome=THIN_RETRIEVAL ms=")
    assert lines[1].endswith(" voyage_tokens=0")  # the offline embedder spends none
    assert lines[3].startswith("tool=wdb_get_item outcome=error ms=")
    assert not any("secret" in line or BOBS in line for line in lines)


def test_a_reader_past_the_search_budget_is_told_so(kb, monkeypatch):
    monkeypatch.setattr(server, "VOYAGE_CALLS", 2)

    async def go():
        async with Client(server.build(memory_backends(kb), caller=lambda: "ana")) as c:
            searches = [await c.call_tool("wdb_search_passages", {"question": "Peskas"}) for _ in range(3)]
            return searches, await c.call_tool("wdb_list_datasets", {})
    (*within, past), other = anyio.run(go)
    assert not any(r.is_error for r in within) and past.is_error and "Too many searches" in past.content[0].text
    assert not other.is_error                                         # only searches spend the budget
