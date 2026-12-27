"""T47, the conversation window's tools: a rated turn is the only part of a conversation an admin
reads; an answer copies and downloads with its sources and never lists the draft; a reader finds,
renames and pins only their own conversations."""

import io
import zipfile

import pytest
from docx import Document

from wdb_api import export
from wdb_contract import Advice, CitationA, CitationB, CitationC, Claim, Reply, RouterAnswer, to_wire
from wdb_store.models import Turn

from .test_api_conversations import ASK, DOCUMENT, _backends

ADMIN = dict(role="admin", user="user_admin")


@pytest.fixture
def c(make_client):
    return make_client(_backends())


def _talk(c, **body):
    """A conversation of two turns: the first message (a draft by default), then a follow-up."""
    conv = c.post("/conversations", json=body or {"text": DOCUMENT}).json()
    assert c.post(f"/conversations/{conv['id']}/turns", json={"message": "And then?"}).status_code == 200
    return conv


# ---- feedback ----

def test_an_admin_reads_only_the_turn_that_was_rated(c, auth):
    conv = _talk(c)
    r = c.post(f"/conversations/{conv['id']}/turns/1/feedback", json={"rating": "down", "reason": " Too vague. "})
    assert r.status_code == 200 and r.json()["feedback"]["rating"] == "down"
    assert r.json()["feedback"]["reason"] == "Too vague."

    got = c.get("/feedback", headers=auth(**ADMIN))
    assert got.status_code == 200
    (rated,) = got.json()
    assert (rated["conversation"], rated["turn"], rated["message"]) == (conv["id"], 1, "And then?")
    assert rated["reply"]["parts"] and rated["feedback"]["reason"] == "Too vague."
    # Nothing else of the conversation: its owner, title, draft, the draft's name or the other turn.
    assert "secret" not in got.text and "user_ana" not in got.text and "brought" not in rated
    assert c.get(f"/conversations/{conv['id']}", headers=auth(**ADMIN)).status_code == 404


def test_only_an_admin_reads_feedback_and_only_the_owner_rates(c, auth):
    conv = _talk(c)
    other = auth(user="user_bea")
    assert c.get("/feedback").status_code == 403
    assert c.post(f"/conversations/{conv['id']}/turns/0/feedback", json={"rating": "up"}, headers=other).status_code == 404
    assert c.post(f"/conversations/{conv['id']}/turns/0/feedback", json={"rating": "up"},
                  headers=auth(**ADMIN)).status_code == 404
    assert c.post(f"/conversations/{conv['id']}/turns/9/feedback", json={"rating": "up"}).status_code == 404
    assert c.post(f"/conversations/{conv['id']}/turns/0/feedback", json={"rating": "meh"}).status_code == 422
    assert c.get("/feedback", headers=auth(**ADMIN)).json() == []


def test_a_withdrawn_rating_leaves_the_admins_view(c, auth):
    conv = _talk(c)
    c.post(f"/conversations/{conv['id']}/turns/0/feedback", json={"rating": "up"})
    assert len(c.get("/feedback", headers=auth(**ADMIN)).json()) == 1
    r = c.delete(f"/conversations/{conv['id']}/turns/0/feedback")
    assert r.status_code == 200 and r.json()["feedback"] is None
    assert c.get("/feedback", headers=auth(**ADMIN)).json() == []


def test_an_admin_flags_a_rated_turn_for_the_scorecard(c, auth):
    conv = _talk(c, message=ASK)
    c.post(f"/conversations/{conv['id']}/turns/0/feedback", json={"rating": "down"})
    flag = f"/feedback/{conv['id']}/0"
    assert c.patch(flag, json={"scorecard": True}).status_code == 403
    assert c.patch(f"/feedback/{conv['id']}/1", json={"scorecard": True}, headers=auth(**ADMIN)).status_code == 404
    assert c.patch(flag, json={"scorecard": True}, headers=auth(**ADMIN)).json() == {"scorecard": True}
    assert c.get("/feedback", headers=auth(**ADMIN)).json()[0]["feedback"]["scorecard"] is True
    # The owner's conversation is otherwise as it was.
    kept = c.get(f"/conversations/{conv['id']}").json()
    assert len(kept["turns"]) == 2 and kept["turns"][1]["feedback"] is None


# ---- copy and export ----

def test_an_answer_exports_with_its_numbered_sources(c):
    conv = _talk(c, message=ASK)
    url = f"/conversations/{conv['id']}/turns/0/export"
    text = c.get(url).text
    assert text.startswith(ASK) and "Peskas records catch. [1]" in text
    assert "\nSources\n[1] Peskas overview, page 2. “Peskas records catch" in text
    md = c.get(url, params={"format": "markdown"})
    assert md.headers["content-type"].startswith("text/markdown") and "## Sources\n\n1. Peskas overview" in md.text
    word = c.get(url, params={"format": "docx"})
    assert zipfile.is_zipfile(io.BytesIO(word.content))
    paras = [p.text for p in Document(io.BytesIO(word.content)).paragraphs]
    assert paras[0] == ASK and "Sources" in paras and paras[-1].startswith("[1] Peskas overview")


def test_a_reply_keeps_advice_marked_and_never_lists_the_draft(c):
    conv = _talk(c)
    for n in (0, 1):
        url = f"/conversations/{conv['id']}/turns/{n}/export"
        text, md = c.get(url).text, c.get(url, params={"format": "markdown"}).text
        assert "WDB’s advice: Start from its landing-site data." in text
        assert "**WDB’s advice:** Start from its landing-site data." in md
        sources = text.split("\nSources\n")[1]
        assert "secret" not in text and "secret" not in md and DOCUMENT not in sources
    paras = Document(io.BytesIO(c.get(url, params={"format": "docx"}).content)).paragraphs
    advice = next(p for p in paras if p.text.startswith("WDB’s advice"))
    assert advice.runs[0].bold and all(r.italic for r in advice.runs[1:])


def test_only_the_owner_exports(c, auth):
    conv = _talk(c, message=ASK)
    assert c.get(f"/conversations/{conv['id']}/turns/0/export", headers=auth(**ADMIN)).status_code == 404
    assert c.get(f"/conversations/{conv['id']}/turns/5/export").status_code == 404


def test_a_written_answer_reads_as_one_text_numbered_once():
    """As the window sets it: a stretch opening with the stop that closes the one before gives it
    back, a passage cited twice keeps its number, and markers in the text number its own passages."""
    p1 = CitationB("a.pdf", "", "page 1", "First.", (), item="a", title="A")
    p2 = CitationB("b.pdf", "", "page 4", "Second.", (), item="b", title="B")
    answer = RouterAnswer(question="Q", claims=[Claim("Catch rose", (p1,), "B"), Claim(". Then it fell", (p2, p1), "B"),
                                                Claim("- one more [2]", (p1, p2), "B")])
    doc = export.document(Turn(message="Q", asked=[to_wire(answer)]))
    assert export.text(doc) == ("Q\n\nFrom the documents\n\nCatch rose. [1] Then it fell [2, 1]\n- one more [2]\n\n"
                                "Sources\n[1] A, page 1. “First.”\n[2] B, page 4. “Second.”\n")


def test_a_computed_answer_of_several_rows_lists_them_as_a_reader_reads_them():
    rows = [{"year": 2001, "total_catch_kg": 12345.6}, {"year": 2002, "total_catch_kg": 23456.75}]
    cite = CitationC("k.parquet", "", "SELECT 1", rows, item="k", title="Landings")
    answer = RouterAnswer(question="Q", claims=[Claim("Catch by year.", (cite,), "C")])
    assert export.text(export.document(Turn(message="Q", asked=[to_wire(answer)]))).split("\n")[6:8] == [
        "- year 2001, total catch kg 12,345.6", "- year 2002, total catch kg 23,456.75"]


def test_a_reply_numbers_each_source_once_and_advice_alone_lists_none():
    quote = CitationB("peskas.pdf", "", "page 2", "Peskas records catch.", (), item="d1", title="Peskas overview")
    link = CitationA("peskas.pdf", "runs", "WorldFish", "runs", "Peskas", "EXTRACTED", item="d1", title="Peskas overview")
    reply = Reply(parts=[Claim("Peskas records catch at landing sites. ", (quote,), "B"),
                         Advice("You could build on it.\n\nNext, "),
                         Claim("WorldFish runs Peskas, which records catch.", (link, quote), "AB")])
    assert export.text(export.document(Turn(message="Q", reply=to_wire(reply)))) == (
        "Q\n\nPeskas records catch at landing sites. [1] WDB’s advice: You could build on it.\n\n"
        "WDB’s advice: Next, WorldFish runs Peskas, which records catch. [2, 1]\n\n"
        "Sources\n[1] Peskas overview, page 2. “Peskas records catch.”\n"
        "[2] Peskas overview. Link: WorldFish runs Peskas (“runs”)\n")
    alone = Reply(parts=[Advice("Which project do you mean?")])
    assert export.text(export.document(Turn(message="Q", reply=to_wire(alone)))) == "Q\n\nWDB’s advice: Which project do you mean?\n"


# ---- find, rename, pin ----

def test_the_reader_searches_renames_and_pins_only_their_own(c, auth):
    first = _talk(c, message=ASK)
    second = _talk(c)
    assert [x["id"] for x in c.get("/conversations", params={"q": "HAS peskas"}).json()] == [first["id"]]
    assert {x["id"] for x in c.get("/conversations", params={"q": "then"}).json()} == {first["id"], second["id"]}

    r = c.patch(f"/conversations/{first['id']}", json={"title": "  Peskas in Mozambique ", "pinned": True})
    assert r.status_code == 200 and (r.json()["title"], r.json()["pinned"]) == ("Peskas in Mozambique", True)
    listed = c.get("/conversations").json()
    assert [x["id"] for x in listed] == [first["id"], second["id"]] and listed[0]["pinned"]

    other = auth(user="user_bea")
    assert c.patch(f"/conversations/{first['id']}", json={"title": "Mine now"}, headers=other).status_code == 404
    assert c.get("/conversations", params={"q": "peskas"}, headers=other).json() == []
    assert c.patch(f"/conversations/{first['id']}", json={"title": ""}).status_code == 422


def test_an_opening_exports_what_wdb_did_and_related_ideas_never_as_sources():
    from wdb_contract import Idea

    cite = CitationB(source_file="peskas.pdf", note="", nodes=(), quote="Peskas records catch.", location="page 2", item="d" * 32,
                     title="Peskas overview")
    reply = Reply(parts=[Claim(text="Peskas records catch.", citations=(cite,), mode="B")],
                  notice="Read as a proposal: 2 of 3 sections checked",
                  ideas=[Idea(item="c" * 32, title="Seaweed with Peskas", by="Bob", shares=("Peskas",)),
                         Idea(item="e" * 32, title="My own idea", by="Ana", shares=("Peskas",), own=True)])
    doc = export.document(Turn(message="", brought="draft.docx", reply=to_wire(reply)))
    out = export.markdown(doc)
    assert out.index("Read as a proposal: 2 of 3 sections checked.") < out.index("Peskas records catch. [1]")
    assert "Seaweed with Peskas — Bob, also about Peskas" in out and len(doc.sources) == 1
    assert "My own idea — Ana (added by you), also about Peskas" in out
    words = "\n".join(p.text for p in Document(io.BytesIO(export.docx(doc))).paragraphs)
    assert "Ideas and proposals on the same things" in words and "Seaweed with Peskas" in export.text(doc)


def test_what_proposals_say_exports_apart_after_the_answer_never_as_sources():
    from wdb_contract import Idea, Proposed

    cite = CitationB("peskas.pdf", "", "page 2", "Peskas records catch.", (), item="d1", title="Peskas overview")
    said = Proposed(item="i1", title="Peskas in Kenya", authors=("Carol",), date="2021-03",
                    quote="We **will** cover\nKenya.", location="page 4", score=0.8)
    line = "- “We will cover Kenya.” — Peskas in Kenya, Carol, 2021-03, page 4"
    answer = RouterAnswer(question="Q", claims=[Claim("Peskas records catch.", (cite,), "B")], proposals=[said])
    doc = export.document(Turn(message="Q", asked=[to_wire(answer)]))
    out = export.text(doc)
    assert out.index("From the documents") < out.index("Proposals say (not checked)") < out.index(line) < out.index("Sources")
    assert len(doc.sources) == 1
    reply = Reply(parts=[Claim("Peskas records catch.", (cite,), "B")], proposals=[said],
                  ideas=[Idea(item="c" * 32, title="Seaweed with Peskas", by="Bob", shares=("Peskas",))])
    doc = export.document(Turn(message="Q", reply=to_wire(reply)))
    md = export.markdown(doc)
    assert md.index("## Proposals say (not checked)") < md.index(line) < md.index("## Ideas and proposals on the same things")
    words = "\n".join(p.text for p in Document(io.BytesIO(export.docx(doc))).paragraphs)
    assert "Proposals say (not checked)" in words and "“We will cover Kenya.” — Peskas in Kenya" in words
    assert "nothing above rests on it" in md
    # Beside a refusal, the note says WDB has no checked answer.
    refused = RouterAnswer(question="Q", proposals=[said])
    out = export.text(export.document(Turn(message="Q", asked=[to_wire(refused)])))
    assert out.index("The knowledge base doesn’t cover this") < out.index(export.REFUSED_NOTE) < out.index(line)
