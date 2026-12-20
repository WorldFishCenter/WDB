"""The weekly freshness check (roadmap T50): ask each link and GitHub item's source whether it changed,
cheaply (GitHub's last push; an HTTP ETag or Last-Modified; else the content hash). An unchanged
source costs no model call; a changed one becomes the item's new version (gate ``refresh``) and is
read again through the normal pipeline.

``python -m wdb_process.refresh`` asks every source and changes nothing: what would be read again,
and what that would cost.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Literal

from wdb_store import gate
from wdb_store.files import object_path
from wdb_store.models import Item
from wdb_store.store import Store

from .receive import Unreadable, _get, content_hash, fetch

Outcome = Literal["unchanged", "changed", "failed"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def version_name(name: str, h: str) -> str:
    """The stored name of a new version's file, from its content hash: ``report.3f9a1c2b7d4e.pdf``.
    An original is never overwritten, and the same content always has the same name."""
    p = PurePosixPath(name)
    return f"{p.stem}.{h.removeprefix('sha256:')[:12]}{p.suffix}"


def is_version_name(name: str, h: str) -> bool:
    """True when ``name`` carries the content-hash suffix produced by :func:`version_name`."""
    return name.rsplit(".", 1)[0].endswith("." + h.removeprefix("sha256:")[:12])


def display_name(name: str, h: str) -> str:
    """Strip the version hash suffix from a stored file name so downloads save under the original
    name (``report.3f9a1c2b7d4e.pdf`` → ``report.pdf``)."""
    return name.replace("." + h.removeprefix("sha256:")[:12], "", 1)


def check(item: Item, get=None) -> dict | None:
    """What the item's link serves now, if it changed since WDB read it (``fetch``'s dict, with its
    ``hash``); None when it did not. Raises :class:`Unreadable` when the link cannot be fetched."""
    got = fetch(item.url, get or _get, item)
    if got is not None:
        got["hash"] = content_hash(got["text"].encode() if "text" in got else got["data"])
    return got


def refresh(store: Store, files, item_id: str, get=None) -> Outcome | None:
    """Check one item's link. Changed: the new content becomes its current version and the item is
    being read (the caller queues it). None when the item is no longer a link item in use."""
    item = store.get_item(item_id)
    if item is None or not item.url or item.state not in gate.READ:
        return None
    at = _now()
    try:
        got = check(item, get)
    except Unreadable as e:
        store.update_item(item.id, {"refresh": {"at": at, "outcome": "failed", "note": str(e)}})
        return "failed"
    source = {"source_date": got and got.get("date"), "etag": got and got.get("etag") or ""}
    if got is None or got["hash"] == item.content_hash:
        # The source's date may move on with the content unchanged (a push outside the README, say).
        store.update_item(item.id, {"refresh": {"at": at, "outcome": "unchanged"}, **(source if got else {})})
        return "unchanged"
    content = {**source, "content_hash": got["hash"], "refresh": {"at": at, "outcome": "changed"}}
    if "text" in got:
        content |= {"text": got["text"], "file": None}
    else:
        name = version_name(got["name"], got["hash"])
        if not files.exists(item.id, name):  # the source went back to a version WDB kept
            files.save(item.id, name, got["data"])
        content |= {"text": None, "file": object_path(item.id, name)}
    try:
        gate.apply(store, item.id, "refresh", by=None, content=content)
    except gate.GateError:  # moved (deleted, say) while it was checked
        return None
    return "changed"


# ---- the estimate ----

# What reading one item again costs, from its text: describe and extract each read it (Opus 5.5,
# $4/M in, $20/M out), plus their instructions and answers and a match call. ponytail: a rough
# per-character rate; read the cost report (RUNNING.md) after a week of real refreshes.
PER_MILLION_CHARS = 2 * 4.00 / 4   # two reads, ~4 characters a token
PER_ITEM = 0.15                    # instructions, answers (~4k tokens out), match, embeddings
MAX_CHARS = 400_000                # describe and extract read at most this much (describe.MAX_CHARS)


def estimate(size: int) -> float:
    return PER_ITEM + min(size, MAX_CHARS) / 1e6 * PER_MILLION_CHARS


def main() -> None:
    import os
    from collections import Counter

    from wdb_store.store import MongoStore

    store = MongoStore(os.environ["WDB_MONGODB_URI"])
    outcomes: Counter = Counter()
    cost = 0.0
    for item_id in store.linked_items():
        item = store.get_item(item_id)
        try:
            got = check(item)
        except Unreadable as e:
            outcomes["failed"] += 1
            print(f"failed     {item.url}: {e}")
            continue
        if got is None or got["hash"] == item.content_hash:
            outcomes["unchanged"] += 1
            continue
        outcomes["changed"] += 1
        cost += estimate(len(got["text"]) if "text" in got else len(got["data"]))
        print(f"changed    {item.url}")
    print(f"\n{sum(outcomes.values())} links checked: {outcomes['unchanged']} unchanged, "
          f"{outcomes['changed']} changed, {outcomes['failed']} failed.")
    print(f"Reading the changed ones again would cost about ${cost:.2f}.")


if __name__ == "__main__":
    main()
