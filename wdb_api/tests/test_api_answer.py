"""``POST /answer`` over the new store: each mode's answer and refusal reaches the wire, citations
point to items, and a question is answered only from what the caller may read."""

from wdb_answer.fixtures import DATA, DOC, QUOTE, memory_backends, memory_kb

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


def _client(make_client):
    return make_client(memory_backends(memory_kb(), routes=ROUTES, written=WRITTEN, plans=PLANS))


def test_a_blended_answer_keeps_each_modes_citation_and_points_to_items(make_client):
    data = _client(make_client).post("/answer", json={"question": MOZ}).json()
    assert data["verdict"] == "GROUNDED" and data["modes_grounded"] == ["A", "B"]
    passage = next(c for c in data["claims"] if c["mode"] == "B")["citations"][0]
    assert (passage["item"], passage["title"], passage["quote"]) == (DOC, "Peskas overview", QUOTE)
    assert all(c["citations"][0]["item"] == DOC for c in data["claims"] if c["mode"] == "A")


def test_numbers_carry_their_query_and_rows(make_client):
    data = _client(make_client).post("/answer", json={"question": BEIRA}).json()
    (cit,) = data["claims"][0]["citations"]
    assert cit["item"] == DATA and cit["result"] == [{"n": 2, "avg_catch_kg": 3.0}]


def test_a_refusal_is_stated_with_its_code_never_back_filled(make_client):
    data = _client(make_client).post("/answer", json={"question": NORWAY}).json()
    assert data["answered"] is False and data["claims"] == []
    assert [u["code"] for u in data["unanswered_detail"]] == ["NO_COVERAGE"]


def test_another_users_private_links_never_answer(make_client, auth):
    c = _client(make_client)
    ana = c.post("/answer", json={"question": PAIR}).json()
    assert ana["verdict"] == "VERIFIED_NEGATIVE"            # Bob's private link is not Ana's to see
    bob = c.post("/answer", json={"question": PAIR}, headers=auth(user="bob")).json()
    assert bob["verdict"] == "GROUNDED"
