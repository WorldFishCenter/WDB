"""Print the scorecard:  uv run --env-file .env python -m scorecard [--live]

Both runs read the knowledge base on Atlas (``WDB_MONGODB_URI``) and its files in GCS, and search
with Voyage. Default: Claude's steps replayed with nothing recorded, and no judge (no Anthropic
cost; it checks that the run works and how the refusal gates behave). ``--live``: Claude routes and
answers each question, then judges every answer in one Message Batch (half price); the run prints
what it spent.

``--model passages=claude-sonnet-5-5`` tries a model for one job in this run only: the store's settings
are not changed, so the deployed app keeps its models.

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

from . import load, score, summarize, table, with_verdict
from .judge import JUDGE_MODEL, LiveJudge

# The private knowledge-base folder holding the questions and results (never in git).
KB_ROOT = Path(os.environ.get("WDB_KB") or Path(__file__).resolve().parents[1] / "knowledge_base")


def _account_error(e: Exception) -> bool:
    """No credit or a rejected key: every later question would fail the same way."""
    import anthropic

    return isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)) or (
        isinstance(e, anthropic.BadRequestError) and "credit balance" in str(e))


JOBS = ("route", "connections", "passages", "numbers")


def _models(store) -> dict:
    from wdb_process.claude import model

    return {job: model(store, job) for job in JOBS}


def _try_models(store, pairs: list[str]) -> None:
    """``job=model`` over the store's models for this run, without writing them to the store."""
    from cost_sim.rates import RATES

    tried = dict(pair.split("=", 1) for pair in pairs)
    for job, m in tried.items():
        if job not in JOBS or m not in RATES:  # fail before a paid run, not halfway through it
            raise SystemExit(f"--model {job}={m}: job must be one of {JOBS}, model one of {sorted(RATES)}")
    read = store.get_setting
    store.get_setting = lambda key, default=None: (
        read(key, {}) | tried if key == "models" else read(key, default))


def _store_backends(live: bool, client_factory=None):
    """The knowledge base on Atlas and GCS; Claude live, or replayed with nothing recorded."""
    from wdb_answer import Backends, live_backends
    from wdb_process.claude import ReplayClaude
    from wdb_process.embed import VoyageEmbedder, VoyageReranker
    from wdb_store.files import GcsFiles
    from wdb_store.store import MongoStore

    store, files = MongoStore(os.environ["WDB_MONGODB_URI"]), GcsFiles()
    if live:
        return live_backends(store, files, client_factory)
    return Backends(store, files, ReplayClaude(), VoyageEmbedder(), VoyageReranker())


def _judge(judge, questions: list[dict], results: list[dict], stopped: str | None) -> list[dict]:
    """The answers that need the judge, judged in one Message Batch; a failed verdict is that question's error."""
    todo = [i for i, r in enumerate(results) if "error" not in r and r["correct"] is None]
    if judge is None or not todo or (stopped and not stopped.startswith("budget")):
        return results
    print(f"judging {len(todo)} answers in one batch ...", file=sys.stderr)
    by_id = {q["id"]: q for q in questions}
    asks = [(by_id[results[i]["id"]]["question"], results[i]["answer"],
             by_id[results[i]["id"]].get("must_include", []), by_id[results[i]["id"]].get("must_not", []))
            for i in todo]
    out = list(results)
    for i, v in zip(todo, judge.batch(asks)):
        r = results[i]
        out[i] = ({"id": r["id"], "group": r["group"], "modes_expected": r["modes_expected"],
                   "error": f"judge: {type(v).__name__}: {v}"} if isinstance(v, Exception) else with_verdict(r, v))
    return out


def main(argv: list[str] | None = None, backends=None) -> int:
    """``backends`` replaces the Atlas ones (tests pass an in-memory knowledge base)."""
    p = argparse.ArgumentParser(prog="scorecard", description=__doc__.splitlines()[0])
    p.add_argument("--live", action="store_true", help="real modes + judge (calls the Anthropic API)")
    p.add_argument("--questions", type=Path, default=KB_ROOT / ".scorecard" / "questions.toml")
    p.add_argument("--budget", type=float,
                   help="stop a live run once answering has spent this many dollars (the judge comes after)")
    p.add_argument("--only", help="comma-separated question ids, for a smaller (cheaper) run")
    p.add_argument("--model", action="append", default=[], metavar="JOB=MODEL",
                   help="try a model for one job in this run only (repeatable)")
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
    _try_models(backends.store, args.model)

    results, stopped = [], None
    for i, q in enumerate(questions, 1):
        try:
            r = score(q, backends)  # judged below, all in one batch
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

    results = _judge(judge, questions, results, stopped)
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
        "cost_by_job": {job: round(sum(r.cost_usd for r in rs), 4)
                        for job, rs in log.by_slot().items()} if log else {},
        "tokens_by_job": {job: {k: sum(getattr(r, k) for r in rs)
                                for k in ("in_tok", "cache_write", "cache_read", "out_tok")}
                          for job, rs in log.by_slot().items()} if log else {},
        "summary": rows,
        "results": results,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    if rows:
        print(table(rows))
    if log:
        print(f"\nspent ${log.total_usd():.2f} on {len(log.records)} API calls: "
              + ", ".join(f"{job} ${sum(r.cost_usd for r in rs):.2f}" for job, rs in log.by_slot().items()))
    print(f"results: {out}")
    return 1 if stopped else 0


if __name__ == "__main__":
    sys.exit(main())
