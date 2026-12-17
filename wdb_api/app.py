"""FastAPI app for the WDB API — a thin HTTP bridge over :func:`wdb_answer.answer` and the
item endpoints (:mod:`wdb_api.items`).

Runs **locally** (``uv run uvicorn wdb_api.app:app --port 8000``).

Endpoints:

Every endpoint but ``/health`` needs a signed-in user's Clerk session token (:mod:`wdb_api.auth`).

* ``GET  /health``        — liveness + answering backend (``live`` / ``replay`` / ``off``).
* ``POST /answer``        — ``{"question": "…"}`` → full §6 :class:`RouterAnswer` JSON, answered
  from what the signed-in user may read (organisation items and their own).
* ``GET  /cost``          — JSON cost summary for the running session (live mode).
* ``GET  /cost/report``   — human-readable ASCII cost report.
* ``POST /ideas/{id}/check`` — check an idea (T27): what the knowledge base offers to make it real,
  in four sections, each a §6 :class:`RouterAnswer`.
* ``/consult`` — consultations (T31, architecture §7.1): ``POST /consult`` starts one on a text, a
  file or an idea and returns it with its opening; ``GET /consult`` lists the caller's;
  ``GET``/``DELETE /consult/{id}``; ``POST /consult/{id}/turns`` replies to a message. Only the
  owner reaches a conversation, admins included; its text never enters the cost log.
* Adding and reviewing: ``/items``, ``/review``, ``/merges`` (:mod:`wdb_api.items`).
"""

from __future__ import annotations

import base64
import binascii
import logging
import os
import time
import traceback
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from cost_sim.rates import label as _model_label
from cost_sim.tracker import CostLog, TrackingClient
from wdb_answer import Backends, answer, live_backends
from wdb_answer import consult
from wdb_answer.idea import QUESTIONS, check
from wdb_process.read import read_document
from wdb_process.receive import Unreadable
from wdb_store.models import Conversation, State, Turn

from .auth import Caller, current_user
from .items import By, Core, _core
from .items import router as items_router
from .serialize import serialize_answer, serialize_reply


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


MAX_FILE = 20 * 1024 * 1024  # bytes of a file brought to a consultation


class ConsultRequest(BaseModel):
    """What a consultation is about: exactly one of a text, a file (name and base64 bytes) or an idea."""
    title: str = ""
    text: str | None = None
    file_name: str | None = None
    file_data: str | None = None
    item: str | None = None


class TurnRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=20_000)


def _turn(message: str, reply) -> Turn:
    return Turn(message=message, asked=[serialize_answer(a) for a in reply.asked],
                reply=serialize_reply(reply))


def _conversation(c: Conversation) -> dict:
    return c.model_dump(mode="json", by_alias=False, exclude={"owner"})


def create_app(
    backends_factory: Callable[[], Backends] | None = None,
    *,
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
        app.state.cost_log = CostLog()
        app.state.request_log = []
        app.state.session_started = datetime.now(timezone.utc)
        yield

    app = FastAPI(
        title="WDB read API",
        summary="HTTP bridge over WDB answering and items (local, not deployed)",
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

    @app.post("/ideas/{item_id}/check")
    def check_idea(item_id: str, request: Request, by: By) -> dict:
        """Check an idea the caller may open, from what the caller may read; nothing is stored."""
        b = _backends(request)
        found = b.store.open_items(by.user, by.admin, _id=item_id)
        if not found:
            raise HTTPException(404, "No such item.")
        idea = found[0]
        if idea.kind != "idea" or idea.state not in (State.PRIVATE, State.PENDING, State.RETURNED, State.ORG):
            raise HTTPException(409, "Only an idea WDB has finished reading can be checked.")
        return {"item": idea.id, "sections": [{"key": k, "answer": serialize_answer(ra)}
                                              for k, ra in zip(QUESTIONS, check(idea, by.user, b))]}

    # ---- consultations: owner only; never logged, never in an error's body (architecture §7.1) ----
    def _document(req: ConsultRequest, b: Backends, who: Caller) -> tuple[str, str, str | None]:
        """The document's text, its title and the item it is, from exactly one source."""
        if sum(x is not None for x in (req.text, req.file_data, req.item)) != 1:
            raise HTTPException(422, "Give exactly one of a text, a file or an idea.")
        if req.item is not None:
            found = b.store.open_items(who.id, False, _id=req.item)  # no admin opening: admin=False
            if not found:
                raise HTTPException(404, "No such item.")
            item = found[0]
            if item.kind != "idea" or item.state not in (State.PRIVATE, State.PENDING, State.RETURNED, State.ORG):
                raise HTTPException(409, "Only an idea WDB has finished reading can be consulted about.")
            return item.text or item.summary, req.title or item.title, item.id
        if req.file_data is not None:
            try:
                data = base64.b64decode(req.file_data, validate=True)
            except (binascii.Error, ValueError):
                raise HTTPException(422, "The file is not valid base64.") from None
            if len(data) > MAX_FILE:
                raise HTTPException(413, "The file is too large: bring a shorter one, or paste the part that matters.")
            try:
                text = "\n\n".join(blk["text"] for blk in read_document(req.file_name or "", data))
            except Unreadable as exc:
                raise HTTPException(422, str(exc)) from None
            return text, req.title or req.file_name or "", None
        return req.text, req.title, None

    def _failed(exc: Exception) -> JSONResponse:
        # The error's type only, in the log and nowhere its text: the conversation stays with its owner.
        logging.getLogger("wdb_api.consult").error("consult reply failed: %s", type(exc).__name__)
        return JSONResponse({"error": "WDB could not reply this time. Try again."}, status_code=500)

    @app.post("/consult")
    def start_consult(req: ConsultRequest, request: Request, who: Caller = Depends(current_user)):
        """Start a consultation and reply with what the knowledge base already holds on the document."""
        b = _backends(request)
        text, title, item = _document(req, b, who)
        text = text.strip()
        if not text:
            raise HTTPException(422, "The document is empty.")
        if len(text) > consult.MAX_DOCUMENT:
            raise HTTPException(413, f"The document is longer than {consult.MAX_DOCUMENT:,} characters: "
                                     "bring the part you want to talk about.")
        c = Conversation(owner=who.id, title=(title or text.splitlines()[0])[:120], document=text, item=item)
        try:
            reply = consult.opening(c, who.id, b)
        except Exception as exc:
            return _failed(exc)
        c.turns = [_turn(consult.OPENING, reply)]
        b.store.add_conversation(c)
        return _conversation(b.store.conversation(who.id, c.id))

    @app.get("/consult")
    def list_consults(request: Request, who: Caller = Depends(current_user)) -> list[dict]:
        """The caller's own conversations, newest first."""
        return [{"id": c.id, "title": c.title, "created": c.created, "turns": len(c.turns)}
                for c in _backends(request).store.conversations(who.id)]

    def _own(request: Request, who: Caller, conversation_id: str) -> Conversation:
        c = _backends(request).store.conversation(who.id, conversation_id)
        if c is None:
            raise HTTPException(404, "No such conversation.")
        return c

    @app.get("/consult/{conversation_id}")
    def get_consult(conversation_id: str, request: Request, who: Caller = Depends(current_user)) -> dict:
        return _conversation(_own(request, who, conversation_id))

    @app.post("/consult/{conversation_id}/turns")
    def consult_turn(conversation_id: str, req: TurnRequest, request: Request,
                     who: Caller = Depends(current_user)):
        """Reply to the caller's message; the turn is kept with the conversation."""
        c = _own(request, who, conversation_id)
        b = _backends(request)
        message = req.message.strip()
        try:
            reply = consult.turn(c, message, who.id, b)
        except Exception as exc:
            return _failed(exc)
        t = _turn(message, reply)
        b.store.add_turn(who.id, c.id, t)
        return b.store.conversation(who.id, c.id).turns[-1].model_dump(mode="json")

    @app.delete("/consult/{conversation_id}", status_code=204)
    def delete_consult(conversation_id: str, request: Request, who: Caller = Depends(current_user)) -> None:
        """Delete the conversation for good."""
        _own(request, who, conversation_id)
        _backends(request).store.delete_conversation(who.id, conversation_id)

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
