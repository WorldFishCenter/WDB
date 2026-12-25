import pytest

from wdb_store import gate
from wdb_store.gate import Caller
from wdb_store.models import Link, Merge, Thing
from wdb_store.page import item_page

ANA, BEA, ADMIN = Caller("ana"), Caller("bea"), Caller("root", admin=True)


def _shared(store):
    """ana's item about her private Peskas Kenya, one name merged, shared and waiting for review."""
    item = gate.receive(ANA.user)
    store.add_item(item)
    t = Thing(rule_version=1, category="project", name="Peskas Kenya", owners=[ANA.user], visibility="private")
    store.add_things([t])
    store.replace_links(item.id, [Link(rule_version=1, subject=item.id, relation="about", object=t.id,
                                       basis="extracted", model="m")])
    store._insert("merges", [Merge(item=item.id, thing=t.id, mention={"name": "PK"}, method="name",
                                   rule_version=1, at="t", aliases=[], codes=[]).model_dump(mode="json")])
    gate.apply(store, item.id, "ready", by=None)
    gate.apply(store, item.id, "share", by=ANA)
    return item.id, t.id


def test_an_item_the_reader_may_not_open_reads_as_one_that_does_not_exist(store):
    item_id, _ = _shared(store)
    for missing in (item_id, "0" * 32):
        with pytest.raises(LookupError, match="No such item"):
            item_page(store, BEA, missing)


def test_the_admin_reads_a_pending_items_links_and_things_and_alone_its_merges(store):
    item_id, thing_id = _shared(store)
    review = item_page(store, ADMIN, item_id)  # no scope holds ana's private links for the admin
    assert [lk.object for lk in review.links] == [thing_id] and [t.id for t in review.things] == [thing_id]
    assert review.can.merges and [m.thing for m in review.merges] == [thing_id]

    own = item_page(store, ANA, item_id)
    assert [t.id for t in own.things] == [thing_id] and (own.can.merges, own.merges) == (False, [])

    gate.apply(store, item_id, "approve", by=ADMIN)  # approved, a wrong merge is still undone from its page
    assert len(item_page(store, ADMIN, item_id).merges) == 1 and item_page(store, BEA, item_id).merges == []
