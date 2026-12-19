"""A question that opens a conversation with no draft is answered exactly as Ask answered it (T32):
each mode's answer and refusal reaches the wire, citations point to items, and a question is
answered only from what the caller may read."""

import json

from wdb_answer import answer
from wdb_answer.fixtures import DATA, DOC, QUOTE, memory_backends, memory_kb
from wdb_contract import to_wire

MOZ, BEIRA, NORWAY, PAIR = ("Que projetos operam em Moçambique?", "Average catch per trip in Beira?",
                            "What does Norway say about catch?", "How is Timor-Leste connected to Kenya?")
SQL = "SELECT COUNT(*) AS n, ROUND(AVG(catch_kg), 2) AS avg_catch_kg FROM t WHERE site = 'Beira'"


def place(name):
    return {"as_written": name, "english": name, "code": "", "category": "place"}


ROUTES = {MOZ: {"modes": ["A", "B"], "entities": [place("Moçambique")]},
          BEIRA: {"modes": ["C"], "entities": []},
          NORWAY: {"modes": ["B"], "entities": [place("Norway")]},
          PAIR: {"modes": ["A"], "entities": [place("Timor-Leste"), place("Kenya")]}}
WRITTEN = {MOZ: [{"text": "Peskas records catch in Mozambique.", "citations": [{"index": 0, "cited_text": QUOTE}]}]}
PLANS = {BEIRA: {"outcome": "query", "item": DATA, "sql": SQL, "description": "Average catch:",
                 "assumptions": [], "reason": "", "candidates": []}}


def _backends():
    return memory_backends(memory_kb(), routes=ROUTES, written=WRITTEN, plans=PLANS)


def _client(make_client):
    return make_client(_backends())


def ask(c, question, **kw):
    """The first turn of a new conversation on ``question``: its answer, as the window gets it."""
    r = c.post("/conversations", json={"message": question}, **kw)
    assert r.status_code == 200, r.text
    (turn,) = r.json()["turns"]
    assert turn["reply"] == {} and turn["brought"] is None
    (data,) = turn["asked"]
    return data


def test_a_first_question_gets_exactly_what_answer_gives(make_client):
    for q in (MOZ, BEIRA, NORWAY, PAIR):
        wire = json.loads(json.dumps(to_wire(answer(q, "user_ana", "both", _backends()))))
        assert ask(_client(make_client), q) == wire


def test_a_blended_answer_keeps_each_modes_citation_and_points_to_items(make_client):
    data = ask(_client(make_client), MOZ)
    assert data["verdict"] == "GROUNDED" and data["modes_grounded"] == ["A", "B"]
    passage = next(c for c in data["claims"] if c["mode"] == "B")["citations"][0]
    assert (passage["item"], passage["title"], passage["quote"]) == (DOC, "Peskas overview", QUOTE)
    assert all(c["citations"][0]["item"] == DOC for c in data["claims"] if c["mode"] == "A")


def test_numbers_carry_their_query_and_rows(make_client):
    data = ask(_client(make_client), BEIRA)
    (cit,) = data["claims"][0]["citations"]
    assert cit["item"] == DATA and cit["result"] == [{"n": 2, "avg_catch_kg": 3.0}]


def test_a_refusal_is_stated_with_its_code_never_back_filled(make_client):
    data = ask(_client(make_client), NORWAY)
    assert data["answered"] is False and data["claims"] == []
    assert [u["code"] for u in data["unanswered_detail"]] == ["NO_COVERAGE"]


def test_another_users_private_links_never_answer(make_client, auth):
    c = _client(make_client)
    ana = ask(c, PAIR)
    assert ana["verdict"] == "VERIFIED_NEGATIVE"            # Bob's private link is not Ana's to see
    bob = ask(c, PAIR, headers=auth(user="bob"))
    assert bob["verdict"] == "GROUNDED"


def test_a_deleted_item_never_answers_nor_reaches_the_map(make_client, auth):
    c = _client(make_client)
    admin = auth("admin", "root")
    assert c.post(f"/items/{DOC}/delete", json={}, headers=admin).status_code == 200
    data, seen = ask(c, MOZ), c.get("/graph").json()
    assert data["answered"] is False and DOC not in json.dumps(data) and QUOTE not in json.dumps(data)
    assert DOC not in json.dumps(seen) and seen["links"] == []
