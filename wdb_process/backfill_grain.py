"""One-off (T25): draft the grain of the datasets described before describe drafted one. Runs
describe's call again and keeps only the grain, so the summaries and column meanings imported at
T19 stay as they are. Prints counts only. Delete once run, as ``load_kb.py`` was.

    uv run --env-file .env python -m wdb_process.backfill_grain           # what it would do
    uv run --env-file .env python -m wdb_process.backfill_grain --live    # Claude drafts them
"""

from __future__ import annotations

import sys

from wdb_store.models import State
from wdb_store.store import Store

from .describe import DEFAULT_MODEL, Describer, build_prompt, grain_line

READY = {State.PRIVATE, State.PENDING, State.RETURNED, State.ORG}


def backfill(store: Store, files, describer: Describer | None) -> dict:
    """Draft each ready dataset's missing grain; with no ``describer``, only count them."""
    model = store.get_setting("models", {}).get("describe", DEFAULT_MODEL)
    todo = [i for i in store.open_items("system", True, kind="dataset")
            if i.table is not None and i.state in READY and not i.grain and not i.grain_by]
    counts = {"datasets without a grain": len(todo), "drafted": 0, "not kept (empty or a shape)": 0,
              "prompt characters": sum(len(build_prompt(files, i)) for i in todo)}
    for item in todo if describer else []:
        result, _ = describer(model, item.content_hash, build_prompt(files, item))
        if grain := grain_line(result.get("grain")):
            store.update_item(item.id, {"grain": grain})
            counts["drafted"] += 1
        else:
            counts["not kept (empty or a shape)"] += 1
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
