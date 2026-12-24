"""Delete the things nothing names (T56). Reading an item again can leave things no link joins any
more, which questions and new mentions still find. ``python -m wdb_process.prune`` lists them and
changes nothing; ``--go`` saves them to the private knowledge base, then deletes them.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path


def main(argv: list[str] | None = None) -> None:
    import argparse

    from wdb_store.store import MongoStore

    ap = argparse.ArgumentParser(prog="python -m wdb_process.prune", description=__doc__)
    ap.add_argument("--go", action="store_true", help="save them, then delete them; without it, only the list")
    args = ap.parse_args(argv)
    if not (uri := os.environ.get("WDB_MONGODB_URI")):
        raise SystemExit("Needs WDB_MONGODB_URI: uv run --env-file .env python -m wdb_process.prune")
    store = MongoStore(uri)
    found = sorted(store.unnamed_things(), key=lambda d: (d["category"], d["name"].casefold()))
    for d in found:
        print(f"{d['category']}: {d['name']} ({d['_id'][:8]})")
    print(f"\n{len(found)} things nothing names.")
    if not (args.go and found):
        return
    kb = Path(os.environ.get("WDB_KB") or Path(__file__).resolve().parents[1] / "knowledge_base")
    path = kb / ".backups" / f"{date.today()}-unnamed-things.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found, ensure_ascii=False))
    try:
        gone = store.drop_unnamed_things([d["_id"] for d in found])
    except ValueError as e:
        raise SystemExit(str(e)) from e
    print(f"Saved to {path}; deleted {len(gone)}.")


if __name__ == "__main__":
    main()
