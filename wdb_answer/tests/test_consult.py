"""Consulting (T31), offline: a conversation about a document over the in-memory knowledge base."""

import pytest

from wdb_answer import answer
from wdb_answer.consult import OPENING, opening, turn
from wdb_answer.fixtures import BOBS, DOC, QUOTE, memory_backends, memory_kb
from wdb_api.serialize import serialize_answer, serialize_reply
from wdb_contract import Advice, CitationA, CitationB, Claim, RouterAnswer, UnansweredCode
from wdb_contract.render import claim_lines
from wdb_store.models import Conversation, Turn

DOCUMENT = "We propose to extend Peskas in Mozambique and Atlantis with seaweed farmers."
ASK = "What work has Peskas done in Mozambique, and what happened?"
ENTITY = dict(code="", category="project")
ROUTES = {
    DOCUMENT: {"modes": ["A", "B"], "entities": [
        dict(ENTITY, as_written="Peskas", english="Peskas"),
        dict(ENTITY, as_written="Mozambique", english="Mozambique", category="place"),
        dict(ENTITY, as_written="Atlantis", english="Atlantis", category="place")]},
    ASK: {"modes": ["B"], "entities": [dict(ENTITY, as_written="Peskas", english="Peskas")]},
}
WRITTEN = {ASK: [{"text": "Peskas records catch at landing sites.", "citations": [{"index": 0, "cited_text": QUOTE}]}]}
CITED = {"text": "Peskas records catch at landing sites in Mozambique.",
         "citations": [{"index": 0, "cited_text": "landing sites in Mozambique"}]}
ADVICE = {"text": "\n\nAdvice: You could build on its landing-site data.", "citations": []}


def _b(kb, replies, asks=None, score=0.9):
    return memory_backends(kb, routes=ROUTES, written=WRITTEN, asks={OPENING: [ASK]} if asks is None else asks,
                           replies=replies, score=score)


def _conv(**kw):
    return Conversation(owner="ana", document=DOCUMENT, **kw)


@pytest.fixture
def kb():
    return memory_kb()


def test_the_opening_cites_the_knowledge_base_marks_advice_and_states_gaps(kb):
    reply = opening(_conv(), "ana", _b(kb, {OPENING: [CITED, ADVICE]}))
    claim, advice = reply.parts
    assert isinstance(claim, Claim) and isinstance(advice, Advice)
    assert claim.mode == "B" and {c.item for c in claim.citations} == {DOC}
    assert advice.text == "\n\nYou could build on its landing-site data."  # the marker is the UI's job
    gaps = {(u.part, u.code) for u in reply.unanswered}
    assert ("Atlantis", UnansweredCode.NO_COVERAGE) in gaps
    # The link sections and the question it asked are all shown as asked.
    assert [a.question for a in reply.asked][-1] == ASK and len(reply.asked) == 4


def test_an_uncited_fact_is_never_shown_and_marked_advice_is(kb):
    made_up = {"text": "Peskas ran in Atlantis in 2019.", "citations": [{"index": 0, "cited_text": "Atlantis in 2019"}]}
    far = {"text": " And more.", "citations": [{"index": 9, "cited_text": QUOTE}]}
    summary = {"text": "\n\nThe results were mixed.", "citations": []}
    reply = opening(_conv(), "ana", _b(kb, {OPENING: [made_up, far, summary, ADVICE]}))
    assert reply.claims == []
    assert "".join(p.text for p in reply.parts).split() == ["You", "could", "build", "on", "its", "landing-site", "data."]


def test_another_users_private_item_never_reaches_a_reply(kb):
    reply = opening(_conv(), "ana", _b(kb, {OPENING: [CITED]}))
    every = [c for a in reply.asked for cl in a.claims for c in cl.citations] + \
            [c for cl in reply.claims for c in cl.citations]
    assert every and BOBS not in {c.item for c in every}


def test_the_item_consulted_about_is_not_its_own_evidence(kb):
    reply = opening(_conv(item=DOC), "ana", _b(kb, {OPENING: [CITED]}))
    assert reply.claims == [] and all(DOC not in {c.item for cl in a.claims for c in cl.citations}
                                      for a in reply.asked)
    (asked,) = [a for a in reply.asked if a.question == ASK]
    assert asked.unanswered and asked.unanswered[0].code is UnansweredCode.NO_PASSAGE
    # The same exclude holds for every mode through answer() itself.
    b = _b(kb, {})
    assert DOC not in {c.item for cl in answer(ASK, "ana", "both", b, exclude=frozenset({DOC})).claims
                       for c in cl.citations}


def test_a_later_turn_cites_an_earlier_turns_evidence_without_asking_again(kb):
    b = _b(kb, {OPENING: [CITED], "Shorter, please.": [CITED]})
    first = opening(_conv(), "ana", b)
    c = _conv(turns=[Turn(message=OPENING, asked=[serialize_answer(a) for a in first.asked],
                          reply=serialize_reply(first))])
    reply = turn(c, "Shorter, please.", "ana", b)
    assert reply.asked == [] and reply.unanswered == []
    (claim,) = reply.claims
    assert isinstance(claim.citations[0], CitationB) and claim.citations[0].item == DOC


def test_a_sentence_citing_two_modes_keeps_both_citations(kb):
    link = CitationA(source_file="peskas.pdf", note="runs", locator="WorldFish --runs--> Peskas",
                     confidence="EXTRACTED", item=DOC, title="Peskas overview")
    extra = RouterAnswer(question="who", claims=[Claim(text="WorldFish runs Peskas", citations=(link,), mode="A")])
    both = {"text": "WorldFish runs Peskas, which records catch.",
            "citations": [{"index": 0, "cited_text": "WorldFish runs Peskas"},
                          {"index": 1, "cited_text": "landing sites"}]}
    reply = turn(_conv(), OPENING, "ana", _b(kb, {OPENING: [both]}), extra=[extra])
    (claim,) = reply.claims
    assert claim.mode == "AB" and {type(c) for c in claim.citations} == {CitationA, CitationB}
    lines = "\n".join(claim_lines(claim))
    assert "edge   : WorldFish --runs--> Peskas" in lines and "quote  :" in lines


def test_a_conversation_stays_with_its_owner_and_out_of_the_knowledge_base(kb):
    store, _ = kb
    before = {k: len(store.data[k]) for k in ("items", "passages", "things", "links")}
    c = _conv()
    store.add_conversation(c)
    store.add_turn("ana", c.id, Turn(message="hi"))
    assert {k: len(store.data[k]) for k in before} == before
    assert store.conversation("bob", c.id) is None and store.conversations("bob") == []
    store.delete_conversation("bob", c.id)
    assert [t.message for t in store.conversation("ana", c.id).turns] == ["hi"]
    with pytest.raises(LookupError):
        store.add_turn("bob", c.id, Turn(message="mine now"))
    store.delete_conversation("ana", c.id)
    assert store.conversation("ana", c.id) is None


def test_the_live_composer_sends_history_as_turns_and_evidence_last():
    from types import SimpleNamespace as NS

    from wdb_answer.consult import LiveComposer, LivePlanner

    sent = []

    class Client:
        class messages:
            @staticmethod
            def create(**kw):
                sent.append(kw)
                cite = NS(type="search_result_location", search_result_index=0, cited_text="x")
                return NS(stop_reason="end_turn", content=[
                    NS(type="text", text='{"questions": ["q"]}' if "output_config" in kw and "format" in kw["output_config"]
                       else "Cited.", citations=[cite])])

    history = [{"message": "first", "reply": "an answer"}]
    blocks = LiveComposer(Client)("m", "the doc", history, "now?", [{"title": "t", "text": "x"}])
    assert blocks == [{"text": "Cited.", "citations": [{"index": 0, "cited_text": "x"}]}]
    msgs = sent[-1]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[0]["content"][0]["cache_control"] == {"type": "ephemeral"} and "the doc" in msgs[0]["content"][0]["text"]
    assert [c["type"] for c in msgs[-1]["content"]] == ["search_result", "text"]
    assert all(c["type"] == "text" for m in msgs[:-1] for c in (m["content"] if isinstance(m["content"], list) else []))
    assert LivePlanner(Client)("m", "the doc", history, "now?") == ["q"]


def test_only_paragraphs_marked_advice_are_advice():
    from wdb_answer.consult import paragraphs

    c = ["cited"]
    out = paragraphs([["Peskas runs", c], [" in Kenya. It grew.\n\nAdvice: talk to ", []], ["Ana", c],
                      [" first.\n\nWDB's advice: read it.", []]])
    assert [(t, bool(cited), adv) for t, cited, adv in out] == [
        ("Peskas runs", True, False), (" in Kenya. It grew.", False, False), ("\n\n", False, False),
        ("talk to ", False, True), ("Ana", True, True), (" first.", False, True), ("\n\n", False, False),
        ("read it.", False, True)]


def test_a_claim_keeps_its_whole_sentence_and_only_whole_uncited_sentences_are_advice():
    from wdb_answer.consult import sentences

    c = ["cited"]
    pieces = [["You could start there. The Peskas paper says Peskas is ", []],
              ["scaled to East Africa", c],
              [" with government partners. Ask them first.\n\nAlso, ", []],
              ["WorldFish runs it", c],
              [".", []]]
    out = sentences(pieces)
    assert out == [
        ["You could start there.", []],
        [" The Peskas paper says Peskas is scaled to East Africa with government partners.", c],
        [" Ask them first.\n\n", []],
        ["Also, WorldFish runs it.", c],
        ["", []]]
    assert "".join(t for t, _ in out) == "".join(t for t, _ in pieces)


def test_every_answer_and_consultation_reads_the_owners_style():
    from wdb_answer import connections, consult, numbers, passages
    from wdb_answer.cite import HONESTY, STYLE

    for system in (connections.NOTE, passages.SYSTEM, numbers.SYSTEM, consult.COMPOSE_SYSTEM):
        assert HONESTY in system and STYLE in system


def test_the_guidelines_file_is_read_without_its_notes():
    from wdb_answer.cite import STYLE

    assert STYLE.startswith("- Answer first") and "<!--" not in STYLE and "CLAUDE.md" not in STYLE
