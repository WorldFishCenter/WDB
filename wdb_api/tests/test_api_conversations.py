"""``/conversations`` (T31, T32): WDB picks the tools for each message; a conversation reaches only
its owner, admins included; a draft never enters the knowledge base, the cost log or an error's body."""

import base64

import pytest

from wdb_answer.consult import OPENING
from wdb_answer.fixtures import DOC, QUOTE, memory_backends, memory_kb
from wdb_store.models import Item, State, Turn
from wdb_store.store import _doc

DOCUMENT = "A secret proposal: extend Peskas in Mozambique."
ASK = "What has Peskas done in Mozambique?"
DRAFT_IT = "Draft a previous-work paragraph."
IDEA = "i" * 32
ROUTE = {"modes": ["B"], "entities": [{"as_written": "Peskas", "english": "Peskas", "code": "", "category": "project"}]}
REPLY = [{"text": "Peskas records catch in Mozambique.", "citations": [{"index": 0, "cited_text": QUOTE}]},
         {"text": "\n\nAdvice: Start from its landing-site data.", "citations": []}]


def _backends(kb=None, **kw):
    kb = kb or memory_kb()
    return memory_backends(kb, routes={DOCUMENT: ROUTE, ASK: ROUTE},
                           written={ASK: [{"text": "Peskas records catch.", "citations": [{"index": 0, "cited_text": QUOTE}]}]},
                           asks={OPENING: [ASK], DRAFT_IT: [ASK], "And then?": [ASK]},
                           replies={OPENING: REPLY, DRAFT_IT: REPLY, "And then?": REPLY}, **kw)


@pytest.fixture
def kb():
    return memory_kb()


@pytest.fixture
def c(make_client, kb):
    return make_client(_backends(kb))


def _start(c, **body):
    r = c.post("/conversations", json=body or {"text": DOCUMENT})
    assert r.status_code == 200, r.text
    return r.json()


def _turn(c, conv, **body):
    return c.post(f"/conversations/{conv['id']}/turns", json=body)


def test_a_draft_gets_a_cited_opening(c):
    conv = _start(c)
    (t,) = conv["turns"]
    claim, advice = t["reply"]["parts"]
    assert claim["type"] == "claim" and claim["citations"][0]["item"] == DOC
    assert advice == {"type": "advice", "text": "\n\nStart from its landing-site data."}
    assert t["message"] == OPENING and t["brought"] == DOCUMENT and t["at"] == conv["created"]
    assert t["asked"][-1]["question"] == ASK and "owner" not in conv
    assert c.get("/conversations").json() == [{"id": conv["id"], "title": DOCUMENT, "created": conv["created"],
                                               "turns": 1, "draft": True, "pinned": False}]
    r = _turn(c, conv, message="And then?")
    assert r.status_code == 200 and r.json()["message"] == "And then?" and r.json()["reply"]["parts"]
    assert len(c.get(f"/conversations/{conv['id']}").json()["turns"]) == 2


def test_a_draft_with_a_message_opens_on_the_message(c):
    (t,) = _start(c, text=DOCUMENT, message=DRAFT_IT)["turns"]
    assert t["message"] == DRAFT_IT and t["reply"]["parts"][0]["type"] == "claim"


def test_a_question_then_a_follow_up_with_its_context(c):
    conv = _start(c, message=ASK)
    assert conv["title"] == ASK and conv["document"] == "" and conv["turns"][0]["reply"] == {}
    assert c.get("/conversations").json()[0]["draft"] is False
    t = _turn(c, conv, message="And then?").json()
    assert [a["question"] for a in t["asked"]] == [ASK]   # the planner made it stand alone
    assert [p["type"] for p in t["reply"]["parts"]] == ["claim", "advice"]


def test_a_draft_brought_later_opens_on_it_and_only_one_per_conversation(c):
    conv = _start(c, message=ASK)
    r = _turn(c, conv, text=DOCUMENT)
    assert r.status_code == 200 and r.json()["message"] == OPENING and r.json()["brought"] == DOCUMENT
    kept = c.get(f"/conversations/{conv['id']}").json()
    assert kept["document"] == DOCUMENT and kept["document_name"] == DOCUMENT and len(kept["turns"]) == 2
    assert _turn(c, conv, text="Another draft").status_code == 409


def test_a_pasted_draft_is_named_by_its_first_words(c):
    conv = _start(c, text="A proposal to extend landing-site monitoring of Peskas into two new provinces\n\nBody.")
    assert conv["document_name"] == "A proposal to extend landing-site monitoring of Peskas into…"


def test_a_file_is_read_in_memory(c):
    data = base64.b64encode(DOCUMENT.encode()).decode()
    conv = _start(c, file_name="proposal.md", file_data=data)
    assert conv["document"] == DOCUMENT and conv["title"] == conv["document_name"] == "proposal.md"
    assert conv["turns"][0]["brought"] == "proposal.md"


def test_a_message_or_one_bounded_draft(c):
    assert c.post("/conversations", json={}).status_code == 422
    assert c.post("/conversations", json={"text": DOCUMENT, "item": IDEA}).status_code == 422
    assert c.post("/conversations", json={"text": "  "}).status_code == 422
    assert c.post("/conversations", json={"text": "x" * 200_001}).status_code == 413
    assert c.post("/conversations", json={"file_name": "a.md", "file_data": "not base64!"}).status_code == 422


def test_an_idea_is_consulted_about_by_whoever_may_open_it(make_client, auth, kb):
    store, _ = kb
    store._insert("items", [_doc(Item(id=IDEA, owner="user_ana", state=State.PRIVATE, visibility="private",
                                      kind="idea", title="Peskas idea", text=DOCUMENT))])
    c = make_client(_backends(kb))
    conv = _start(c, item=IDEA)
    assert conv["item"] == IDEA and conv["title"] == "Peskas idea" and conv["document"] == DOCUMENT
    assert c.post("/conversations", json={"item": IDEA}, headers=auth(role="admin", user="user_admin")).status_code == 404
    assert c.post("/conversations", json={"item": DOC}).status_code == 409


@pytest.mark.parametrize("who", [dict(user="user_bea"), dict(role="admin", user="user_admin")])
def test_no_one_else_reaches_a_conversation_admins_included(c, auth, who):
    conv = _start(c)
    other = auth(**who)
    assert c.get("/conversations", headers=other).json() == []
    assert c.get(f"/conversations/{conv['id']}", headers=other).status_code == 404
    assert c.post(f"/conversations/{conv['id']}/turns", json={"message": "And then?"}, headers=other).status_code == 404
    assert c.delete(f"/conversations/{conv['id']}", headers=other).status_code == 404
    assert len(c.get(f"/conversations/{conv['id']}").json()["turns"]) == 1


def test_the_owner_deletes_it_for_good(c):
    conv = _start(c)
    assert c.delete(f"/conversations/{conv['id']}").status_code == 204
    assert c.get(f"/conversations/{conv['id']}").status_code == 404 and c.get("/conversations").json() == []


def test_the_draft_never_reaches_the_knowledge_base_or_the_cost_log(c, kb):
    store, _ = kb
    before = {k: len(store.data[k]) for k in ("items", "passages", "things", "links")}
    _start(c)
    _start(c, message=ASK)
    assert {k: len(store.data[k]) for k in before} == before
    assert "secret" not in c.get("/cost").text and ASK not in c.get("/cost").text


@pytest.mark.parametrize("body", [{"text": DOCUMENT}, {"message": DOCUMENT}])
def test_a_failed_reply_says_so_without_the_text(make_client, kb, body):
    b = _backends(kb)

    class Broken:
        def json(self, *args, **kw):
            raise RuntimeError(f"model choked on {DOCUMENT}")

        cited = json

    b.claude = Broken()
    r = make_client(b).post("/conversations", json=body)
    assert r.status_code == 500 and "secret" not in r.text and "traceback" not in r.text
    assert r.json() == {"error": "WDB could not reply this time. Try again."}


def test_a_turn_kept_in_the_old_wire_form_comes_back_in_todays(c, kb):
    """Turns kept before citations carried their type are re-encoded when read (wdb_contract.wire)."""
    conv = _start(c, message=ASK)
    old = {"question": "q", "verdict": "GROUNDED", "routes": [], "unanswered_detail": [], "claims": [
        {"mode": "A", "text": "WorldFish —runs→ Peskas", "citations": [
            {"source_file": "p.pdf", "note": "", "locator": "WorldFish --runs--> Peskas", "confidence": "EXTRACTED"}]}]}
    kb[0].add_turn("user_ana", conv["id"], Turn(message="before", asked=[old]))
    cite = c.get(f"/conversations/{conv['id']}").json()["turns"][-1]["asked"][0]["claims"][0]["citations"][0]
    assert (cite["type"], cite["subject"], cite["relation"], cite["object"]) == ("A", "WorldFish", "runs", "Peskas")
    assert "locator" not in cite



SHORT_IDEA = "Idea: SMS price signals for fish traders from Peskas data. Anything to build on?"
LONG_ASK = "What has Peskas recorded at landing sites in Mozambique, " + "and in which districts, " * 30 + "since 2020?"
ADVISORY_ASK = "We want to hand over Peskas to African stakeholders with an AI environment. Is it feasible?"
OFF_DOMAIN_ASK = "Could we build an AI sandbox for Oslo buses?"


def test_an_idea_written_in_the_box_is_read_as_the_draft_whatever_its_length(make_client, kb):
    c = make_client(memory_backends(kb, routes={ASK: ROUTE, SHORT_IDEA: ROUTE, LONG_ASK: ROUTE},
                                    kinds={SHORT_IDEA: "draft", LONG_ASK: "question"}, asks={SHORT_IDEA: [ASK]},
                                    written={ASK: [{"text": "Peskas records catch.",
                                                    "citations": [{"index": 0, "cited_text": QUOTE}]}]},
                                    replies={SHORT_IDEA: REPLY}))
    conv = _start(c, message=SHORT_IDEA)
    (t,) = conv["turns"]
    assert conv["document"] == SHORT_IDEA and conv["document_name"] == "Idea: SMS price signals for fish traders from Peskas data.…"
    assert t["message"] == SHORT_IDEA and t["reply"]["notice"].startswith("Read as")
    # A long question stays a question: answered as Ask answers it, no draft.
    conv = _start(c, message=LONG_ASK)
    assert conv["document"] == "" and conv["turns"][0]["reply"] == {}
    # Later in a conversation with no draft, an idea becomes its draft; once it has one, a message is a message.
    t = _turn(c, conv, message=SHORT_IDEA).json()
    assert t["reply"]["notice"] and c.get(f"/conversations/{conv['id']}").json()["document"] == SHORT_IDEA
    assert _turn(c, conv, message=SHORT_IDEA).json()["reply"]["notice"] == ""


def test_an_advisory_message_consults_the_kb_or_refuses_when_nothing_connects(make_client, kb):
    c = make_client(memory_backends(kb, routes={ASK: ROUTE},
                                    kinds={ADVISORY_ASK: "consult", OFF_DOMAIN_ASK: "consult"},
                                    asks={ADVISORY_ASK: [ASK], OFF_DOMAIN_ASK: []},
                                    written={ASK: [{"text": "Peskas records catch.",
                                                    "citations": [{"index": 0, "cited_text": QUOTE}]}]},
                                    replies={ADVISORY_ASK: REPLY, OFF_DOMAIN_ASK: REPLY}))
    conv = _start(c, message=ADVISORY_ASK)
    (t,) = conv["turns"]
    assert conv["document"] == "" and t["brought"] is None
    assert t["reply"]["notice"].startswith("Checked the knowledge base")
    assert [p["type"] for p in t["reply"]["parts"]] == ["claim", "advice"]
    # Because no draft was attached, a real draft can still be brought later in the conversation.
    assert _turn(c, conv, text=DOCUMENT).status_code == 200

    # Zero connection to the KB: honest refusal, no advice.
    off = _start(c, message=OFF_DOMAIN_ASK)
    (ot,) = off["turns"]
    assert ot["reply"] == {} and ot["asked"][0]["verdict"] == "UNGROUNDED"


def test_turn_cost_is_captured_across_threads_persisted_and_omitted_on_replay(make_client, kb):
    from cost_sim.tracker import CostLog

    # Replay without tracked calls records cost=None.
    replay_c = make_client(_backends(kb))
    conv = _start(replay_c, message=ASK)
    assert conv["turns"][0]["cost"] is None

    # A Claude adapter that logs usage into the app's CostLog (as TrackingClient does in live mode),
    # including inside consult.turn()'s ThreadPoolExecutor worker threads.
    b = _backends(kb)
    inner = b.claude
    client = make_client(b)
    log: CostLog = client.app.state.cost_log

    class RecordingClaude:
        def json(self, job, key, **sent):
            log.record(slot=job, model="claude-opus-5-5", in_tok=1000, out_tok=200)
            return inner.json(job, key, **sent)

        def cited(self, job, key, **sent):
            log.record(slot=job, model="claude-opus-5-5", in_tok=2000, out_tok=500, cache_read=1000)
            return inner.cited(job, key, **sent)

    b.claude = RecordingClaude()

    # Unrelated processing call outside the turn must not enter the turn's cost.
    log.record(slot="describe", model="claude-opus-5-5", in_tok=5000, out_tok=500)

    started = _start(client, message=ASK)
    cost0 = started["turns"][0]["cost"]
    # consult_kind + route + passages = 3 calls (unrelated describe call excluded)
    assert cost0 is not None and cost0["calls"] == 3 and cost0["usd"] > 0
    assert cost0["in_tok"] == 4000 and cost0["out_tok"] == 900 and cost0["cache_read"] == 1000

    # Follow-up turn runs consult_kind + consult_plan + ThreadPoolExecutor(route + passages) + consult_compose = 5 calls.
    t1 = _turn(client, started, message="And then?").json()
    cost1 = t1["cost"]
    assert cost1 is not None and cost1["calls"] == 5 and cost1["usd"] > cost0["usd"]

    # Reloading the conversation returns the persisted per-turn costs.
    reloaded = client.get(f"/conversations/{started['id']}").json()
    assert [t["cost"] for t in reloaded["turns"]] == [cost0, cost1]


def test_voyage_embedder_and_reranker_record_into_cost_log(monkeypatch):
    from cost_sim.tracker import CostLog, capture_calls
    from wdb_process import embed
    from wdb_process.embed import VoyageEmbedder, VoyageReranker

    def fake_post(url, key_env, body):
        if url.endswith("/embeddings"):
            return {"data": [{"index": 0, "embedding": [0.1, 0.2]}], "usage": {"total_tokens": 1000}}
        return {"data": [{"index": 0, "relevance_score": 0.9}], "usage": {"total_tokens": 2000}}

    monkeypatch.setattr(embed, "_post", fake_post)
    log = CostLog()
    with capture_calls() as turn_recs:
        assert VoyageEmbedder(cost_log=log)(["hello"], query=True) == [[0.1, 0.2]]
        assert VoyageReranker(cost_log=log)("q", ["doc"]) == [0.9]
    assert [r.slot for r in turn_recs] == ["embed", "rerank"]
    assert round(sum(r.cost_usd for r in turn_recs), 7) == round(1000 / 1e6 * 0.12 + 2000 / 1e6 * 0.05, 7)

