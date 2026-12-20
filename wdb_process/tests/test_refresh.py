"""The weekly freshness check (T50): only a changed source is read again, as a new version of the
same item; an unchanged one costs no model call."""

import json

import pytest

from wdb_process import process
from wdb_process.claude import ReplayClaude
from wdb_process.receive import Unreadable, content_hash, receive_link
from wdb_process.refresh import refresh
from wdb_store import gate
from wdb_store.gate import Caller
from wdb_store.models import Link, State

URL = "https://e.org/peskas"
OLD, NEW = "Peskas monitors catch in Mozambique.", "Peskas monitors catch in Kenya."


def _thing(category, name, codes=()):
    return {"category": category, "name": name, "aliases": [], "codes": list(codes),
            "description": f"A {category}.", "quote": name}


class Site:
    """A web page that answers 304 when asked with its current ETag; ``asked`` keeps what each
    request asked, ``down`` makes it fail."""

    def __init__(self) -> None:
        self.text, self.etag, self.down, self.asked = OLD, '"1"', False, []

    def __call__(self, url, ask=None):
        self.asked.append(ask or {})
        if self.down:
            raise Unreadable("WDB could not fetch that link: HTTP 503.", 503)
        if (ask or {}).get("If-None-Match") == self.etag:
            raise Unreadable("WDB could not fetch that link: HTTP 304.", 304)
        return ({"content-type": "text/html", "etag": self.etag, "last-modified": "Tue, 03 Mar 2026 10:00:00 GMT"},
                f"<p>{self.text}</p>".encode())


@pytest.fixture
def run(store, files, embedder):
    """Process an item with recorded descriptions and extractions; ``run.describe_calls()`` counts
    describe model calls."""
    described = {content_hash(t.encode()): {"type": "project", "title": "Peskas", "summary": t, "authors": [],
                                            "date": "", "language": "en", "columns": []} for t in (OLD, NEW)}
    extracted = {content_hash(OLD.encode()): {"things": [_thing("project", "Peskas"),
                                                         _thing("place", "Mozambique", ["iso3166:MZ"])], "relations": []},
                 content_hash(NEW.encode()): {"things": [_thing("project", "Peskas"),
                                                         _thing("place", "Kenya", ["iso3166:KE"])], "relations": []}}
    matched = {h: {"decisions": []} for h in described}
    claude = ReplayClaude({"describe": described, "extract": extracted, "match": matched}, store=store)

    def run(item_id):
        return process(store, files, item_id, claude, embedder)
    run.describe_calls = lambda: [c for c in claude.calls if c[0] == "describe"]
    return run


@pytest.fixture
def org(store, files, run):
    """A page in the organisation, read once, with a connection a person added."""
    site = Site()
    item, _ = receive_link(store, files, "ana", URL, get=site)
    run(item.id)
    gate.apply(store, item.id, "share", by=Caller("ana"))
    gate.apply(store, item.id, "approve", by=Caller("root", admin=True))
    peskas, place = sorted(store.things("ana", "org"), key=lambda t: t.category != "project")
    store.put_curated_link(item.id, Link(rule_version=1, subject=peskas.id, relation="works in", object=place.id,
                                         basis="curated", model="", note="Its team says so.", author="root"))
    return item.id, site


def test_an_unchanged_source_is_asked_cheaply_and_costs_nothing(store, files, run, org):
    item_id, site = org
    assert refresh(store, files, item_id, get=site) == "unchanged"
    assert site.asked[-1]["If-None-Match"] == '"1"'
    assert site.asked[-1]["If-Modified-Since"] == "Tue, 03 Mar 2026 10:00:00 GMT"
    site.etag = '"2"'  # a new ETag, the same text: the content hash says nothing changed
    assert refresh(store, files, item_id, get=site) == "unchanged"
    item = store.get_item(item_id)
    assert (item.state, item.etag, item.refresh["outcome"], item.versions) == (State.ORG, '"2"', "unchanged", [])
    assert len(run.describe_calls()) == 1


def test_a_changed_source_becomes_a_new_version_of_the_same_item(store, files, run, org):
    item_id, site = org
    site.text, site.etag = NEW, '"2"'
    assert refresh(store, files, item_id, get=site) == "changed"
    item = store.get_item(item_id)
    assert (item.state, item.visibility, item.text) == (State.PROCESSING, "hidden", NEW)
    assert [v.text for v in item.versions] == [OLD]
    assert item.history[-1].note == gate.NOTES["refresh"]

    item = run(item_id)
    assert (item.state, item.as_of) == (State.ORG, "2026-03-03")  # back where it was: no new review
    found = {store.things_by_ids([lk.object])[0].name for lk in store.item_links(item_id) if lk.relation == "about"}
    assert found == {"Peskas", "Kenya"}  # what the new version says, not the old
    assert [lk.note for lk in store.item_links(item_id) if lk.basis == "curated"] == ["Its team says so."]
    texts = [p.text for p in store.passages("bea", "org", item=item_id)]  # what answers read
    assert texts and all("Kenya" in t and "Mozambique" not in t for t in texts)
    assert len(run.describe_calls()) == 2


def test_a_source_that_cannot_be_reached_is_recorded_and_the_item_stays(store, files, org):
    item_id, site = org
    site.down = True
    assert refresh(store, files, item_id, get=site) == "failed"
    item = store.get_item(item_id)
    assert (item.state, item.refresh["outcome"], item.refresh["note"]) == (State.ORG, "failed", str(Unreadable(
        "WDB could not fetch that link: HTTP 503.")))


def test_an_item_no_longer_in_use_is_not_asked(store, files, org):
    item_id, site = org
    gate.apply(store, item_id, "delete", by=Caller("ana"))
    assert refresh(store, files, item_id, get=site) is None and store.linked_items() == []
    assert site.asked == [{}]  # only the request that added it


def test_a_repository_whose_last_push_is_known_takes_one_request(store, files):
    item = gate.receive("ana", url="https://github.com/WorldFishCenter/peskas", text="Peskas", content_hash="h",
                        source_date="2026-11-02T10:00:00Z")
    store.add_item(item)
    gate.apply(store, item.id, "ready", by=None)
    asked = []

    def github(url, headers=None):
        asked.append(url)
        return {}, json.dumps({"full_name": "WorldFishCenter/peskas", "pushed_at": "2026-11-02T10:00:00Z"}).encode()

    assert refresh(store, files, item.id, get=github) == "unchanged"
    assert asked == ["https://api.github.com/repos/WorldFishCenter/peskas"]
