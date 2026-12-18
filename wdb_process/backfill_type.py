"""One-off (T29): give a type, and the kind that follows from it, to the items described before
types existed. A note or idea written in the app and a GitHub repository need no call; for the rest
it runs describe's call again and keeps only the type, so summaries and column meanings stay as they
are. Prints counts only. Delete once run, as the label and grain backfills were.

    uv run --env-file .env python -m wdb_process.backfill_type           # what it would do
    uv run --env-file .env python -m wdb_process.backfill_type --live    # Claude types them
"""

from __future__ import annotations

import sys

from wdb_store.models import State, kind_of
from wdb_store.store import Store

from .describe import DEFAULT_MODEL, Describer, build_prompt, item_type

READY = {State.PRIVATE, State.PENDING, State.RETURNED, State.ORG}


def backfill(store: Store, files, describer: Describer | None) -> dict:
    """Type each ready item without a type; with no ``describer``, only count them."""
    model = store.get_setting("models", {}).get("describe", DEFAULT_MODEL)
    todo = [i for i in store.open_items("system", True) if i.state in READY and not i.type]
    ask = [i for i in todo if not item_type(i, None)]
    counts = {"items without a type": len(todo), "need Claude": len(ask),
              "prompt characters": sum(len(build_prompt(files, i)) for i in ask),
              "typed": 0, "kind changed": 0, "none given": 0}
    for item in todo if describer else []:
        t = item_type(item, None) or item_type(
            item, describer(model, item.content_hash, build_prompt(files, item))[0].get("type"))
        if t is None:
            counts["none given"] += 1
            continue
        store.update_item(item.id, {"type": t, "kind": kind_of(t)})
        counts["typed"] += 1
        counts["kind changed"] += kind_of(t) != item.kind
    return counts


if __name__ == "__main__":  # pragma: no cover - live Atlas and GCS
    import os
    from types import SimpleNamespace

    from cost_sim.tracker import CostLog, TrackingClient
    from wdb_store.files import GcsFiles
    from wdb_store.store import MongoStore

    from .describe import LiveDescriber

    log, describer = CostLog(), None
    if "--live" in sys.argv:
        import anthropic

        beta = TrackingClient(anthropic.Anthropic().beta, log, "describe")
        describer = LiveDescriber(SimpleNamespace(beta=beta))
    print(backfill(MongoStore(os.environ["WDB_MONGODB_URI"]), GcsFiles(), describer),
          f"cost ${log.total_usd():.2f}")
