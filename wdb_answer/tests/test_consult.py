"""Consulting (T31), offline: a conversation about a document over the in-memory knowledge base."""

import pytest

from wdb_answer import answer
from wdb_answer.consult import OPENING, opening, turn
from wdb_answer.fixtures import BOBS, DATA, DOC, QUOTE, memory_backends, memory_kb
from wdb_contract import to_wire
from wdb_contract import Advice, CitationA, CitationB, Claim, RouterAnswer, UnansweredCode
from wdb_contract.render import claim_lines
from wdb_store.models import Conversation, Link, Thing, Turn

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
    assert [a.question for a in reply.asked][-1] == ASK and len(reply.asked) == 5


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
    c = _conv(turns=[Turn(message=OPENING, asked=[to_wire(a) for a in first.asked],
                          reply=to_wire(first))])
    reply = turn(c, "Shorter, please.", "ana", b)
    assert reply.asked == [] and reply.unanswered == []
    (claim,) = reply.claims
    assert isinstance(claim.citations[0], CitationB) and claim.citations[0].item == DOC


def test_a_sentence_citing_two_modes_keeps_both_citations(kb):
    link = CitationA(source_file="peskas.pdf", note="runs", subject="WorldFish", relation="runs", object="Peskas",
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


def test_the_composer_reads_history_as_turns_and_evidence_last():
    from wdb_answer.consult import compose_messages, plan_messages

    history = [{"message": "first", "reply": "an answer"}]
    msgs = compose_messages("the doc", history, "now?", [{"title": "t", "text": "x"}])
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[0]["content"][0]["cache_control"] == {"type": "ephemeral"} and "the doc" in msgs[0]["content"][0]["text"]
    assert msgs[1]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert [c["type"] for c in msgs[-1]["content"]] == ["search_result", "text"]
    assert all(c["type"] == "text" for m in msgs[:-1] for c in (m["content"] if isinstance(m["content"], list) else []))
    (plan,) = plan_messages("the doc", history, "now?")
    assert "the doc" in plan["content"][0]["text"] and "now?" in plan["content"][1]["text"]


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


# ---- developing the draft (T52): what it is, what it is about by meaning, ideas on the same things ----

LINK = dict(rule_version=1, basis="extracted", model="m")
PROPOSAL = {"kind": "proposal", "sections": ["Background", "Methods", "Budget"],
            "questions": [{"section": "Background", "question": ASK},
                          {"section": "Methods", "question": "How does Peskas record catch?"}]}


def _compose_text(b):
    (sent,) = [s for job, _, s in b.claude.calls if job == "consult_compose"]
    return sent["messages"][-1]["content"][-1]["text"]


def test_the_opening_reads_a_proposal_section_by_section_and_says_so(kb):
    b = _b(kb, {OPENING: [CITED]}, asks={OPENING: PROPOSAL})
    reply = opening(_conv(), "ana", b)
    assert reply.notice == "Read as a proposal: 2 of 3 sections checked"
    (plan,) = [s for job, _, s in b.claude.calls if job == "consult_plan"]
    assert plan["schema"]["required"] == ["kind", "sections", "questions"] and "at most 8" in plan["system"]
    assert "Background; Methods; Budget" in _compose_text(b)
    assert [a.question for a in reply.asked][-2:] == [ASK, "How does Peskas record catch?"]
    # A later turn plans as before: no reading, no notice, at most three questions.
    later = turn(_conv(), "Shorter, please.", "ana", _b(kb, {}))
    assert later.notice == "" and later.ideas == []


def test_an_idea_opening_is_told_what_to_cover_and_the_cap_holds(kb):
    many = {"kind": "idea", "sections": [], "questions": [{"section": "", "question": f"q{i}"} for i in range(12)]}
    b = _b(kb, {OPENING: [CITED]}, asks={OPENING: many})
    reply = opening(_conv(), "ana", b)
    assert reply.notice == "Read as an idea: checked what to build on, data, partners and gaps"
    assert len(reply.asked) == 4 + 8   # the link sections, then the opening's eight asks
    assert "build on" in _compose_text(b) and "<reading>" in _compose_text(b)


def test_things_found_by_meaning_reach_initiatives_two_links_away_but_not_through_a_hub(kb):
    from wdb_answer.idea import QUESTIONS, by_meaning, link_sections

    store, _ = kb
    store.add_things([Thing(id="fn", rule_version=1, category="project", name="Fish nutrition", visibility="org"),
                      Thing(id="sw", rule_version=1, category="species", name="Seaweed", visibility="org",
                            embedding=[1.0, 0.0])]
                     + [Thing(id=f"h{i}", rule_version=1, category="project", name=f"Hub {i}", visibility="org")
                        for i in range(6)])
    # The catch dataset names Mozambique and Fish nutrition; an overview names seaweed and six projects.
    store.add_links(DATA, [Link(id="m1", subject=DATA, relation="about", object="mz", quote="Mozambique", **LINK),
                           Link(id="m2", subject=DATA, relation="about", object="fn", quote="nutrition", **LINK)])
    store.add_links(DOC, [Link(id=f"o{i}", subject=DOC, relation="about", object=o, quote=o, **LINK)
                          for i, o in enumerate(["sw", *(f"h{i}" for i in range(6))])])
    # A shared standard joins Mozambique to an API: a shape, not a meaning, so never a path.
    store.add_things([Thing(id="std", rule_version=1, category="organisation", name="GAUL", visibility="org"),
                      Thing(id="api", rule_version=1, category="project", name="Data API", visibility="org")])
    store.add_links(DOC, [Link(id="s1", subject="mz", relation="coded with", object="std", quote="GAUL", **LINK),
                          Link(id="s2", subject="api", relation="uses", object="std", quote="GAUL", **LINK)])
    b = _b(kb, {})
    near = by_meaning(store, "ana", "Farming red algae along the coast " * 50, b.embedder, b.reranker)
    assert [t.id for t in near] == ["sw"]   # the only thing with a vector; the flat reranker scores 0.9
    mz = store.things("ana", "both", thing_id="mz")
    s = dict(zip(QUESTIONS, link_sections(store, "ana", mz, [], near)))
    texts = [c.text for c in s["initiatives"].claims]
    assert "Peskas operates in Mozambique" in texts
    assert "Mozambique catch is about Mozambique; Mozambique catch is about Fish nutrition" in texts
    assert not any("Hub" in t or "Data API" in t for t in texts)   # a hub item, a shared thing: left out
    assert {c.item for cl in s["initiatives"].claims for c in cl.citations} <= {DOC, DATA}
    assert s["gaps"].unanswered == []   # a thing found by meaning is never a gap: the draft did not name it


def test_ideas_on_the_same_things_the_readers_own_included_are_listed_and_never_cited(kb):
    from wdb_contract import from_wire
    from wdb_store.models import Item, State
    from wdb_store.store import _doc

    store, _ = kb
    for id, owner, title, org in [("c" * 32, "bob", "Seaweed with Peskas", True), ("e" * 32, "ana", "My own idea", True),
                                  ("f" * 32, "bob", "The idea consulted about", True),
                                  ("g" * 32, "bob", "Bob's private idea", False)]:
        store._insert("items", [_doc(Item(id=id, owner=owner, owner_name=owner.title(),
                                          state=State.ORG if org else State.PRIVATE,
                                          visibility="org" if org else "private", kind="idea", title=title,
                                          summary=title))])
        store.add_links(id, [Link(id=f"{id[0]}1", subject=id, relation="about", object="peskas", quote="Peskas", **LINK)])
    reply = opening(_conv(item="f" * 32), "ana", _b(kb, {OPENING: [CITED]}))
    assert [(i.title, i.by, i.shares, i.own) for i in reply.ideas] == [("My own idea", "Ana", ("Peskas",), True),
                                                                       ("Seaweed with Peskas", "Bob", ("Peskas",), False)]
    every = [c.item for a in reply.asked for cl in a.claims for c in cl.citations] + \
            [c.item for cl in reply.claims for c in cl.citations]
    assert every and not set(every) & {"c" * 32, "e" * 32, "f" * 32, "g" * 32}
    back = from_wire(to_wire(reply))
    assert back.ideas == reply.ideas and back.notice == reply.notice


def test_what_ideas_say_comes_apart_from_the_reply_once_and_never_the_one_consulted_about(kb):
    from wdb_contract import from_wire
    from wdb_store.models import Item, Passage, State
    from wdb_store.store import _doc

    store, _ = kb
    for id, title in [("e" * 32, "Peskas in Kenya?"), ("f" * 32, "The idea consulted about")]:
        store._insert("items", [_doc(Item(id=id, owner="ana", state=State.ORG, visibility="org", kind="idea",
                                          title=title))])
        store.add_passages(id, [Passage(id=f"p{id[0]}", rule_version=1, text=f"{title} Peskas.", embedding=[1.0, 0.0])])
    also, refused = "What has Peskas found?", "What did Peskas find in Atlantis?"  # the last one refuses
    b = memory_backends(kb, routes=ROUTES | {also: {"modes": ["B"], "entities": []},
                                             refused: {"modes": ["B"], "entities": [ROUTES[DOCUMENT]["entities"][2]]}},
                        written=WRITTEN | {also: WRITTEN[ASK]}, asks={OPENING: [ASK, also, refused]},
                        replies={OPENING: [CITED]})
    reply = opening(_conv(item="f" * 32), "ana", b)
    assert [(p.item, p.quote) for p in reply.proposals] == [("e" * 32, "Peskas in Kenya? Peskas.")]  # three asks found it
    (refusal,) = [a for a in reply.asked if a.question == refused]
    assert refusal.unanswered and refusal.proposals == reply.proposals  # beside the refusal too
    assert not {"e" * 32, "f" * 32} & {c.item for cl in reply.claims for c in cl.citations}
    assert from_wire(to_wire(reply)).proposals == reply.proposals


def test_drafting_a_section_keeps_the_colleagues_plans_as_advice_beside_cited_facts(kb):
    draft = "Draft the Methods section."
    own = {"text": "Advice: In Methods, we will survey seaweed farmers in Beira. ", "citations": []}
    b = _b(kb, {draft: [own, CITED]}, asks={draft: [ASK]})
    reply = turn(_conv(), draft, "ana", b)
    advice, claim = reply.parts
    assert isinstance(advice, Advice) and advice.text.startswith("In Methods, we will survey")
    assert isinstance(claim, Claim) and {c.item for c in claim.citations} == {DOC}


# ---- advisory consultation without a draft & zero-evidence guard ----

ADVISORY = ("We want to hand over Peskas to African stakeholders without technical skills. "
            "Could we build an AI environment for them to operate safely? Is it feasible?")
OFF_DOMAIN = "We want to build an AI sandbox for managing municipal buses in Oslo. Is it feasible?"


def test_advisory_message_consults_the_kb_advises_and_keeps_draft_slot_free(kb):
    from wdb_answer.consult import ADVISORY_NOTICE, ADVISORY_READING, dispatch
    from wdb_store.models import Item, State
    from wdb_store.store import _doc

    store, _ = kb
    bob_idea = "c" * 32
    store._insert("items", [_doc(Item(id=bob_idea, owner="bob", owner_name="Bob",
                                      state=State.ORG, visibility="org", kind="idea",
                                      title="AI helper for Peskas", summary="AI helper"))])
    store.add_links(bob_idea, [Link(id="bi1", subject=bob_idea, relation="about", object="peskas",
                                    quote="Peskas", **LINK)])

    c = Conversation(owner="ana")
    b = memory_backends(kb, routes=ROUTES, written=WRITTEN,
                        kinds={ADVISORY: "consult"}, asks={ADVISORY: [ASK]},
                        replies={ADVISORY: [CITED, ADVICE]})
    t = dispatch(c, ADVISORY, None, "ana", b)
    assert c.document == "" and t.brought is None
    assert t.reply["notice"] == ADVISORY_NOTICE
    assert [p["type"] for p in t.reply["parts"]] == ["claim", "advice"]
    assert [a["question"] for a in t.asked] == [ASK]
    assert ADVISORY_READING in _compose_text(b)
    # Shared ideas about the matched entities are listed as ideas, never cited.
    assert t.reply["ideas"] == [{"item": bob_idea, "title": "AI helper for Peskas",
                                 "by": "Bob", "shares": ["Peskas"], "own": False}]
    assert all(ct["item"] != bob_idea for p in t.reply["parts"] if p["type"] == "claim" for ct in p["citations"])


def test_off_domain_advisory_with_no_planned_questions_refuses_without_advice(kb):
    from wdb_answer.consult import dispatch

    c = Conversation(owner="ana")
    b = memory_backends(kb, kinds={OFF_DOMAIN: "consult"}, asks={OFF_DOMAIN: []},
                        replies={OFF_DOMAIN: [ADVICE]})
    t = dispatch(c, OFF_DOMAIN, None, "ana", b)
    assert t.reply == {}
    assert [a["verdict"] for a in t.asked] == ["UNGROUNDED"]
    assert t.asked[0]["unanswered_detail"][0]["code"] == "NO_COVERAGE"
    # Composer must never run when there is zero KB evidence.
    assert not any(job == "consult_compose" for job, _, _ in b.claude.calls)


def test_off_domain_advisory_whose_sub_questions_all_refuse_gives_no_advice(kb):
    from wdb_answer.consult import dispatch

    bus_q = "What does the knowledge base hold about municipal buses in Oslo?"
    c = Conversation(owner="ana")
    b = memory_backends(kb,
                        routes={bus_q: {"modes": ["B"], "entities": [
                            {"as_written": "Oslo", "english": "Oslo", "code": "", "category": "place"}]}},
                        kinds={OFF_DOMAIN: "consult"}, asks={OFF_DOMAIN: [bus_q]},
                        replies={OFF_DOMAIN: [ADVICE]}, score=0.9)
    t = dispatch(c, OFF_DOMAIN, None, "ana", b)
    assert t.reply == {}
    assert [a["verdict"] for a in t.asked] == ["UNGROUNDED"]
    assert t.asked[0]["unanswered_detail"][0]["code"] == "NO_COVERAGE"
    assert "Oslo" in t.asked[0]["unanswered_detail"][0]["detail"]
    assert not any(job == "consult_compose" for job, _, _ in b.claude.calls)


def test_followup_without_draft_and_zero_kb_evidence_across_turns_gives_no_advice(kb):
    from wdb_answer.consult import dispatch

    first_q = "What projects does WorldFish run in Oslo?"
    b = memory_backends(kb,
                        routes={first_q: {"modes": ["B"], "entities": [
                            {"as_written": "Oslo", "english": "Oslo", "code": "", "category": "place"}]}},
                        kinds={first_q: "question", OFF_DOMAIN: "consult"},
                        asks={OFF_DOMAIN: []}, replies={OFF_DOMAIN: [ADVICE]})
    c = Conversation(owner="ana")
    t1 = dispatch(c, first_q, None, "ana", b)
    c.turns.append(t1)
    assert t1.asked[0]["verdict"] == "UNGROUNDED"
    t2 = dispatch(c, OFF_DOMAIN, None, "ana", b)
    assert t2.reply == {} and t2.asked[0]["verdict"] == "UNGROUNDED"
    assert not any(job == "consult_compose" for job, _, _ in b.claude.calls)
