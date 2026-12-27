"""Read items' things and links again (T55). An unchanged item is never read again, so its links
stay as an older extraction found them. ``python -m wdb_process.reread ITEM_ID ...`` says what
each would cost and changes nothing; ``--go`` reads them again and says what that cost.
``--text`` first reads the file and cuts its passages again, after a change to reading (T69).
"""

from __future__ import annotations

import os
from dataclasses import replace

from wdb_store import gate

from .describe import build_prompt
from .extract import prompt
from .passages import passages
from .read import read
from .refresh import MAX_CHARS, PER_ITEM, PER_MILLION_CHARS
from .things import things


def estimate(size: int) -> float:
    """One extract read and a match call: the refresh rate counts two reads."""
    return PER_ITEM + min(size, MAX_CHARS) / 1e6 * PER_MILLION_CHARS / 2


def read_text_again(store, files, item_id: str, embedder) -> None:
    """A document's text and passages again; its description, which people may have edited, stays."""
    item = store.get_item(item_id)
    store.update_item(item_id, {"steps": {k: v for k, v in item.steps.items() if k not in ("read", "passages")}})
    read(store, files, item_id)
    passages(store, files, item_id, embedder)


def main(argv: list[str] | None = None) -> None:
    import argparse

    from cost_sim.tracker import CostLog
    from wdb_api.wiring import backends_from_env, live_env

    ap = argparse.ArgumentParser(prog="python -m wdb_process.reread", description=__doc__)
    ap.add_argument("items", nargs="+", metavar="ITEM_ID")
    ap.add_argument("--go", action="store_true", help="read them again; without it, only the estimate")
    ap.add_argument("--text", action="store_true", help="read the file and cut its passages again first")
    args = ap.parse_args(argv)
    if not (live_env() and os.environ.get("ANTHROPIC_API_KEY")):
        raise SystemExit("Needs WDB_MONGODB_URI, VOYAGE_API_KEY, WDB_KEY_SECRET and your own ANTHROPIC_API_KEY: "
                         "uv run --env-file .env python -m wdb_process.reread ...")
    log = CostLog()
    b = backends_from_env(log)
    b = replace(b, claude=b.claude_for(os.environ["ANTHROPIC_API_KEY"]))  # whoever runs it pays
    estimated = 0.0
    for item_id in args.items:
        item = b.store.get_item(item_id)
        if item is None or item.state not in gate.READ:
            print(f"{item_id}: no item in use with this id")
            continue
        if args.text and item.table is not None:  # reading a table again would drop its columns' meanings
            print(f"{item.title}: a table; --text reads documents only")
            continue
        cost = estimate(len(prompt(item, build_prompt(b.files, item))))
        estimated += cost
        found = sum(lk.basis != "curated" for lk in b.store.item_links(item_id))
        # Reading again forgets which links people removed, so one found again comes back.
        removed = len(b.store.removed_links(item_id))
        print(f"{item.title}: {found} links found, {removed} removed by hand, about ${cost:.2f}")
        if args.go:
            if args.text:
                read_text_again(b.store, b.files, item_id, b.embedder)
            things(b.store, b.files, item_id, b.claude, b.embedder, force=True)
            again = sum(lk.basis != "curated" for lk in b.store.item_links(item_id))
            print(f"  read again: {again} links found")
    print(f"\nAbout ${estimated:.2f}." if not args.go else f"\nCost ${log.total_usd():.2f}.")


if __name__ == "__main__":
    main()
