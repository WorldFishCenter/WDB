"""Print the scorecard:  uv run python -m scorecard [--live]

Default: the offline Replay backends and no judge (free; most real questions have no recording,
so this only checks that the run works). ``--live``: the real modes and the pinned judge, which
call the Anthropic API; the run prints what it spent.

Per-question results go to ``<KB>/.scorecard/results/<date>.json`` (``<date>-replay.json``
offline); both stay with the knowledge base, out of git.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from wdb_paths import KB_ROOT

from . import load, score, summarize, table
from .judge import JUDGE_MODEL, LiveJudge


def _account_error(e: Exception) -> bool:
    """No credit or a rejected key: every later question would fail the same way."""
    import anthropic

    return isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)) or (
        isinstance(e, anthropic.BadRequestError) and "credit balance" in str(e))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="scorecard", description=__doc__.splitlines()[0])
    p.add_argument("--live", action="store_true", help="real modes + judge (calls the Anthropic API)")
    p.add_argument("--questions", type=Path, default=KB_ROOT / ".scorecard" / "questions.toml")
    args = p.parse_args(argv)

    rules, questions = load(args.questions)
    log = None
    if args.live:
        import anthropic

        from cost_sim.tracker import CostLog, TrackingClient
        from wdb_router import live_backends

        log, client = CostLog(), anthropic.Anthropic()
        backends = live_backends(client_factory=lambda slot: TrackingClient(client, log, slot))
        judge = LiveJudge(rules, client=TrackingClient(client, log, "judge"))
    else:
        from wdb_router import replay_backends

        backends, judge = replay_backends(), None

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
            r = {"id": q["id"], "group": q["id"][0], "error": f"{type(e).__name__}: {e}"}
            status = "ERROR " + r["error"][:120]
        results.append(r)
        print(f"[{i}/{len(questions)}] {q['id']}: {status}", file=sys.stderr)

    from mode_a.model import REASONER_MODEL
    from mode_b.model import SYNTH_MODEL
    from mode_c.model import RESOLVER_MODEL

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
        "models": {"judge": JUDGE_MODEL if args.live else None, "mode_a": REASONER_MODEL,
                   "mode_b": SYNTH_MODEL, "mode_c": RESOLVER_MODEL},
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
