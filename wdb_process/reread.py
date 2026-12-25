"""Read items' things and links again (T55). An unchanged item is never read again, so its links
stay as an older extraction found them. ``python -m wdb_process.reread ITEM_ID ...`` says what
each would cost and changes nothing; ``--go`` reads them again and says what that cost.
"""

from __future__ import annotations

import os
from dataclasses import replace

from wdb_store import gate

from .describe import build_prompt
from .extract import prompt
from .refresh import MAX_CHARS, PER_ITEM, PER_MILLION_CHARS
from .things import things


def estimate(size: int) -> float:
    """One extract read and a match call: the refresh rate counts two reads."""
    return PER_ITEM + min(size, MAX_CHARS) / 1e6 * PER_MILLION_CHARS / 2


def main(argv: list[str] | None = None) -> None:
    import argparse

    from cost_sim.tracker import CostLog
    from wdb_api.wiring import backends_from_env, live_env

    ap = argparse.ArgumentParser(prog="python -m wdb_process.reread", description=__doc__)
    ap.add_argument("items", nargs="+", metavar="ITEM_ID")
    ap.add_argument("--go", action="store_true", help="read them again; without it, only the estimate")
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
        cost = estimate(len(prompt(item, build_prompt(b.files, item))))
        estimated += cost
        found = sum(lk.basis != "curated" for lk in b.store.item_links(item_id))
        # Reading again forgets which links people removed, so one found again comes back.
        removed = len(b.store._find("removed_links", {"item": item_id}))
        print(f"{item.title}: {found} links found, {removed} removed by hand, about ${cost:.2f}")
        if args.go:
            things(b.store, b.files, item_id, b.claude, b.embedder, force=True)
            again = sum(lk.basis != "curated" for lk in b.store.item_links(item_id))
            print(f"  read again: {again} links found")
    print(f"\nAbout ${estimated:.2f}." if not args.go else f"\nCost ${log.total_usd():.2f}.")


if __name__ == "__main__":
    main()
