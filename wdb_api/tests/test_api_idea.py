"""``POST /ideas/{id}/check`` (T27): four sections, each the §6 contract; only someone who may open
the idea can check it, and only once WDB has read it."""

from wdb_answer.fixtures import DOC, memory_backends, memory_kb
from wdb_store.models import Item, Link, State
from wdb_store.store import _doc

IDEA = "i" * 32


def _kb(state=State.PRIVATE):
    store, files = memory_kb()
    store._insert("items", [_doc(Item(id=IDEA, owner="user_ana", state=state, visibility="private",
                                      kind="idea", title="Count fishers in Mozambique", text="x"))])
    if state is State.PRIVATE:
        store.add_links(IDEA, [Link(subject=IDEA, relation="about", object="mz", quote="Mozambique",
                                    rule_version=1, basis="extracted", model="m")])
    return store, files


def test_the_owner_gets_four_sections_in_the_answer_contract(make_client):
    r = make_client(memory_backends(_kb())).post(f"/ideas/{IDEA}/check")
    assert r.status_code == 200
    sections = {s["key"]: s["answer"] for s in r.json()["sections"]}
    assert list(sections) == ["before", "datasets", "people", "gaps"]
    assert all({"claims", "verdict", "unanswered_detail"} <= set(a) for a in sections.values())
    assert sections["datasets"]["unanswered_detail"][0]["code"] == "NO_RELATIONSHIP"  # no dataset is about Mozambique
    assert sections["gaps"]["unanswered"] == []      # Mozambique is in other items


def test_another_user_cannot_check_a_private_idea(make_client, auth):
    c = make_client(memory_backends(_kb()))
    assert c.post(f"/ideas/{IDEA}/check", headers=auth(user="user_bea")).status_code == 404


def test_only_a_read_idea_is_checked(make_client):
    c = make_client(memory_backends(_kb(State.PROCESSING)))
    assert c.post(f"/ideas/{IDEA}/check").status_code == 409
    assert c.post(f"/ideas/{DOC}/check").status_code == 409
