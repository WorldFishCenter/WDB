import subprocess
from pathlib import Path

import pytest

from wdb_store import gate
from wdb_store.gate import Caller, GateError
from wdb_store.models import State as S

OWNER = Caller("owner_1")
ADMIN = Caller("admin_1", admin=True)


def _item(store, **fields):
    item = gate.receive(OWNER.user, **fields)
    store.add_item(item)
    return item.id


def test_an_item_goes_from_upload_to_retired_with_every_move_in_its_history(store):
    item_id = _item(store)
    gate.apply(store, item_id, "ready", by=None)
    gate.apply(store, item_id, "share", by=OWNER)
    gate.apply(store, item_id, "return", by=ADMIN, note="add the year")
    gate.apply(store, item_id, "share", by=OWNER)
    gate.apply(store, item_id, "approve", by=ADMIN)
    item = gate.apply(store, item_id, "retire", by=ADMIN)

    assert store.get_item(item_id) == item
    assert [(h.state, h.actor) for h in item.history] == [
        (S.PROCESSING, "owner_1"), (S.PRIVATE, "system"), (S.PENDING, "owner_1"),
        (S.RETURNED, "admin_1"), (S.PENDING, "owner_1"), (S.ORG, "admin_1"), (S.RETIRED, "admin_1"),
    ]
    assert item.history[3].note == "add the year"


def test_sharing_at_upload_goes_straight_to_pending(store):
    item = gate.apply(store, _item(store, share=True), "ready", by=None)
    assert (item.state, item.visibility) == (S.PENDING, "private")


def test_a_failed_item_can_be_retried_by_its_owner(store):
    item_id = _item(store)
    gate.apply(store, item_id, "fail", by=None, note="timeout")
    assert gate.apply(store, item_id, "retry", by=OWNER).state is S.PROCESSING


def test_an_admin_may_approve_their_own_item(store):
    item = gate.receive(ADMIN.user, share=True)
    store.add_item(item)
    gate.apply(store, item.id, "ready", by=None)
    assert gate.apply(store, item.id, "approve", by=ADMIN).state is S.ORG


@pytest.mark.parametrize("action, by", [
    ("ready", OWNER),                    # system moves refuse any caller
    ("ready", ADMIN),
    ("share", Caller("someone_else")),   # owner moves refuse others, admins included
    ("share", ADMIN),
    ("share", None),
    ("approve", OWNER),                  # admin moves refuse members
    ("approve", None),
    ("publish", ADMIN),                  # undeclared
])
def test_the_wrong_actor_is_forbidden(store, action, by):
    item_id = _item(store)
    if action != "ready":
        gate.apply(store, item_id, "ready", by=None)
    if action == "approve":
        gate.apply(store, item_id, "share", by=OWNER)
    with pytest.raises(GateError) as e:
        gate.apply(store, item_id, action, by=by)
    assert e.value.forbidden


def test_a_move_from_the_wrong_state_is_refused(store):
    item_id = _item(store)
    gate.apply(store, item_id, "ready", by=None)
    with pytest.raises(GateError) as e:
        gate.apply(store, item_id, "approve", by=ADMIN)
    assert not e.value.forbidden
    assert store.get_item(item_id).state is S.PRIVATE


def test_returning_needs_a_reason(store):
    item_id = _item(store)
    gate.apply(store, item_id, "ready", by=None)
    gate.apply(store, item_id, "share", by=OWNER)
    with pytest.raises(GateError):
        gate.apply(store, item_id, "return", by=ADMIN)


def test_a_new_item_must_start_hidden_in_processing(store):
    item = gate.receive(OWNER.user).model_copy(update={"state": S.ORG, "visibility": "org"})
    with pytest.raises(ValueError):
        store.add_item(item)


def test_every_state_has_a_visibility():
    assert set(gate.VISIBILITY) == set(S)


def test_only_the_gate_saves_a_move():
    repo = Path(gate.__file__).parents[1]
    found = subprocess.run(["git", "grep", "-l", r"\.save_move(", "--", "*.py", ":!*/tests/*"],
                           cwd=repo, capture_output=True, text=True, check=True).stdout.split()
    assert found == ["wdb_store/gate.py"]
