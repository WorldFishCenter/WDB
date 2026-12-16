"""Print the scorecard:  uv run --env-file .env python -m scorecard [--live]

Both runs read the knowledge base on Atlas (``WDB_MONGODB_URI``) and its files in GCS, and search
with Voyage. Default: Claude's steps replayed with nothing recorded, and no judge (no Anthropic
cost; it checks that the run works and how the refusal gates behave). ``--live``: Claude routes,
answers and judges; the run prints what it spent.

Per-question results go to ``<KB>/.scorecard/results/<date>.json`` (``<date>-replay.json``
offline); both stay with the knowledge base, out of git.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import load, score, summarize, table
from .judge import JUDGE_MODEL, LiveJudge

# The private knowledge-base folder holding the questions and results (never in git).
KB_ROOT = Path(os.environ.get("WDB_KB") or Path(__file__).resolve().parents[1] / "knowledge_base")


def _account_error(e: Exception) -> bool:
    """No credit or a rejected key: every later question would fail the same way."""
    import anthropic

    return isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)) or (
        isinstance(e, anthropic.BadRequestError) and "credit balance" in str(e))


def _models(store) -> dict:
    from wdb_answer import connections, numbers, passages
    from wdb_answer.route import DEFAULT_MODEL as ROUTE_MODEL

    pinned = store.get_setting("models", {})
    return {job: pinned.get(job, default) for job, default in [
        ("route", ROUTE_MODEL), ("connections", connections.DEFAULT_MODEL),
        ("passages", passages.DEFAULT_MODEL), ("numbers", numbers.DEFAULT_MODEL)]}


def _store_backends(live: bool, client_factory=None):
    """The knowledge base on Atlas and GCS; Claude live, or replayed with nothing recorded."""
    from wdb_answer.reasoner import ReplayReasoner
    from wdb_answer import Backends, live_backends
    from wdb_answer.numbers import ReplaySqlWriter
    from wdb_answer.passages import ReplayWriter
    from wdb_answer.route import ReplayRouter
    from wdb_process.embed import VoyageEmbedder, VoyageReranker
    from wdb_store.files import GcsFiles
    from wdb_store.store import MongoStore

    store, files = MongoStore(os.environ["WDB_MONGODB_URI"]), GcsFiles()
    if live:
        return live_backends(store, files, client_factory)
    return Backends(store, files, ReplayRouter({}), ReplayReasoner({}), ReplayWriter({}),
                    ReplaySqlWriter({}), VoyageEmbedder(), VoyageReranker())


def main(argv: list[str] | None = None, backends=None) -> int:
    """``backends`` replaces the Atlas ones (tests pass an in-memory knowledge base)."""
    p = argparse.ArgumentParser(prog="scorecard", description=__doc__.splitlines()[0])
    p.add_argument("--live", action="store_true", help="real modes + judge (calls the Anthropic API)")
    p.add_argument("--questions", type=Path, default=KB_ROOT / ".scorecard" / "questions.toml")
    p.add_argument("--budget", type=float, help="stop a live run once it has spent this many dollars")
    p.add_argument("--only", help="comma-separated question ids, for a smaller (cheaper) run")
    args = p.parse_args(argv)

    rules, questions = load(args.questions)
    if args.only:
        questions = [q for q in questions if q["id"] in args.only.split(",")]
    log = None
    if args.live:
        import anthropic

        from cost_sim.tracker import CostLog, TrackingClient

        log, client = CostLog(), anthropic.Anthropic()
        backends = backends or _store_backends(True, lambda slot: TrackingClient(client, log, slot))
        judge = LiveJudge(rules, client=TrackingClient(client, log, "judge"))
    else:
        backends, judge = backends or _store_backends(False), None

    results, stopped = [], None
    for i, q in enumerate(questions, 1):
        try:
            r = score(q, backends, judge)
            status = f"{r['got']}{'' if r['expect_ok'] else ' (expected ' + r['expect'] + ')'}"
        except Exception as e:  # one failed question must not lose a paid run
            if _account_error(e):
                stopped = f"{q['id']}: {e}"
                print(f"STOPPED at {stopped}", file=sys.stderr)
                break
            r = {"id": q["id"], "group": q["id"][0], "modes_expected": sorted(q["modes"]),
                 "error": f"{type(e).__name__}: {e}"}
            status = "ERROR " + r["error"][:120]
        results.append(r)
        print(f"[{i}/{len(questions)}] {q['id']}: {status}", file=sys.stderr)
        if log and args.budget and log.total_usd() > args.budget:
            stopped = f"budget: ${log.total_usd():.2f} spent after {q['id']}"
            print(f"STOPPED at {stopped}", file=sys.stderr)
            break

    rows = summarize(results) if results else []
    today = dt.date.today().isoformat()
    out_dir = args.questions.parent / "results"
    out_dir.mkdir(exist_ok=True)
    stem = f"{today}{'' if args.live else '-replay'}"
    out, n = out_dir / f"{stem}.json", 2
    while out.exists():  # never overwrite an earlier run, paid for or not
        out, n = out_dir / f"{stem}-{n}.json", n + 1
    out.write_text(json.dumps({
        "date": today,
        "backend": "live" if args.live else "replay",
        "models": {"judge": JUDGE_MODEL if args.live else None, **_models(backends.store)},
        "questions": len(questions),
        "stopped": stopped,
        "cost_usd": round(log.total_usd(), 4) if log else 0.0,
        "summary": rows,
        "results": results,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    if rows:
        print(table(rows))
    if log:
        print(f"\nspent ${log.total_usd():.2f} on {len(log.records)} API calls")
    print(f"results: {out}")
    return 1 if stopped else 0


if __name__ == "__main__":
    sys.exit(main())
