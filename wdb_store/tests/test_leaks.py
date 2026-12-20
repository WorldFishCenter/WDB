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


def test_a_deleted_item_is_hidden_from_everyone_its_owner_included_until_restored(store):
    item, thing = _seed(store, A)
    owner = Caller(A)
    gate.apply(store, item.id, "ready", by=None)
    for by in (owner, ADMIN):  # deleted while private by its owner, then while approved by an admin
        gate.apply(store, item.id, "delete", by=by)
        for user in (A, *OTHERS):
            for scope in SCOPES:
                seen = _seen(store, user, scope)
                assert item.id not in seen["items"] | seen["passages"] | seen["links"], (user, scope)
        gate.apply(store, item.id, "restore", by=ADMIN)
        if by is owner:
            assert item.id in _seen(store, A, "mine")["passages"]
            _nobody_else_sees(store, item, thing)
            gate.apply(store, item.id, "share", by=owner)
            gate.apply(store, item.id, "approve", by=ADMIN)
    assert item.id in _seen(store, B, "org")["passages"]  # restored into the organisation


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


def test_a_callers_filter_narrows_the_scope_never_widens_it(store):
    item, _ = _seed(store, A)
    gate.apply(store, item.id, "ready", by=None)
    for scope in SCOPES:
        assert store.passages(B, scope, item=item.id) == []
        assert store.items(B, scope, owner=A) == []
        assert store.items(B, scope, item_id=item.id) == []
        assert store._read("passages", Passage, B, scope, {"visibility": "private"}) == []


def _private_item_about(store, owner, thing, h):
    item = gate.receive(owner, share=True, content_hash=h)
    store.add_item(item)
    store.add_links(item.id, [Link(rule_version=1, subject=item.id, relation="about",
                                   object=thing.id, basis="extracted", model="m")])
    gate.apply(store, item.id, "ready", by=None)  # → pending: still private
    return item


def test_approving_folds_a_private_thing_into_the_organisation_thing_with_its_code(store):
    """Two users each hold a private Mozambique; once both are approved, everyone reads one, and
    the second owner's private names for it are not carried over."""
    theirs = Thing(rule_version=1, category="place", name="Mozambique", codes=["iso3166:MZ"])
    mine = Thing(rule_version=1, category="place", name="Moçambique", aliases=["my private name"],
                 codes=["iso3166:MZ"])
    store.add_things([theirs, mine])
    c_item = _private_item_about(store, "user_c", theirs, "c")
    a_item = _private_item_about(store, A, mine, "a")

    gate.apply(store, c_item.id, "approve", by=ADMIN)
    assert mine.id not in _seen(store, B, "both")["things"]
    gate.apply(store, a_item.id, "approve", by=ADMIN)

    org = [t for t in store.things(B, "org") if "iso3166:MZ" in t.codes]
    assert [t.id for t in org] == [theirs.id]
    assert "my private name" not in org[0].aliases + [org[0].name]
    assert {l.object for l in store.links(B, "org", item=a_item.id)} == {theirs.id}
    folded = store.merges(a_item.id)
    assert [(m.thing, m.method, m.mention["name"]) for m in folded] == [(theirs.id, "code", "Moçambique")]


def test_a_curated_link_on_a_private_item_reaches_no_one_else_until_approved(store):
    item, thing = _seed(store, A)
    gate.apply(store, item.id, "ready", by=None)
    other = Thing(rule_version=1, category="place", name="also only A's", owners=[A])
    store.add_things([other])
    curated = Link(rule_version=1, subject=thing.id, relation="works in", object=other.id,
                   note="I was there", basis="curated", model="", author=ADMIN.user)
    store.put_curated_link(item.id, curated)

    for action, by in [(None, None), ("share", Caller(A)), ("return", ADMIN), ("share", Caller(A))]:
        if action:
            gate.apply(store, item.id, action, by=by, note="why")
        for user in OTHERS:
            for scope in SCOPES:
                assert curated.id not in {lk.id for lk in store.links(user, scope)}, (action, user, scope)
                assert other.id not in {t.id for t in store.things(user, scope)}, (action, user, scope)
        assert curated.id in {lk.id for lk in store.links(A, "mine")}

    gate.apply(store, item.id, "approve", by=ADMIN)
    assert curated.id in {lk.id for lk in store.links(B, "org")}
    assert other.id in {t.id for t in store.things(B, "org")}


def test_the_store_refuses_a_curated_link_to_a_thing_not_every_reader_may_read(store):
    """Without HTTP: a script or backfill calling the store directly cannot leak a private thing."""
    item, mine = _seed(store, A)
    gate.apply(store, item.id, "ready", by=None)
    _, theirs = _seed(store, B)
    link = Link(rule_version=1, subject=mine.id, relation="works with", object=theirs.id, note="n",
                basis="curated", model="")
    with pytest.raises(ValueError):
        store.put_curated_link(item.id, link)
    assert theirs.id not in {lk.object for lk in store.links(A, "mine")}

    gate.apply(store, item.id, "share", by=Caller(A))
    gate.apply(store, item.id, "approve", by=ADMIN)
    _, private = _seed(store, A)  # A's own, but not the organisation's
    with pytest.raises(ValueError):
        store.put_curated_link(item.id, link.model_copy(update={"object": private.id}))
