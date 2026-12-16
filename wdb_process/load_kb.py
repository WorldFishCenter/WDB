"""Load today's knowledge base into the new core, once (task T19, architecture §12 step 3):

    WDB_KB=<knowledge base> uv run --env-file <checkout>/.env python -m wdb_process.load_kb \\
        --uri <Atlas URI naming the database> --owner <owner's Clerk user id> [--bucket wdb-kb]

Every original file and overview note goes through receive, :func:`wdb_process.process` and
approval, so each item ends ``org`` with the owner as its contributor (owner decision §9.3). An
item's curated companion note (``_dict.md``, ``_context.md``) is imported once as its starting
description: the note's summary and, for a table, each column's meaning. Without ``--bucket`` the
files stay in memory, for a trial on Atlas Local. Safe to rerun: an item already loaded is picked up
where it stopped.

Claude's describe and extract answers are saved by model and content hash under ``<KB>/.load/``, so
a second load (the real one, after the trial) pays only for matching, whose answers name the
database's own thing ids. Prints aggregate numbers only, plus each failed file's reason.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.request
from collections import Counter
from pathlib import Path

from wdb_paths import KB_ROOT
from wdb_store import gate
from wdb_store.files import GcsFiles, MemoryFiles
from wdb_store.models import Item, State
from wdb_store.store import MongoStore, Store

from . import process
from .describe import LiveDescriber
from .embed import VoyageEmbedder
from .extract import LiveExtractor
from .receive import content_hash, receive
from .things import LiveMatcher, connection_checks

NOTE = re.compile(r"_(dict|context)\.md$")
COLUMN = re.compile(r"^- `?([^`:\n]+?)`?: (.+?)(?: — .*)?$", re.M)
PAUSE = 2.0  # seconds after each item, so Atlas Search sees its things before the next item matches
APPROVAL = "Loaded from the existing knowledge base (T19, owner decision §9.3)."


def corpus(kb: Path) -> list[Path]:
    """The originals and overview notes: every file except companion notes, hidden files and
    graphify's output."""
    return sorted(p for p in kb.rglob("*") if p.is_file() and not NOTE.search(p.name)
                  and not any(part.startswith(".") or part == "graphify-out"
                              for part in p.relative_to(kb).parts))


def note_for(path: Path) -> Path | None:
    return next((n for kind in ("_dict.md", "_context.md")
                 if (n := path.with_name(path.stem + kind)).exists()), None)


def _section(text: str, name: str) -> str:
    m = re.search(rf"^## {name}[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


def parse_note(text: str) -> tuple[str, dict[str, str]]:
    """A companion note's summary and its column meanings (``- name: meaning — value domain``)."""
    meanings = {m[1].strip(): m[2].strip() for m in COLUMN.finditer(_section(text, "Columns"))}
    return _section(text, "Summary"), meanings


class Saved:
    """A live caller whose answers are saved by model and content hash, so each runs once."""

    def __init__(self, live, path: Path) -> None:
        self.live, self.path = live, path
        self.saved = json.loads(path.read_text()) if path.exists() else {}

    def __call__(self, model: str, h: str, prompt: str) -> tuple[dict, str]:
        key = f"{model} {h}"
        if key not in self.saved:
            self.saved[key] = list(self.live(model, h, prompt))
            self.path.write_text(json.dumps(self.saved, ensure_ascii=False))
        answer, served_by = self.saved[key]
        return answer, served_by


class Curated:
    """Claude's description with the item's curated note imported over it: the note's summary, and
    its column meanings (a column the note does not cover keeps Claude's)."""

    def __init__(self, describer, notes: dict[str, Path]) -> None:
        self.describer, self.notes = describer, notes  # content hash → note

    def __call__(self, model: str, h: str, prompt: str) -> tuple[dict, str]:
        result, served_by = self.describer(model, h, prompt)
        if h in self.notes:
            summary, meanings = parse_note(self.notes[h].read_text())
            columns = {c["name"]: c["meaning"] for c in result["columns"]} | meanings
            result = {**result, "summary": summary or result["summary"],
                      "columns": [{"name": n, "meaning": m} for n, m in columns.items()]}
        return result, served_by


def upload(files, item: Item, name: str, data: bytes) -> None:
    """Upload an original the way the browser does: to the upload URL opened for that one path."""
    url = files.upload_url(item.id, name, content_type="application/octet-stream", size=len(data))
    if isinstance(files, MemoryFiles):
        files.put(url, data)
        return
    req = urllib.request.Request(url, data=data, method="PUT",
                                 headers={"Content-Type": "application/octet-stream"})
    urllib.request.urlopen(req, timeout=300).close()


def load(store: Store, files, owner: str, kb: Path, describer, extractor, matcher, embedder,
         pause: float = PAUSE) -> list[tuple[Path, Item]]:
    """Each file to ``org``, or ``failed`` with the reason. Moves only through :func:`gate.apply`."""
    paths = corpus(kb)
    notes = {}
    for p in paths:
        if n := note_for(p):
            notes[content_hash(p.read_bytes())] = n
    describer = Curated(describer, notes)
    out = []
    for path in paths:
        data = path.read_bytes()
        item, new = receive(store, owner, name=path.name, file_hash=content_hash(data), share=True)
        if new or isinstance(files, MemoryFiles):  # memory starts empty on every run
            upload(files, item, path.name, data)
        if item.state is State.FAILED:
            item = gate.apply(store, item.id, "retry", by=gate.Caller(owner))
        if item.state is State.PROCESSING:
            if isinstance(files, MemoryFiles):  # its derived files went with the last run's memory
                store.update_item(item.id, {"steps": {}})
            item = process(store, files, item.id, describer, embedder, extractor, matcher)
            time.sleep(pause)
        if item.state is State.PENDING:
            note = notes.get(item.content_hash)
            item = gate.apply(store, item.id, "approve", by=gate.Caller(owner, admin=True),
                              note=APPROVAL + (f" Description imported from {note.name}." if note else ""))
        out.append((path, item))
    return out


def report(store: Store, loaded: list[tuple[Path, Item]]) -> dict:
    states = Counter(item.state.value for _, item in loaded)
    failed = {path.name: item.history[-1].note for path, item in loaded if item.state is State.FAILED}
    things = store.all_things()
    links = store.all_links()
    about = [link for link in links if link.relation == "about"]
    dropped = Counter()
    merges = Counter()
    for _, item in loaded:
        dropped.update(item.steps.get("things", {}).get("dropped", {}))
        merges.update(m.method for m in store.merges(item.id))
    names = Counter((t.category, t.name.casefold()) for t in things)
    checks = connection_checks(store)
    return {
        "items": len(loaded), "states": dict(states), "failed": failed,
        "things": len(things), "things_by_category": dict(Counter(t.category for t in things)),
        "links": len(links), "about_links": len(about), "relations": len(links) - len(about),
        "relations_by_basis": dict(Counter(link.basis for link in links if link.relation != "about")),
        "merges": dict(merges), "dropped": dict(dropped),
        "things_sharing_a_name": sum(n > 1 for n in names.values()),
        "checks": checks,
        "checks_pass": {"shared_codes": checks["shared_codes"] == 0,
                        "things_connecting_items": checks["things_connecting_items"] > 33,
                        "shape_links": checks["shape_links"] == 0},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--uri", required=True, help="Atlas URI; its path names the database")
    ap.add_argument("--owner", required=True, help="the owner's Clerk user id")
    ap.add_argument("--bucket", help="upload originals to this GCS bucket (default: in memory)")
    args = ap.parse_args()

    store = MongoStore(args.uri)
    embedder = VoyageEmbedder()
    store.ensure_indexes()
    if not any(True for c in store.collections.values() for _ in c.list_search_indexes()):
        store.ensure_search_indexes(embedder.dimensions)
    store.wait_for_search()
    saved = KB_ROOT / ".load"
    saved.mkdir(exist_ok=True)
    loaded = load(store, GcsFiles(args.bucket) if args.bucket else MemoryFiles(), args.owner, KB_ROOT,
                  Saved(LiveDescriber(), saved / "describe.json"),
                  Saved(LiveExtractor(), saved / "extract.json"), LiveMatcher(), embedder)
    print(json.dumps(report(store, loaded) | {"voyage_tokens": embedder.tokens}, indent=1))


if __name__ == "__main__":
    main()
