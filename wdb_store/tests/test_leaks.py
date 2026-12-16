"""User A's private material never reaches anyone else, in any scope, at any point in its life."""

import pytest

from wdb_store import gate
from wdb_store.gate import Caller
from wdb_store.models import Link, Passage, Thing

A, B = "user_a", "user_b"
ADMIN = Caller("admin_1", admin=True)
OTHERS = (B, ADMIN.user)  # an admin's answers are scoped like anyone's
SCOPES = ("org", "mine", "both")


def _seed(store, owner, **fields):
    """An item with one passage, one thing only it names, and the link between them."""
    item = gate.receive(owner, title="t", content_hash="h", **fields)
    store.add_item(item)
    thing = Thing(rule_version=1, category="person", name=f"named only by {owner}")
    store.add_things([thing])
    store.add_passages(item.id, [Passage(rule_version=1, text="private words")])
    store.add_links(item.id, [Link(rule_version=1, subject=item.id, relation="about",
                                   object=thing.id, basis="extracted", model="m")])
    return item, thing


def _seen(store, user, scope):
    """Every record ``user`` can read in ``scope``, by collection."""
    return {
        "items": {r.id for r in store.items(user, scope)},
        "passages": {r.item for r in store.passages(user, scope)},
        "things": {r.id for r in store.things(user, scope)},
        "links": {r.item for r in store.links(user, scope)},
    }


def _nobody_else_sees(store, item, thing):
    for user in OTHERS:
        for scope in SCOPES:
            seen = _seen(store, user, scope)
            assert item.id not in seen["items"] | seen["passages"] | seen["links"], (user, scope)
            assert thing.id not in seen["things"], (user, scope)


def test_a_private_item_reaches_no_one_else_until_approved(store):
    item, thing = _seed(store, A)
    owner = Caller(A)

    # processing: hidden even from its owner's answers
    _nobody_else_sees(store, item, thing)
    assert _seen(store, A, "mine")["passages"] == set()

    for action, by, note in [("ready", None, None), ("share", owner, None),
                             ("return", ADMIN, "needs a date"), ("share", owner, None)]:
        gate.apply(store, item.id, action, by=by, note=note)
        _nobody_else_sees(store, item, thing)
        mine = _seen(store, A, "mine")
        assert item.id in mine["items"] & mine["passages"] & mine["links"]
        assert thing.id in mine["things"]
        assert _seen(store, A, "org")["passages"] == set()

    gate.apply(store, item.id, "approve", by=ADMIN)
    for user in OTHERS:
        assert _seen(store, user, "mine")["passages"] == set()
        for scope in ("org", "both"):
            seen = _seen(store, user, scope)
            assert item.id in seen["items"] & seen["passages"] & seen["links"]
            assert thing.id in seen["things"]

    gate.apply(store, item.id, "retire", by=ADMIN)
    for user in (A, *OTHERS):
        for scope in SCOPES:
            seen = _seen(store, user, scope)
            assert item.id not in seen["items"] | seen["passages"] | seen["links"]


def test_a_failed_item_is_hidden_from_everyone(store):
    item, thing = _seed(store, A)
    gate.apply(store, item.id, "fail", by=None, note="unreadable PDF")
    _nobody_else_sees(store, item, thing)
    assert _seen(store, A, "both")["passages"] == set()


def test_a_private_link_to_an_organisation_thing_stays_private(store):
    shared_thing = Thing(rule_version=1, category="place", name="a shared place")
    store.add_things([shared_thing])
    org_item = gate.receive("user_c", share=True, content_hash="c")
    store.add_item(org_item)
    store.add_links(org_item.id, [Link(rule_version=1, subject=org_item.id, relation="about",
                                       object=shared_thing.id, basis="extracted", model="m")])
    gate.apply(store, org_item.id, "ready", by=None)
    gate.apply(store, org_item.id, "approve", by=ADMIN)

    private_item = gate.receive(A, content_hash="a")
    store.add_item(private_item)
    store.add_links(private_item.id, [Link(rule_version=1, subject=private_item.id, relation="about",
                                           object=shared_thing.id, basis="extracted", model="m")])
    gate.apply(store, private_item.id, "ready", by=None)

    assert shared_thing.id in _seen(store, B, "org")["things"]
    for scope in SCOPES:
        assert private_item.id not in _seen(store, B, scope)["links"]
    assert private_item.id in _seen(store, A, "mine")["links"]


@pytest.mark.parametrize("match", [{"owner": A}, {"visibility": "private"}, {"item": "x"}])
def test_a_callers_match_narrows_the_scope_never_widens_it(store, match):
    item, _ = _seed(store, A)
    gate.apply(store, item.id, "ready", by=None)
    if "item" in match:
        match = {"item": item.id}
    for scope in SCOPES:
        assert store.passages(B, scope, **match) == []
