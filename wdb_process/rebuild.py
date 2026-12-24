"""Make every thing again under new extraction rules (T57, architecture §4.4), on a copy of the
database, never the live one. ``start`` moves the copy to the next rule version, so reading the
items again (``python -m wdb_process.reread``) makes every thing afresh; ``carry`` then points each
curated link at the new things that hold its ends' names. Each says what it would do; ``--go`` does it.
"""

from __future__ import annotations

import os

from wdb_store.models import Link
from wdb_store.store import Store

from .things import fold, name_hits

LIVE = "wdb"  # the database the services read (RUNNING.md)


def carry(store: Store, *, go: bool = False) -> tuple[list[tuple[Link, Link]], list[Link]]:
    """Each curated link whose ends are things of an older rule version, moved to the one thing of
    this version holding its end's name (its canonical name first), and the links with an end that
    matches none, left for the owner. ``go`` saves the moves."""
    current = store.all_things()
    ids = {t.id for t in current}
    moved, left = [], []
    for link in (lk for lk in store.all_links() if lk.basis == "curated"):
        old = {t.id: t for t in store.things_by_ids([e for e in (link.subject, link.object) if e not in ids])}
        if not old and {link.subject, link.object} <= ids:
            continue
        to = {}
        for end, t in old.items():
            hits = name_hits(current, t.model_dump())
            exact = [h for h in hits if fold(h.name) == fold(t.name)]
            if len(pick := exact if len(exact) == 1 else hits) == 1:
                to[end] = pick[0].id
        if {link.subject, link.object} - ids - to.keys():
            left.append(link)
            continue
        new = link.model_copy(update={"subject": to.get(link.subject, link.subject),
                                      "object": to.get(link.object, link.object)})
        if go:
            try:
                store.put_curated_link(link.item, new)
            except ValueError:
                left.append(link)
                continue
        moved.append((link, new))
    return moved, left


def main(argv: list[str] | None = None) -> None:
    import argparse

    from wdb_store.store import MongoStore

    ap = argparse.ArgumentParser(prog="python -m wdb_process.rebuild", description=__doc__)
    ap.add_argument("step", choices=["start", "carry"])
    ap.add_argument("--go", action="store_true", help="do it; without it, only say what it would do")
    args = ap.parse_args(argv)
    if not (uri := os.environ.get("WDB_MONGODB_URI")):
        raise SystemExit("Needs WDB_MONGODB_URI naming a copy of the database.")
    store = MongoStore(uri)
    if (db := store.collections["items"].database.name) == LIVE:
        raise SystemExit(f"Never on the live database {LIVE!r}: name a copy in WDB_MONGODB_URI.")
    rv = store.rule_version()
    if args.step == "start":
        print(f"{db}: rule version {rv}, {len(store.all_things())} things, "
              f"{sum(lk.basis == 'curated' for lk in store.all_links())} curated links.")
        if args.go:
            try:
                print(f"Now rule version {store.next_rule_version()}: read every item in use again with "
                      "python -m wdb_process.reread --go, then run carry.")
            except ValueError as e:
                raise SystemExit(str(e)) from e
        return
    names = {t.id: t.name for t in store.things_by_ids(
        list({e for lk in store.all_links() if lk.basis == "curated" for e in (lk.subject, lk.object)}))}
    moved, left = carry(store, go=args.go)
    for old, new in moved:
        print(f"moved: {names.get(old.subject)} {old.relation} {names.get(old.object)}"
              f" ({old.subject[:8]}→{new.subject[:8]}, {old.object[:8]}→{new.object[:8]})")
    for lk in left:
        print(f"left for the owner: {names.get(lk.subject)} {lk.relation} {names.get(lk.object)} "
              f"(item {lk.item}, link {lk.id})")
    print(f"\n{len(moved)} {'moved' if args.go else 'to move'}, {len(left)} left.")


if __name__ == "__main__":
    main()
