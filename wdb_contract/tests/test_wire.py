"""The wire form round-trips, reads turns kept before the type tag, and is what the UI's fixtures hold."""

import json
from pathlib import Path

import pytest

from wdb_contract import (Advice, CitationA, CitationB, CitationC, Claim, Figure, Proposed, Reply, Route,
                          RouterAnswer, Unanswered, UnansweredCode, from_wire, to_wire)

LINK = CitationA(source_file="peskas.pdf", note="runs it", subject="WorldFish", relation="runs",
                 object="Peskas", confidence="INFERRED", item="d1", title="Peskas overview")
PASSAGE = CitationB(source_file="r.pdf", note="", location="page 2", quote="Peskas counts landings.",
                    nodes=(), item="d2", title="Report")
QUERY = CitationC(source_file="t.csv", note="", sql="SELECT 1", result=[{"n": 3}], item="d3", title="Trips",
                  grain="one fishing trip", assumptions=("count each trip once", "Kwale only"))
SAID = Proposed(item="i1", title="Peskas in Kenya", authors=("Carol", "Dan"), date="2021-03",
                quote="We trained 500 fishers.", location="page 4", score=0.81)


def _answer() -> RouterAnswer:
    return RouterAnswer(
        question="q", routes=[Route("A", "names two things"), Route("C", "a number")],
        claims=[Claim("WorldFish runs Peskas", (LINK,), "A"), Claim("Peskas counts landings.", (PASSAGE,), "B"),
                Claim("Trips in Kwale: n = 3.", (QUERY,), "C")],
        associations=[{"source": "WorldFish", "relation": "runs", "target": "Peskas", "confidence": "INFERRED"}],
        figures=[Figure(spec={"kind": "bar", "x": "a", "y": "n"}, query="SELECT 1", result=[{"n": 3}])],
        unanswered=[Unanswered("which site", "C", UnansweredCode.NEEDS_DISAMBIGUATION, "two tables", ("a", "b"))],
        proposals=[SAID])


def test_an_answer_round_trips_through_json():
    ra = _answer()
    assert from_wire(json.loads(json.dumps(to_wire(ra)))) == ra


def test_two_assumptions_stay_two():
    c = to_wire(_answer())["claims"][2]["citations"][0]
    assert c["type"] == "C" and c["assumptions"] == ["count each trip once", "Kwale only"]
    assert c["grain"] == "one fishing trip"


def test_a_reply_round_trips():
    reply = Reply(parts=[Claim("WorldFish runs Peskas.", (LINK, QUERY), "AC"), Advice("Build on it.")],
                  proposals=[SAID])
    assert from_wire(json.loads(json.dumps(to_wire(reply)))) == reply


def test_a_turn_kept_before_the_type_tag_reads_as_today():
    old = {"question": "q", "verdict": "GROUNDED", "routes": [], "unanswered_detail": [],
           "claims": [{"mode": "A", "text": "WorldFish —runs→ Peskas", "citations": [
               {"source_file": "peskas.pdf", "note": "", "locator": "WorldFish --runs--> Peskas",
                "confidence": "EXTRACTED", "item": "d1", "title": "Peskas overview"}]},
                      {"mode": "B", "text": "t", "citations": [
               {"source_file": "r.pdf", "note": "", "location": "p", "quote": "q", "nodes": []}]}]}
    a, b = to_wire(from_wire(old))["claims"]
    assert {k: a["citations"][0][k] for k in ("type", "subject", "relation", "object")} == \
        {"type": "A", "subject": "WorldFish", "relation": "runs", "object": "Peskas"}
    assert b["citations"][0]["type"] == "B"


def test_a_verified_negative_stays_one():
    ra = RouterAnswer(question="q", negative=True,
                      unanswered=[Unanswered("q", "A", UnansweredCode.NOT_CONNECTED, "no link")])
    assert to_wire(ra)["verdict"] == "VERIFIED_NEGATIVE"
    assert from_wire(to_wire(ra)).negative


FIXTURES = sorted((Path(__file__).parents[2] / "read-ui" / "fixtures").glob("*.json"))


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_the_ui_fixtures_are_the_current_wire_form(path):
    """The read UI is tested on these, so they must be exactly what the API sends today."""
    d = json.loads(path.read_text())
    assert to_wire(from_wire(d)) == d
