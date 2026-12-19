import subprocess
from pathlib import Path

import pytest

from wdb_store import gate
from wdb_store.gate import Caller, GateError
from wdb_store.models import Link, State as S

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


# Who may do what, by state: (edit, share, review, consult, delete, restore, erase) for an idea, as
# its owner, an admin and another reader see it. Derived by the gate from TRANSITIONS and EDITABLE;
# the page shows it.
ALLOWED = {  #           owner                          admin                          other
    S.PROCESSING: ("0000100", "0000100", "0000000"),
    S.FAILED:     ("0000100", "0000100", "0000000"),
    S.PRIVATE:    ("1101100", "0000100", "0000000"),
    S.PENDING:    ("1001100", "1010100", "0000000"),
    S.RETURNED:   ("1101100", "0000100", "0000000"),
    S.ORG:        ("0001100", "1001100", "0001000"),
    S.RETIRED:    ("0000100", "0000100", "0000000"),
    S.DELETED:    ("0000000", "0000011", "0000000"),
}


@pytest.mark.parametrize("state", list(S))
def test_what_each_reader_may_do_in_each_state(state):
    idea = gate.receive(OWNER.user, kind="idea").model_copy(update={"state": state})
    for by, expected in zip((OWNER, ADMIN, Caller("other")), ALLOWED[state]):
        a = gate.allowed(idea, by)
        assert (a.edit, a.share, a.review, a.consult, a.delete, a.restore, a.erase) == tuple(
            c == "1" for c in expected), (state, by)
    assert not gate.allowed(idea.model_copy(update={"kind": "note"}), OWNER).consult


@pytest.mark.parametrize("state", list(S))
def test_an_admin_removes_any_link_and_an_editor_only_a_curated_one(state):
    item = gate.receive(OWNER.user).model_copy(update={"state": state})
    found, curated = (Link(rule_version=1, subject="a", relation="r", object="b", basis=b, model="")
                      for b in ("extracted", "curated"))
    assert gate.can_remove_link(item, found, ADMIN) and gate.can_remove_link(item, curated, ADMIN)
    assert not gate.can_remove_link(item, found, OWNER)
    assert gate.can_remove_link(item, curated, OWNER) == gate.can_edit(item, OWNER)


def test_a_deletion_records_who_and_only_an_admin_restores_the_state_it_left(store):
    item_id = _item(store)
    gate.apply(store, item_id, "ready", by=None)
    gate.apply(store, item_id, "share", by=OWNER)
    item = gate.apply(store, item_id, "delete", by=OWNER)
    assert (item.state, item.visibility, item.history[-1].actor) == (S.DELETED, "hidden", "owner_1")
    for by in (OWNER, Caller("someone_else")):
        with pytest.raises(GateError) as e:
            gate.apply(store, item_id, "restore", by=by)
        assert e.value.forbidden
    with pytest.raises(GateError):
        gate.apply(store, item_id, "delete", by=ADMIN)  # already deleted
    restored = gate.apply(store, item_id, "restore", by=ADMIN)
    assert (restored.state, restored.visibility) == (S.PENDING, "private")


def test_only_the_owner_or_an_admin_deletes(store):
    item_id = _item(store)
    with pytest.raises(GateError) as e:
        gate.apply(store, item_id, "delete", by=Caller("someone_else"))
    assert e.value.forbidden
    assert gate.apply(store, item_id, "delete", by=ADMIN).history[-1].actor == "admin_1"


# ---- new versions (T50) ----

NEW = {"file": "items/" + "a" * 32 + "/report.3f9a1c2b7d4e.pdf", "content_hash": "sha256:new"}


def _in_org(store, **fields):
    item_id = _item(store, file="items/" + "a" * 32 + "/report.pdf", content_hash="sha256:old", **fields)
    for action, by in (("ready", None), ("share", OWNER), ("approve", ADMIN)):
        gate.apply(store, item_id, action, by=by)
    return item_id


def test_a_new_version_is_read_again_and_goes_back_where_the_item_was(store):
    item_id = _in_org(store)
    item = gate.apply(store, item_id, "revise", by=ADMIN, content=NEW)
    assert (item.state, item.visibility, item.file, item.content_hash) == (S.PROCESSING, "hidden", NEW["file"], "sha256:new")
    assert [(v.file, v.content_hash) for v in item.versions] == [("items/" + "a" * 32 + "/report.pdf", "sha256:old")]
    assert item.history[-1].note == gate.NOTES["revise"] and store.get_item(item_id) == item
    # Its reading fails, its owner tries again: once read, it is the organisation's again.
    gate.apply(store, item_id, "fail", by=None, note="timeout")
    gate.apply(store, item_id, "retry", by=OWNER)
    assert gate.apply(store, item_id, "ready", by=None).state is S.ORG


def test_a_returned_item_read_again_stays_returned(store):
    item_id = _item(store, file="items/" + "a" * 32 + "/r.pdf", content_hash="sha256:old")
    for action, by, note in (("ready", None, None), ("share", OWNER, None), ("return", ADMIN, "add the year")):
        gate.apply(store, item_id, action, by=by, note=note)
    gate.apply(store, item_id, "revise", by=OWNER, content=NEW)
    assert gate.apply(store, item_id, "ready", by=None).state is S.RETURNED


def test_its_owner_or_an_admin_uploads_a_new_version_of_a_file_never_another_member(store):
    item_id = _in_org(store)
    item = store.get_item(item_id)
    assert gate.allowed(item, OWNER).revise and gate.allowed(item, ADMIN).revise  # a dataset's owner keeps it current
    assert not gate.allowed(item, Caller("member_2")).revise
    with pytest.raises(GateError) as e:
        gate.apply(store, item_id, "revise", by=Caller("member_2"), content=NEW)
    assert e.value.forbidden
    assert gate.apply(store, item_id, "revise", by=OWNER, content=NEW).state is S.PROCESSING
    link = _item(store, url="https://e.org", text="x")
    gate.apply(store, link, "ready", by=None)
    assert not gate.allowed(store.get_item(link), OWNER).revise  # a link's versions are fetched
    with pytest.raises(GateError):
        gate.apply(store, link, "refresh", by=OWNER, content=NEW)  # the weekly check's move
    with pytest.raises(GateError):
        gate.apply(store, item_id, "revise", by=ADMIN)  # a new version needs its content
    with pytest.raises(GateError):
        gate.apply(store, item_id, "retire", by=ADMIN, content=NEW)


def test_the_weekly_check_asks_only_links_still_in_use(store):
    page, upload, gone = (_item(store, url="https://e.org/a", text="a"), _item(store, text="b"),
                          _item(store, url="https://e.org/c", text="c"))
    for item_id in (page, upload, gone):
        gate.apply(store, item_id, "ready", by=None)
    gate.apply(store, gone, "delete", by=OWNER)
    assert store.linked_items() == [page]
