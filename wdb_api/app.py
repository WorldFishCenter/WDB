"""FastAPI app for the WDB API — a thin HTTP bridge over :func:`wdb_answer.answer` and the
item endpoints (:mod:`wdb_api.items`).

Runs locally (``uv run uvicorn wdb_api.app:app --port 8000``) and on Cloud Run (RUNNING.md → Deploy).

Endpoints:

Every endpoint but ``/health`` and the queue's needs a signed-in user's Clerk session token (:mod:`wdb_api.auth`).

* ``GET  /health``        — liveness + answering backend (``live`` / ``replay`` / ``off``).
* ``GET  /cost``          — JSON cost summary for the running session (live mode).
* ``GET  /cost/report``   — human-readable ASCII cost report.
* ``/conversations`` — the one conversation window (T32, architecture §7.1). ``POST /conversations``
  starts one with a message, a draft (a text, a file or an idea: its page's "Consult about this"),
  or both; ``POST /conversations/{id}/turns`` adds the next. WDB picks the tools: a first question
  with no draft is answered exactly as :func:`wdb_answer.answer` answers it; a draft gets what the
  knowledge base holds on it; anything later is a consultation turn. ``GET /conversations`` lists
  the caller's (``?q=`` searches them by words, pinned first); ``GET``/``PATCH`` (rename, pin)/
  ``DELETE /conversations/{id}``. Only the owner reaches a conversation, admins included; its text
  never enters the cost log, a log line or an error's body. T47: ``…/turns/{n}/feedback`` rates one
  turn, the only part an admin then reads (``GET /feedback``, which flags one for the scorecard with
  ``PATCH /feedback/{id}/{n}``); ``…/turns/{n}/export`` gives it as text, Markdown or Word.
* Adding and reviewing: ``/items``, ``/review``, ``/merges``; the map: ``/graph``; the Library and Search
  everywhere: ``/library``, ``/search`` (:mod:`wdb_api.items`).
* ``POST /tasks/process/{id}`` — the processing queue's call (a Google identity token, not Clerk).
"""

from __future__ import annotations

import base64
import binascii
import logging
import os
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from cost_sim.rates import label as _model_label
from cost_sim.tracker import CallRecord, CostLog, capture_calls
from wdb_contract import __version__, from_wire, to_wire
from wdb_answer import Backends, answer
from wdb_answer import consult
from wdb_process.read import read_document
from wdb_process.receive import Unreadable
from wdb_store import gate
from wdb_store.models import Conversation, Feedback, Rated, Turn, TurnCost

from . import export
from .auth import Caller, Role, current_user
from .items import backends, matches, store
from .items import router as items_router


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
    lines.append(f"  WDB READ API v{__version__} — LIVE COST TRACKER")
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
    avg_q = sum(r.cost_usd for r in log.records if r.slot not in PROCESSING) / n_q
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

MAX_FILE = 20 * 1024 * 1024  # bytes of a file brought to a conversation
MODE = {"connections": "A", "passages": "B", "numbers": "C"}  # the jobs that answer, by mode
PROCESSING = {"describe", "extract", "match"}  # reading an added item: never a question's cost


class MessageRequest(BaseModel):
    """A message, a draft (at most one of a text, a file as name and base64 bytes, or an idea), or both."""
    message: str = Field("", max_length=20_000)
    text: str | None = None
    file_name: str | None = None
    file_data: str | None = None
    item: str | None = None


class EditRequest(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=120)
    pinned: bool | None = None


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    reason: str = Field("", max_length=2_000)


class FlagRequest(BaseModel):
    scorecard: bool


EXPORT = {"text": "text/plain; charset=utf-8", "markdown": "text/markdown; charset=utf-8",
          "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def _turn(message: str, reply, brought: str | None = None) -> Turn:
    return Turn(message=message, asked=[to_wire(a) for a in reply.asked],
                reply=to_wire(reply), brought=brought)


def _current(t: Turn | Rated) -> dict:
    """A kept turn in today's wire form, however long ago it was kept."""
    return t.model_dump(mode="json") | {"asked": [to_wire(from_wire(a)) for a in t.asked],
                                        "reply": to_wire(from_wire(t.reply)) if t.reply else {}}


def _conversation(c: Conversation) -> dict:
    return c.model_dump(mode="json", by_alias=False, exclude={"owner"}) | {"turns": [_current(t) for t in c.turns]}


def create_app(backends_factory: Callable[[], Backends] | None = None) -> FastAPI:
    """Build the app. ``backends_factory`` is invoked **once** at startup (tests inject Replay
    backends over an in-memory knowledge base). Without one, WDB's one setup is built on first use,
    by an item or a question, from Atlas, GCS and the model APIs (``wdb_api.items.backends``).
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
        summary="HTTP bridge over WDB answering and items",
        version=__version__,
        lifespan=lifespan,
    )
    app.include_router(items_router)
    signed = [Depends(current_user)]

    @app.get("/health")
    def health(request: Request) -> dict:
        """Liveness + platform version + which answering backend serves questions."""
        return {
            "status": "ok",
            "version": __version__,
            "backend": request.app.state.backend_mode,
            "cost_tracking": request.app.state.backend_mode == "live",
        }

    def _backends(request: Request) -> Backends:
        _answering(request)
        return backends(request)

    def _store(request: Request):
        """For a conversation's reads and edits: the store alone, no model client built (:func:`store`)."""
        _answering(request)
        return store(request)

    def _answering(request: Request) -> None:
        if request.app.state.backend_mode == "off":
            raise HTTPException(503, "Answering needs Atlas and the model APIs: set WDB_MONGODB_URI, "
                                     "ANTHROPIC_API_KEY and VOYAGE_API_KEY.")

    def _log_cost(request: Request, since: float, captured: list[CallRecord] | None = None) -> TurnCost | None:
        """Each turn's model calls and cost, for the cost report and the turn itself; never its text (architecture §7.1)."""
        source = captured if captured is not None else request.app.state.cost_log.since(since)
        recs = [r for r in source if r.slot not in PROCESSING]
        if not recs:
            return None
        total_usd = sum(r.cost_usd for r in recs)
        in_tok = sum(r.in_tok for r in recs)
        out_tok = sum(r.out_tok for r in recs)
        cache_write = sum(r.cache_write for r in recs)
        cache_read = sum(r.cache_read for r in recs)
        log = request.app.state.request_log
        log.append({
            "idx": len(log) + 1,
            "question": "(a conversation turn)",
            "modes": sorted({MODE[r.slot] for r in recs if r.slot in MODE}),
            "cost_usd": total_usd,
            "in_tok": in_tok,
            "out_tok": out_tok,
            "ts": since,
            "error": None,
            "calls": [{"slot": r.slot, "model": r.model, "in_tok": r.in_tok, "out_tok": r.out_tok,
                       "cost_usd": round(r.cost_usd, 6)} for r in recs],
        })
        return TurnCost(usd=round(total_usd, 6), in_tok=in_tok, out_tok=out_tok,
                        cache_write=cache_write, cache_read=cache_read, calls=len(recs))

    # ---- conversations: owner only; never logged, never in an error's body (architecture §7.1) ----
    def _draft(req: MessageRequest, b: Backends, who: Caller) -> tuple[str, str, str | None] | None:
        """The draft's text, its name and the item it is; None when the message brings none."""
        given = sum(x is not None for x in (req.text, req.file_data, req.item))
        if given > 1:
            raise HTTPException(422, "Bring one draft at a time: a text, a file or an idea.")
        if not given:
            return None
        if req.item is not None:
            found = b.store.open_items(who.id, False, _id=req.item)  # no admin opening: admin=False
            if not found:
                raise HTTPException(404, "No such item.")
            item = found[0]
            if not gate.allowed(item, gate.Caller(who.id)).consult:
                raise HTTPException(409, "Only an idea WDB has finished reading can be consulted about.")
            text, name, item_id = item.text or item.summary, item.title, item.id
        elif req.file_data is not None:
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
            name, item_id = req.file_name or "", None
        else:
            text, name, item_id = req.text, "", None
        text = text.strip()
        if not text:
            raise HTTPException(422, "The draft is empty.")
        if len(text) > consult.MAX_DOCUMENT:
            raise HTTPException(413, f"The draft is longer than {consult.MAX_DOCUMENT:,} characters: "
                                     "bring the part you want to talk about.")
        return text, name or _named(text), item_id

    def _named(text: str) -> str:
        first = text.splitlines()[0]
        return first if len(first) <= 60 else first[:60].rsplit(" ", 1)[0] + "…"

    def _reply(c: Conversation, message: str, draft, who: Caller, b: Backends) -> Turn:
        """WDB picks the tools; the person never chooses between asking and consulting. In a
        conversation with no draft, a message that is the person's own work (an idea, a proposal)
        becomes the draft, however long it is."""
        if not draft and not c.document and len(message) <= consult.MAX_DOCUMENT and consult.is_draft(message, b):
            draft = (message, _named(message), None)
        if draft:  # a draft arrives: what the knowledge base holds on it, then the message
            c.document, c.document_name, c.item = draft
            message = message or consult.OPENING
            return _turn(message, consult.opening(c, who.id, b, message), brought=c.document_name)
        if not c.document and not c.turns:  # a question on its own: answered exactly as Ask answers it
            return Turn(message=message, asked=[to_wire(answer(message, who.id, "both", b))])
        return _turn(message, consult.turn(c, message, who.id, b))

    def _failed(exc: Exception) -> JSONResponse:
        # The error's type only, in the log and nowhere its text: the conversation stays with its owner.
        logging.getLogger("wdb_api.conversations").error("reply failed: %s", type(exc).__name__)
        return JSONResponse({"error": "WDB could not reply this time. Try again."}, status_code=500)

    def _message(req: MessageRequest, draft) -> str:
        message = req.message.strip()
        if not message and not draft:
            raise HTTPException(422, "Write a message or bring a draft.")
        return message

    @app.post("/conversations")
    def start_conversation(req: MessageRequest, request: Request, who: Caller = Depends(current_user)):
        """Start a conversation with its first message, a draft, or both; it comes back with the reply."""
        b = _backends(request)
        draft = _draft(req, b, who)
        message = _message(req, draft)
        c = Conversation(owner=who.id, title=(draft[1] if draft else message.splitlines()[0])[:120])
        ts = time.time()
        with capture_calls() as turn_recs:
            try:
                t = _reply(c, message, draft, who, b)
            except Exception as exc:
                return _failed(exc)
        t.cost = _log_cost(request, ts, turn_recs)
        c.turns = [t]
        b.store.add_conversation(c)
        return _conversation(b.store.conversation(who.id, c.id))

    @app.get("/conversations")
    def list_conversations(request: Request, who: Caller = Depends(current_user), q: str = "") -> list[dict]:
        """The caller's own conversations, pinned first, then newest; ``q`` keeps those whose title or
        messages hold every word (as Search everywhere finds them)."""
        found = [c for c in _store(request).conversations(who.id)
                 if matches(q, c.title, *(t.message for t in c.turns))]
        return [{"id": c.id, "title": c.title, "created": c.created, "turns": len(c.turns),
                 "draft": bool(c.document_name), "pinned": c.pinned}
                for c in sorted(found, key=lambda c: not c.pinned)]

    def _own(request: Request, who: Caller, conversation_id: str) -> Conversation:
        c = _store(request).conversation(who.id, conversation_id)
        if c is None:
            raise HTTPException(404, "No such conversation.")
        return c

    @app.get("/conversations/{conversation_id}")
    def get_conversation(conversation_id: str, request: Request, who: Caller = Depends(current_user)) -> dict:
        return _conversation(_own(request, who, conversation_id))

    @app.post("/conversations/{conversation_id}/turns")
    def add_turn(conversation_id: str, req: MessageRequest, request: Request,
                 who: Caller = Depends(current_user)):
        """Reply to the caller's next message; the turn is kept with the conversation."""
        c = _own(request, who, conversation_id)
        b = _backends(request)
        draft = _draft(req, b, who)
        if draft and c.document:
            raise HTTPException(409, "This conversation already has a draft: start a new one for another.")
        message = _message(req, draft)
        ts, had = time.time(), c.document
        with capture_calls() as turn_recs:
            try:
                t = _reply(c, message, draft, who, b)
            except Exception as exc:
                return _failed(exc)
        t.cost = _log_cost(request, ts, turn_recs)
        fields = {"document": c.document, "document_name": c.document_name, "item": c.item} if c.document != had else {}
        b.store.add_turn(who.id, c.id, t, **fields)
        return _current(b.store.conversation(who.id, c.id).turns[-1])

    @app.patch("/conversations/{conversation_id}")
    def edit_conversation(conversation_id: str, req: EditRequest, request: Request,
                          who: Caller = Depends(current_user)) -> dict:
        """Rename it, or pin it to the top of the list."""
        _own(request, who, conversation_id)
        fields = req.model_dump(exclude_none=True)
        if "title" in fields:
            fields["title"] = fields["title"].strip() or "Untitled"
        _store(request).edit_conversation(who.id, conversation_id, fields)
        return _conversation(_own(request, who, conversation_id))

    def _kept(c: Conversation, turn: int) -> Turn:
        if not 0 <= turn < len(c.turns):
            raise HTTPException(404, "No such turn.")
        return c.turns[turn]

    @app.post("/conversations/{conversation_id}/turns/{turn}/feedback")
    def rate(conversation_id: str, turn: int, req: FeedbackRequest, request: Request,
             who: Caller = Depends(current_user)) -> dict:
        """Rate one turn: from now on an admin can read that turn, and only that one."""
        _kept(_own(request, who, conversation_id), turn)
        b = _backends(request)
        b.store.rate(who.id, conversation_id, turn, Feedback(rating=req.rating, reason=req.reason.strip()))
        return _current(b.store.conversation(who.id, conversation_id).turns[turn])

    @app.delete("/conversations/{conversation_id}/turns/{turn}/feedback")
    def unrate(conversation_id: str, turn: int, request: Request, who: Caller = Depends(current_user)) -> dict:
        """Withdraw the rating: no admin reads the turn any more."""
        _kept(_own(request, who, conversation_id), turn)
        b = _backends(request)
        b.store.rate(who.id, conversation_id, turn, None)
        return _current(b.store.conversation(who.id, conversation_id).turns[turn])

    @app.get("/conversations/{conversation_id}/turns/{turn}/export")
    def export_turn(conversation_id: str, turn: int, request: Request,
                    format: Literal["text", "markdown", "docx"] = "text",
                    who: Caller = Depends(current_user)) -> Response:
        """One answer or reply with its numbered sources at the end, to copy or download."""
        doc = export.document(_kept(_own(request, who, conversation_id), turn))
        body = export.docx(doc) if format == "docx" else export.markdown(doc) if format == "markdown" else export.text(doc)
        return Response(body, media_type=EXPORT[format])

    def _admin(who: Caller) -> None:
        if who.role is not Role.CURATOR:
            raise HTTPException(403, "Only an admin reads feedback.")

    @app.get("/feedback")
    def feedback(request: Request, who: Caller = Depends(current_user)) -> list[dict]:
        """Admin: every rated turn, newest first, each without the conversation it sits in."""
        _admin(who)
        return [_current(r) for r in _store(request).rated()]

    @app.patch("/feedback/{conversation_id}/{turn}")
    def flag(conversation_id: str, turn: int, req: FlagRequest, request: Request,
             who: Caller = Depends(current_user)) -> dict:
        """Admin: flag a rated turn to add to the scorecard (a flag only; the question goes to
        knowledge_base/ by hand)."""
        _admin(who)
        try:
            _store(request).flag(conversation_id, turn, req.scorecard)
        except LookupError:
            raise HTTPException(404, "No such rated turn.") from None
        return {"scorecard": req.scorecard}

    @app.delete("/conversations/{conversation_id}", status_code=204)
    def delete_conversation(conversation_id: str, request: Request, who: Caller = Depends(current_user)) -> None:
        """Delete the conversation for good."""
        _own(request, who, conversation_id)
        _store(request).delete_conversation(who.id, conversation_id)

    @app.get("/cost", dependencies=signed)
    def get_cost(request: Request) -> dict:
        """JSON cost summary for the current session — all requests since startup."""
        log: CostLog = request.app.state.cost_log
        req_log: list[dict] = request.app.state.request_log
        by_slot = log.by_slot()
        total = log.total_usd()
        n = len(req_log)
        avg = sum(r.cost_usd for r in log.records if r.slot not in PROCESSING) / n if n else 0.0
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
