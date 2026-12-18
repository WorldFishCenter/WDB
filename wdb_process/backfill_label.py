"""One-off (T29): suggest a label for the items described before describe suggested one. Runs
describe's call again and keeps only the label, so summaries and column meanings stay as they are.
Prints counts only. Delete once run, as ``load_kb.py`` was.

    uv run --env-file .env python -m wdb_process.backfill_label           # what it would do
    uv run --env-file .env python -m wdb_process.backfill_label --live    # Claude suggests them
"""

from __future__ import annotations

import sys

from wdb_store.store import Store

from .backfill_grain import READY
from .describe import DEFAULT_MODEL, Describer, build_prompt


def backfill(store: Store, files, describer: Describer | None) -> dict:
    """Suggest a label for each ready item without one; with no ``describer``, only count them."""
    model = store.get_setting("models", {}).get("describe", DEFAULT_MODEL)
    todo = [i for i in store.open_items("system", True)
            if i.state in READY and not i.label and not i.label_by]
    counts = {"items without a label": len(todo), "suggested": 0, "none given": 0,
              "prompt characters": sum(len(build_prompt(files, i)) for i in todo)}
    for item in todo if describer else []:
        result, _ = describer(model, item.content_hash, build_prompt(files, item))
        if label := result.get("label"):
            store.update_item(item.id, {"label": label})
            counts["suggested"] += 1
        else:
            counts["none given"] += 1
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
