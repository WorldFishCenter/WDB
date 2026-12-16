"""FastAPI app for the WDB read API — thin HTTP bridge over :func:`wdb_answer.answer` (answering
on the new store, T20) and the old graph/source reads of :class:`~wdb_paths.KnowledgeBase`, which
go at T21.

Runs **locally** (``uv run uvicorn wdb_api.app:app --port 8000``).

Endpoints:

Every endpoint but ``/health`` needs a signed-in user's Clerk session token (``wdb_ingest.auth``).

* ``GET  /health``        — liveness + answering backend (``live`` / ``replay`` / ``off``).
* ``POST /answer``        — ``{"question": "…"}`` → full §6 :class:`RouterAnswer` JSON, answered
  from what the signed-in user may read (organisation items and their own).
* ``GET  /graph``         — read-only parsed ``graphify-out/graph.json`` from ``KnowledgeBase``.
* ``GET  /source?path=…`` — path-sandboxed read-only text source preview from ``KnowledgeBase``.
* ``GET  /cost``          — JSON cost summary for the running session (live mode).
* ``GET  /cost/report``   — human-readable ASCII cost report.
* Adding and reviewing on the new core: ``/items``, ``/review``, ``/merges`` (:mod:`wdb_api.items`).
"""

from __future__ import annotations

import json
import os
import time
import traceback
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from cost_sim.rates import label as _model_label
from cost_sim.tracker import CostLog, TrackingClient
from wdb_answer import Backends, answer, live_backends
from wdb_ingest.auth import Caller, current_user
from wdb_paths import DEFAULT_KB, KnowledgeBase

from .items import Core, _core
from .items import router as items_router
from .serialize import serialize_answer

_TEXT_EXT = frozenset({".md", ".txt", ".csv", ".json", ".yml", ".yaml", ".py", ".sql"})
_CSV_PREVIEW_CAP = 20_000


def _fmt_usd(v: float) -> str:
    return f"${v:.5f}" if v < 0.001 else f"${v:.4f}"


def _monthly(avg: float, qpd: int) -> float:
    return avg * qpd * 30


def _render_report(state) -> str:
    log: CostLog = state.cost_log
    req_log: list[dict] = state.request_log
    mode: str = state.backend_mode
    started: datetime = state.session_started
    elapsed = int((datetime.now(timezone.utc) - started).total_seconds())
    mins, secs = divmod(elapsed, 60)

    lines: list[str] = []
    w = 72
    lines.append("=" * w)
    lines.append("  WDB READ API — LIVE COST TRACKER")
    lines.append("=" * w)
    lines.append(f"  Backend mode    : {mode.upper()}" + (" (tracking active)" if mode == "live" else " (no LLM calls — offline Replay)"))
    lines.append(f"  Session started : {started.strftime('%Y-%m-%d %H:%M:%S UTC')}  (uptime {mins}m {secs:02d}s)")
    lines.append(f"  Questions served: {len(req_log)}")
    lines.append(f"  LLM API calls   : {len(log.records)}")
    lines.append(f"  Session total   : {_fmt_usd(log.total_usd())}")
    lines.append("")

    if not log.records:
        if mode != "live":
            lines.append("  No LLM calls recorded — server is running in offline REPLAY mode.")
            lines.append("  Start with ANTHROPIC_API_KEY set to track live API costs.")
        else:
            lines.append("  No LLM calls yet — ask a question in the UI, then refresh this page.")
        lines.append("=" * w)
        return "\n".join(lines) + "\n"

    # ── Per-slot breakdown ──────────────────────────────────────────────── #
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
            f"  {slot:<10} {_model_label(recs[0].model):<14} {n:>5} "
            f"{avg_in:>8.0f} {avg_out:>8.0f} {_fmt_usd(tot / n):>10} {_fmt_usd(tot):>10}"
        )
    lines.append("  " + "-" * (w - 2))
    total = log.total_usd()
    n_q = len(req_log) or 1
    avg_q = total / n_q
    lines.append(f"  {'TOTAL':<10} {'':<14} {len(log.records):>5} {'':>8} {'':>8} {'':>10} {_fmt_usd(total):>10}")
    lines.append(f"  Average per question ({len(req_log)} questions): {_fmt_usd(avg_q)}")
    lines.append("")

    # ── Recent questions ────────────────────────────────────────────────── #
    lines.append(f"  RECENT QUESTIONS (last {min(len(req_log), 20)} of {len(req_log)})")
    lines.append("  " + "-" * (w - 2))
    for entry in reversed(req_log[-20:]):
        q = entry["question"]
        if len(q) > 44:
            q = q[:41] + "..."
        modes_str = "+".join(entry["modes"]) or "-"
        cost_str = _fmt_usd(entry["cost_usd"])
        tok_str = f"{entry['in_tok']:,}in/{entry['out_tok']:,}out"
        lines.append(f"  #{entry['idx']:<3} [{modes_str:<5}] {cost_str:>9}  {tok_str:<16}  {q}")
    lines.append("")

    # ── Monthly projections ─────────────────────────────────────────────── #
    lines.append("  MONTHLY COST PROJECTION (at this session's average per question)")
    lines.append("  " + "-" * (w - 2))
    volumes = [10, 50, 100, 500, 1000]
    header = "  " + "".join(f"{str(v) + ' q/day':>13}" for v in volumes)
    vals = "  " + "".join(f"{'${:,.2f}/mo'.format(_monthly(avg_q, v)):>13}" for v in volumes)
    lines.append(header)
    lines.append(vals)
    lines.append("")
    lines.append("  Refresh this page after asking questions to see live updates.")
    lines.append("  JSON endpoint: GET /cost")
    lines.append("=" * w)
    return "\n".join(lines) + "\n"


def _live_env() -> bool:
    return all(os.environ.get(k) for k in ("WDB_MONGODB_URI", "ANTHROPIC_API_KEY", "VOYAGE_API_KEY"))


# ── App factory ───────────────────────────────────────────────────────────── #

class AnswerRequest(BaseModel):
    """The request body for ``POST /answer`` — just the natural-language question."""
    question: str = Field(..., min_length=1,
                          description="the natural-language question to route across Modes A/B/C")


def create_app(
    backends_factory: Callable[[], Backends] | None = None,
    *,
    kb: KnowledgeBase | None = None,
    core: Core | None = None,
) -> FastAPI:
    """Build the app. ``backends_factory`` is invoked **once** at startup (tests inject Replay
    backends over an in-memory knowledge base). Without one, the live answering backends are built
    on the first question, from the new core (Atlas, GCS) with a cost-tracking Claude client.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.backends = backends_factory() if backends_factory else None
        app.state.backend_mode = "replay" if backends_factory else (
            "live" if _live_env() else "off")
        app.state.kb = kb or DEFAULT_KB
        app.state.cost_log = CostLog()
        app.state.request_log = []
        app.state.session_started = datetime.now(timezone.utc)
        yield

    app = FastAPI(
        title="WDB read API",
        summary="HTTP bridge over WDB answering and the new core (local, not deployed)",
        lifespan=lifespan,
    )
    app.state.core = core  # None: built from the environment on first use (wdb_api.items)
    app.include_router(items_router)
    signed = [Depends(current_user)]

    @app.get("/health")
    def health(request: Request) -> dict:
        """Liveness + which answering backend serves questions."""
        return {
            "status": "ok",
            "backend": request.app.state.backend_mode,
            "cost_tracking": request.app.state.backend_mode == "live",
        }

    def _backends(request: Request) -> Backends:
        state = request.app.state
        if state.backends is None:
            if not _live_env():
                raise HTTPException(503, "Answering needs Atlas and the model APIs: set WDB_MONGODB_URI, "
                                         "ANTHROPIC_API_KEY and VOYAGE_API_KEY.")
            import anthropic

            real, c = anthropic.Anthropic(), _core(request)
            state.backends = live_backends(c.store, c.files,
                                           lambda slot: TrackingClient(real, state.cost_log, slot))
        return state.backends

    def _kb_missing_response(active_kb: KnowledgeBase) -> JSONResponse | None:
        if not active_kb.kb_root.is_dir():
            return JSONResponse(
                {
                    "error": f"Knowledge base directory not found: {active_kb.kb_root}. Set WDB_KB.",
                    "kbMissing": True,
                },
                status_code=503,
            )
        return None

    @app.get("/graph", dependencies=signed)
    def get_graph(request: Request):
        """Read-only parsed ``graphify-out/graph.json`` from the active :class:`KnowledgeBase`."""
        active_kb: KnowledgeBase = request.app.state.kb
        if err := _kb_missing_response(active_kb):
            return err
        if not active_kb.graph_json.is_file():
            return JSONResponse(
                {
                    "error": f"Knowledge graph not found: {active_kb.graph_json}. Build the graph or set WDB_KB.",
                    "kbMissing": True,
                },
                status_code=503,
            )
        try:
            return active_kb.load_graph_raw()
        except (json.JSONDecodeError, OSError) as exc:
            return JSONResponse(
                {"error": f"Could not read graphify-out/graph.json: {exc}"},
                status_code=500,
            )

    @app.get("/source", dependencies=signed)
    def get_source(request: Request, path: str = Query(..., min_length=1)):
        """Read-only, path-sandboxed text source preview from the active :class:`KnowledgeBase`."""
        active_kb: KnowledgeBase = request.app.state.kb
        if err := _kb_missing_response(active_kb):
            return err
        target = active_kb.resolve_source(path)
        if target is None:
            return JSONResponse(
                {"error": "Path escapes the knowledge-base root."},
                status_code=403,
            )
        ext = target.suffix.lower()
        if ext not in _TEXT_EXT:
            return JSONResponse(
                {
                    "error": f"Not a viewable text source ({ext or 'no extension'}).",
                    "viewable": False,
                    "path": path,
                },
                status_code=415,
            )
        if not target.is_file():
            return JSONResponse(
                {"error": f"Source not found: {path}"},
                status_code=404,
            )
        try:
            text = target.read_text(encoding="utf-8")
        except OSError as exc:
            return JSONResponse({"error": f"Could not read source {path}: {exc}"}, status_code=500)
        if ext == ".csv" and len(text) > _CSV_PREVIEW_CAP:
            text = text[:_CSV_PREVIEW_CAP] + "\n…(truncated preview)…"
        return {"path": path, "ext": ext, "text": text}

    @app.post("/answer")
    def post_answer(req: AnswerRequest, request: Request, who: Caller = Depends(current_user)) -> dict:
        """Answer from what the caller may read and return the full §6 contract, serialized faithfully."""
        backends = _backends(request)
        ts = time.time()
        try:
            result = answer(req.question.strip(), who.id, "both", backends)
        except Exception as exc:
            tb = traceback.format_exc()
            return JSONResponse(
                {"error": str(exc), "traceback": tb},
                status_code=500,
            )
        serialized = serialize_answer(result)

        log: CostLog = request.app.state.cost_log
        recs = log.since(ts)
        if recs:
            q = req.question.strip()
            request.app.state.request_log.append({
                "idx": len(request.app.state.request_log) + 1,
                "question": q,
                "modes": sorted({r.slot[-1].upper() for r in recs if r.slot.startswith("mode_")}),
                "cost_usd": sum(r.cost_usd for r in recs),
                "in_tok": sum(r.in_tok for r in recs),
                "out_tok": sum(r.out_tok for r in recs),
                "ts": ts,
                "error": None,
                "calls": [
                    {"slot": r.slot, "model": r.model,
                     "in_tok": r.in_tok, "out_tok": r.out_tok,
                     "cost_usd": round(r.cost_usd, 6)}
                    for r in recs
                ],
            })

        return serialized

    @app.get("/cost", dependencies=signed)
    def get_cost(request: Request) -> dict:
        """JSON cost summary for the current session — all requests since startup."""
        log: CostLog = request.app.state.cost_log
        req_log: list[dict] = request.app.state.request_log
        by_slot = log.by_slot()
        total = log.total_usd()
        n = len(req_log)
        avg = total / n if n else 0.0
        return {
            "tracking": request.app.state.backend_mode == "live",
            "session_started": request.app.state.session_started.isoformat(),
            "requests": n,
            "total_cost_usd": round(total, 6),
            "avg_cost_per_request_usd": round(avg, 6),
            "by_slot": {
                slot: {
                    "model": recs[0].model,
                    "model_label": _model_label(recs[0].model),
                    "calls": len(recs),
                    "in_tok_total": sum(r.in_tok for r in recs),
                    "out_tok_total": sum(r.out_tok for r in recs),
                    "cost_total_usd": round(sum(r.cost_usd for r in recs), 6),
                    "cost_per_call_usd": round(sum(r.cost_usd for r in recs) / len(recs), 6),
                }
                for slot, recs in by_slot.items()
            },
            "recent_requests": req_log[-20:][::-1],
            "monthly_projections_usd": {
                str(qpd): round(avg * qpd * 30, 2)
                for qpd in (10, 50, 100, 500, 1000)
            },
        }

    @app.get("/cost/report", dependencies=signed, response_class=PlainTextResponse)
    def get_cost_report(request: Request) -> str:
        """Human-readable ASCII cost report — open in browser or curl while using the read UI."""
        return _render_report(request.app.state)

    return app


app = create_app()
