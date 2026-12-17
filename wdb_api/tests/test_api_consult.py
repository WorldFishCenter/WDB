"""``/consult`` (T31): a conversation reaches only its owner, admins included; it never enters the
knowledge base, the cost log or an error's body."""

import base64

import pytest

from wdb_answer.consult import OPENING
from wdb_answer.fixtures import DOC, QUOTE, memory_backends, memory_kb
from wdb_store.models import Item, State
from wdb_store.store import _doc

DOCUMENT = "A secret proposal: extend Peskas in Mozambique."
ASK = "What has Peskas done in Mozambique?"
IDEA = "i" * 32
ROUTE = {"modes": ["B"], "entities": [{"as_written": "Peskas", "english": "Peskas", "code": "", "category": "project"}]}
REPLY = [{"text": "Peskas records catch in Mozambique.", "citations": [{"index": 0, "cited_text": QUOTE}]},
         {"text": "\n\nAdvice: Start from its landing-site data.", "citations": []}]


def _backends(kb=None, **kw):
    kb = kb or memory_kb()
    return memory_backends(kb, routes={DOCUMENT: ROUTE, ASK: ROUTE},
                           written={ASK: [{"text": "Peskas records catch.", "citations": [{"index": 0, "cited_text": QUOTE}]}]},
                           asks={OPENING: [ASK]}, replies={OPENING: REPLY, "And then?": REPLY}, **kw)


@pytest.fixture
def kb():
    return memory_kb()


@pytest.fixture
def c(make_client, kb):
    return make_client(_backends(kb))


def _start(c, **body):
    r = c.post("/consult", json=body or {"text": DOCUMENT})
    assert r.status_code == 200, r.text
    return r.json()


def test_the_owner_starts_a_conversation_and_gets_a_cited_opening(c):
    conv = _start(c)
    (t,) = conv["turns"]
    claim, advice = t["reply"]["parts"]
    assert claim["type"] == "claim" and claim["citations"][0]["item"] == DOC
    assert advice == {"type": "advice", "text": "\n\nStart from its landing-site data."}
    assert t["asked"][-1]["question"] == ASK and "owner" not in conv
    assert c.get("/consult").json() == [{"id": conv["id"], "title": DOCUMENT, "created": conv["created"],
                                         "turns": 1}]
    r = c.post(f"/consult/{conv['id']}/turns", json={"message": "And then?"})
    assert r.status_code == 200 and r.json()["message"] == "And then?"
    assert len(c.get(f"/consult/{conv['id']}").json()["turns"]) == 2


@pytest.mark.parametrize("who", [dict(user="user_bea"), dict(role="admin", user="user_admin")])
def test_no_one_else_reaches_a_conversation_admins_included(c, auth, who):
    conv = _start(c)
    other = auth(**who)
    assert c.get("/consult", headers=other).json() == []
    assert c.get(f"/consult/{conv['id']}", headers=other).status_code == 404
    assert c.post(f"/consult/{conv['id']}/turns", json={"message": "And then?"}, headers=other).status_code == 404
    assert c.delete(f"/consult/{conv['id']}", headers=other).status_code == 404
    assert len(c.get(f"/consult/{conv['id']}").json()["turns"]) == 1


def test_the_owner_deletes_it_for_good(c):
    conv = _start(c)
    assert c.delete(f"/consult/{conv['id']}").status_code == 204
    assert c.get(f"/consult/{conv['id']}").status_code == 404 and c.get("/consult").json() == []


def test_the_document_never_reaches_the_knowledge_base_or_the_cost_log(c, kb):
    store, _ = kb
    before = {k: len(store.data[k]) for k in ("items", "passages", "things", "links")}
    _start(c)
    assert {k: len(store.data[k]) for k in before} == before
    assert c.app.state.request_log == []
    assert "secret" not in c.get("/cost").text


def test_a_failed_reply_says_so_without_the_text(make_client, kb):
    b = _backends(kb)

    def broken(*args):
        raise RuntimeError(f"model choked on {DOCUMENT}")

    b.composer = broken
    r = make_client(b).post("/consult", json={"text": DOCUMENT})
    assert r.status_code == 500 and "secret" not in r.text and "traceback" not in r.text
    assert r.json() == {"error": "WDB could not reply this time. Try again."}


def test_a_file_is_read_in_memory(c):
    data = base64.b64encode(DOCUMENT.encode()).decode()
    conv = _start(c, file_name="proposal.md", file_data=data)
    assert conv["document"] == DOCUMENT and conv["title"] == "proposal.md"


def test_one_source_and_a_bounded_document(c):
    assert c.post("/consult", json={}).status_code == 422
    assert c.post("/consult", json={"text": DOCUMENT, "item": IDEA}).status_code == 422
    assert c.post("/consult", json={"text": "  "}).status_code == 422
    assert c.post("/consult", json={"text": "x" * 200_001}).status_code == 413
    assert c.post("/consult", json={"file_name": "a.md", "file_data": "not base64!"}).status_code == 422


def test_an_idea_is_consulted_about_by_whoever_may_open_it(make_client, auth, kb):
    store, _ = kb
    store._insert("items", [_doc(Item(id=IDEA, owner="user_ana", state=State.PRIVATE, visibility="private",
                                      kind="idea", title="Peskas idea", text=DOCUMENT))])
    c = make_client(_backends(kb))
    conv = _start(c, item=IDEA)
    assert conv["item"] == IDEA and conv["title"] == "Peskas idea" and conv["document"] == DOCUMENT
    assert c.post("/consult", json={"item": IDEA}, headers=auth(role="admin", user="user_admin")).status_code == 404
    assert c.post("/consult", json={"item": DOC}).status_code == 409
