"""Session cost aggregation, per-turn summaries, and human-readable ASCII report."""

from __future__ import annotations

from datetime import datetime, timezone

from cost_sim.rates import label as model_label
from cost_sim.tracker import CallRecord, CostLog

MODE = {"connections": "A", "passages": "B", "numbers": "C"}  # the jobs that answer, by mode
PROCESSING = {"describe", "extract", "match"}  # reading an added item: never a question's cost
VOLUMES = (10, 50, 100, 500, 1000)


def fmt_usd(v: float) -> str:
    return f"${v:.5f}" if v < 0.001 else f"${v:.4f}"


def monthly(avg: float, qpd: int) -> float:
    return avg * qpd * 30


def record_turn(recs: list[CallRecord], request_log: list[dict], since: float) -> dict | None:
    """Append one conversation turn's cost summary to ``request_log`` (never its text) and return
    the turn's cost fields, or None when no answering/consulting calls ran."""
    kept = [r for r in recs if r.slot not in PROCESSING]
    if not kept:
        return None
    total_usd = sum(r.cost_usd for r in kept)
    in_tok = sum(r.in_tok for r in kept)
    out_tok = sum(r.out_tok for r in kept)
    cache_write = sum(r.cache_write for r in kept)
    cache_read = sum(r.cache_read for r in kept)
    request_log.append({
        "idx": len(request_log) + 1,
        "question": "(a conversation turn)",
        "modes": sorted({MODE[r.slot] for r in kept if r.slot in MODE}),
        "cost_usd": total_usd,
        "in_tok": in_tok,
        "out_tok": out_tok,
        "ts": since,
        "error": None,
        "calls": [{"slot": r.slot, "model": r.model, "in_tok": r.in_tok, "out_tok": r.out_tok,
                   "cost_usd": round(r.cost_usd, 6)} for r in kept],
    })
    return {
        "usd": round(total_usd, 6),
        "in_tok": in_tok,
        "out_tok": out_tok,
        "cache_write": cache_write,
        "cache_read": cache_read,
        "calls": len(kept),
    }


def session_summary(log: CostLog, request_log: list[dict], *, tracking: bool,
                    started: datetime) -> dict:
    """JSON cost summary for the running session."""
    by_slot = log.by_slot()
    total = log.total_usd()
    n = len(request_log)
    avg = sum(r.cost_usd for r in log.records if r.slot not in PROCESSING) / n if n else 0.0
    return {
        "tracking": tracking,
        "session_started": started.isoformat(),
        "requests": n,
        "total_cost_usd": round(total, 6),
        "avg_cost_per_request_usd": round(avg, 6),
        "by_slot": {
            slot: {
                "model": recs[0].model,
                "model_label": model_label(recs[0].model),
                "calls": len(recs),
                "in_tok_total": sum(r.in_tok for r in recs),
                "out_tok_total": sum(r.out_tok for r in recs),
                "cost_total_usd": round(sum(r.cost_usd for r in recs), 6),
                "cost_per_call_usd": round(sum(r.cost_usd for r in recs) / len(recs), 6),
            }
            for slot, recs in by_slot.items()
        },
        "recent_requests": request_log[-20:][::-1],
        "monthly_projections_usd": {str(qpd): round(monthly(avg, qpd), 2) for qpd in VOLUMES},
    }


def render_report(log: CostLog, request_log: list[dict], *, mode: str, started: datetime,
                  version: str) -> str:
    """Human-readable ASCII cost report."""
    elapsed = int((datetime.now(timezone.utc) - started).total_seconds())
    mins, secs = divmod(elapsed, 60)

    lines: list[str] = []
    w = 72
    lines.append("=" * w)
    lines.append(f"  WDB READ API v{version} — LIVE COST TRACKER")
    lines.append("=" * w)
    lines.append(f"  Backend mode    : {mode.upper()}"
                 + (" (tracking active)" if mode == "live" else " (no LLM calls — offline Replay)"))
    lines.append(f"  Session started : {started.strftime('%Y-%m-%d %H:%M:%S UTC')}  (uptime {mins}m {secs:02d}s)")
    lines.append(f"  Questions served: {len(request_log)}")
    lines.append(f"  LLM API calls   : {len(log.records)}")
    lines.append(f"  Session total   : {fmt_usd(log.total_usd())}")
    lines.append("")

    if not log.records:
        if mode != "live":
            lines.append("  No LLM calls recorded — server is running in offline REPLAY mode.")
            lines.append("  Start with ANTHROPIC_API_KEY set to track live API costs.")
        else:
            lines.append("  No LLM calls yet — ask a question in the UI, then refresh this page.")
        lines.append("=" * w)
        return "\n".join(lines) + "\n"

    by_slot = log.by_slot()
    lines.append("  PER-SLOT BREAKDOWN")
    lines.append("  " + "-" * (w - 2))
    lines.append(f"  {'Slot':<10} {'Model':<14} {'Calls':>5} {'Avg in':>8} {'Avg out':>8} {'Avg $':>10} {'Total $':>10}")
    lines.append("  " + "-" * (w - 2))
    for slot, recs in by_slot.items():
        n = len(recs)
        avg_in = sum(r.in_tok for r in recs) / n
        avg_out = sum(r.out_tok for r in recs) / n
        tot = sum(r.cost_usd for r in recs)
        lines.append(
            f"  {slot:<10} {model_label(recs[0].model):<14} {n:>5} "
            f"{avg_in:>8.0f} {avg_out:>8.0f} {fmt_usd(tot / n):>10} {fmt_usd(tot):>10}"
        )
    lines.append("  " + "-" * (w - 2))
    total = log.total_usd()
    n_q = len(request_log) or 1
    avg_q = sum(r.cost_usd for r in log.records if r.slot not in PROCESSING) / n_q
    lines.append(f"  {'TOTAL':<10} {'':<14} {len(log.records):>5} {'':>8} {'':>8} {'':>10} {fmt_usd(total):>10}")
    lines.append(f"  Average per question ({len(request_log)} questions): {fmt_usd(avg_q)}")
    lines.append("")

    lines.append(f"  RECENT QUESTIONS (last {min(len(request_log), 20)} of {len(request_log)})")
    lines.append("  " + "-" * (w - 2))
    for entry in reversed(request_log[-20:]):
        q = entry["question"]
        if len(q) > 44:
            q = q[:41] + "..."
        modes_str = "+".join(entry["modes"]) or "-"
        cost_str = fmt_usd(entry["cost_usd"])
        tok_str = f"{entry['in_tok']:,}in/{entry['out_tok']:,}out"
        lines.append(f"  #{entry['idx']:<3} [{modes_str:<5}] {cost_str:>9}  {tok_str:<16}  {q}")
    lines.append("")

    lines.append("  MONTHLY COST PROJECTION (at this session's average per question)")
    lines.append("  " + "-" * (w - 2))
    header = "  " + "".join(f"{str(v) + ' q/day':>13}" for v in VOLUMES)
    vals = "  " + "".join(f"{'${:,.2f}/mo'.format(monthly(avg_q, v)):>13}" for v in VOLUMES)
    lines.append(header)
    lines.append(vals)
    lines.append("")
    lines.append("  Refresh this page after asking questions to see live updates.")
    lines.append("  JSON endpoint: GET /cost")
    lines.append("=" * w)
    return "\n".join(lines) + "\n"
