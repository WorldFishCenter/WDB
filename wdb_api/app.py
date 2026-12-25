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
* ``/claude-key`` — the caller's own Claude API key (T58): ``GET`` its last four characters,
  ``POST`` a new one, ``DELETE`` it. Answering and reading an item use it (:mod:`wdb_api.claude_key`).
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

from cost_sim import report as cost_report
from cost_sim.tracker import CallRecord, CostLog, capture_calls
from wdb_answer import Backends, consult
from wdb_contract import __version__, from_wire, to_wire
from wdb_process import key_refused
from wdb_store.models import Conversation, Feedback, Rated, Turn, TurnCost

from . import export
from .auth import Caller, Role, current_user
from .catalog import matches
from .claude_key import router as key_router, with_own_key
from .items import router as items_router
from .wiring import LIVE, backends, live_env, not_set_up, store


# ── App factory ───────────────────────────────────────────────────────────── #

MAX_FILE = 20 * 1024 * 1024  # bytes of a file brought to a conversation
_DRAFT_STATUS = {"invalid": 422, "not_found": 404, "conflict": 409, "too_large": 413}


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
            "live" if live_env() else "off")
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
    app.include_router(key_router)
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

    def _backends(request: Request, who: Caller) -> Backends:
        """WDB's setup with Claude on the caller's own key (T58)."""
        _answering(request)
        return with_own_key(backends(request), who.id)

    def _store(request: Request):
        """For a conversation's reads and edits: the store alone, no model client built (:func:`store`)."""
        _answering(request)
        return store(request)

    def _answering(request: Request) -> None:
        if request.app.state.backend_mode == "off":
            raise not_set_up(*(k for k in LIVE if not os.environ.get(k)))

    def _log_cost(request: Request, since: float, captured: list[CallRecord] | None = None) -> TurnCost | None:
        """Each turn's model calls and cost, for the cost report and the turn itself; never its text (architecture §7.1)."""
        source = captured if captured is not None else request.app.state.cost_log.since(since)
        summary = cost_report.record_turn(source, request.app.state.request_log, since)
        return TurnCost(**summary) if summary else None

    # ---- conversations: owner only; never logged, never in an error's body (architecture §7.1) ----
    def _decode_file(req: MessageRequest) -> bytes | None:
        if req.file_data is None:
            return None
        try:
            data = base64.b64decode(req.file_data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "The file is not valid base64.") from None
        if len(data) > MAX_FILE:
            raise HTTPException(413, "The file is too large: bring a shorter one, or paste the part that matters.")
        return data

    def _resolve_draft(req: MessageRequest, b: Backends, who: Caller) -> consult.Draft | None:
        file_bytes = _decode_file(req)
        try:
            return consult.resolve_draft(who.id, b, text=req.text, file_name=req.file_name,
                                         file_bytes=file_bytes, item_id=req.item)
        except consult.DraftError as exc:
            raise HTTPException(_DRAFT_STATUS[exc.kind], str(exc)) from None

    def _failed(exc: Exception) -> JSONResponse:
        # The error's type only, in the log and nowhere its text: the conversation stays with its owner.
        logging.getLogger("wdb_api.conversations").error("reply failed: %s", type(exc).__name__)
        if note := key_refused(exc):  # the caller's own key: they can fix it
            return JSONResponse({"error": note}, status_code=400)
        return JSONResponse({"error": "WDB could not reply this time. Try again."}, status_code=500)

    @app.post("/conversations")
    def start_conversation(req: MessageRequest, request: Request, who: Caller = Depends(current_user)):
        """Start a conversation with its first message, a draft, or both; it comes back with the reply."""
        b = _backends(request, who)
        draft = _resolve_draft(req, b, who)
        message = req.message.strip()
        if not message and not draft:
            raise HTTPException(422, "Write a message or bring a draft.")
        c = Conversation(owner=who.id, title=(draft.name if draft else message.splitlines()[0])[:120])
        ts = time.time()
        with capture_calls() as turn_recs:
            try:
                t = consult.dispatch(c, message, draft, who.id, b)
            except consult.DraftError as exc:
                raise HTTPException(_DRAFT_STATUS[exc.kind], str(exc)) from None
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
        b = _backends(request, who)
        draft = _resolve_draft(req, b, who)
        ts, had = time.time(), c.document
        with capture_calls() as turn_recs:
            try:
                t = consult.dispatch(c, req.message, draft, who.id, b)
            except consult.DraftError as exc:
                raise HTTPException(_DRAFT_STATUS[exc.kind], str(exc)) from None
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
        s = _store(request)
        s.rate(who.id, conversation_id, turn, Feedback(rating=req.rating, reason=req.reason.strip()))
        return _current(s.conversation(who.id, conversation_id).turns[turn])

    @app.delete("/conversations/{conversation_id}/turns/{turn}/feedback")
    def unrate(conversation_id: str, turn: int, request: Request, who: Caller = Depends(current_user)) -> dict:
        """Withdraw the rating: no admin reads the turn any more."""
        _kept(_own(request, who, conversation_id), turn)
        s = _store(request)
        s.rate(who.id, conversation_id, turn, None)
        return _current(s.conversation(who.id, conversation_id).turns[turn])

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
        return cost_report.session_summary(
            request.app.state.cost_log,
            request.app.state.request_log,
            tracking=request.app.state.backend_mode == "live",
            started=request.app.state.session_started,
        )

    @app.get("/cost/report", dependencies=signed, response_class=PlainTextResponse)
    def get_cost_report(request: Request) -> str:
        """Human-readable ASCII cost report — open in browser or curl while using the read UI."""
        return cost_report.render_report(
            request.app.state.cost_log,
            request.app.state.request_log,
            mode=request.app.state.backend_mode,
            started=request.app.state.session_started,
            version=__version__,
        )

    return app


app = create_app()
