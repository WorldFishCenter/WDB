"""FastAPI app for the ingestion workflow — the write-side counterpart to ``wdb_api``.

Thin HTTP bridge over :class:`~wdb_ingest.service.IngestionWorkflow`. Run locally::

    uv run uvicorn wdb_ingest.app:app --port 8001
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .config import DEFAULT_CONFIG
from .gate import GateError
from .models import DraftedNote, Provenance, Role, Submission, SubmissionInput
from .service import IngestionWorkflow, InvalidPlacement, NotFound
from .store import SqliteWorkflowStore


def _identity(request: Request) -> tuple[Role, str]:
    role = Role.CURATOR if request.headers.get("X-WDB-Role", "").lower() == "curator" else Role.CONTRIBUTOR
    user = request.headers.get("X-WDB-User") or role.value
    return role, user


def _dump(sub: Submission) -> dict:
    return sub.model_dump(by_alias=True)


class RejectBody(BaseModel):
    reason: str = ""


class PreviewBody(BaseModel):
    note: DraftedNote
    provenance: Provenance


def _default_workflow() -> IngestionWorkflow:
    return IngestionWorkflow(DEFAULT_CONFIG, SqliteWorkflowStore(DEFAULT_CONFIG.db_path))


def create_app(workflow_factory: Callable[[], IngestionWorkflow] | None = None) -> FastAPI:
    app = FastAPI(
        title="WDB ingestion API",
        summary="Write-side workflow: submit → draft → two-stage gate → single-builder build handoff (local)",
    )
    wf: IngestionWorkflow = (workflow_factory or _default_workflow)()

    @app.exception_handler(GateError)
    async def _gate_err(request: Request, exc: GateError):  # noqa: ANN202
        return JSONResponse(status_code=403 if exc.forbidden else 409, content={"error": str(exc)})

    @app.exception_handler(NotFound)
    async def _not_found(request: Request, exc: NotFound):  # noqa: ANN202
        return JSONResponse(status_code=404, content={"error": f"No such submission: {exc}"})

    @app.exception_handler(InvalidPlacement)
    async def _bad_placement(request: Request, exc: InvalidPlacement):  # noqa: ANN202
        return JSONResponse(status_code=400, content={"error": str(exc)})

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "store": type(wf.store).__name__,
            "root": str(wf.config.kb.repo_root),
        }

    @app.get("/config")
    def get_config() -> dict:
        """Canonical ingestion configuration (initiatives, pinned model, build command)."""
        return {
            "initiatives": list(wf.config.initiatives),
            "pinned_model": wf.config.pinned_model,
            "pinned_build_command": wf.config.pinned_build_command,
        }

    @app.post("/preview")
    def preview(body: PreviewBody) -> dict:
        """Render canonical PROTOCOL §6/§8 markdown (the exact bytes promotion writes to git)."""
        return {"markdown": wf.preview_note(body.note, body.provenance)}

    @app.get("/submissions")
    def list_submissions(request: Request) -> list[dict]:
        role, user = _identity(request)
        return [_dump(s) for s in wf.list_for_role(role, user)]

    @app.get("/submissions/{sub_id}")
    def get_submission(sub_id: str) -> dict:
        return _dump(wf.get(sub_id))

    @app.post("/submit")
    async def submit(
        request: Request,
        filename: str,
        format: str,
        initiative: str,
        size_label: str = "",
        author: str = "",
        source_url: str = "",
    ) -> dict:
        _, user = _identity(request)
        body = await request.body()
        inp = SubmissionInput(
            filename=filename,
            format=format,
            sizeLabel=size_label,
            initiative=initiative,
            author=author,
            sourceUrl=source_url,
        )
        return _dump(wf.submit(inp, body, contributor=user))

    # ── contributor transitions ──
    @app.post("/submissions/{sub_id}/open-review")
    def open_review(sub_id: str, request: Request) -> dict:
        role, user = _identity(request)
        return _dump(wf.act(sub_id, "open_for_review", role, actor=user))

    @app.post("/submissions/{sub_id}/approve")
    def approve(sub_id: str, request: Request) -> dict:
        role, user = _identity(request)
        return _dump(wf.act(sub_id, "approve", role, actor=user))

    @app.post("/submissions/{sub_id}/resubmit")
    def resubmit(sub_id: str, request: Request) -> dict:
        role, user = _identity(request)
        return _dump(wf.act(sub_id, "resubmit", role, actor=user))

    @app.patch("/submissions/{sub_id}/draft")
    def edit_draft(sub_id: str, draft: DraftedNote, request: Request) -> dict:
        role, user = _identity(request)
        return _dump(wf.edit_draft(sub_id, draft, role, actor=user))

    # ── curator transitions ──
    @app.post("/submissions/{sub_id}/curator-approve")
    def curator_approve(sub_id: str, request: Request) -> dict:
        role, user = _identity(request)
        return _dump(wf.act(sub_id, "curator_approve", role, actor=user))

    @app.post("/submissions/{sub_id}/reject")
    def reject(sub_id: str, body: RejectBody, request: Request) -> dict:
        role, user = _identity(request)
        return _dump(wf.act(sub_id, "reject", role, actor=user, reason=body.reason))

    # ── single-builder build (tracked handoff) — curator/maintainer only ──
    def _require_curator(request: Request) -> None:
        role, _ = _identity(request)
        if role != Role.CURATOR:
            raise GateError("Only the curator/maintainer can run the build.", forbidden=True)

    @app.post("/build")
    def build(request: Request) -> dict:
        _require_curator(request)
        return wf.start_build()

    @app.get("/build/status")
    def build_status(request: Request) -> dict:
        role, _ = _identity(request)
        return wf.poll_build(promote=role == Role.CURATOR)

    @app.post("/build/confirm")
    def build_confirm(request: Request) -> dict:
        _require_curator(request)
        return wf.confirm_build()

    @app.post("/reset")
    def reset(request: Request) -> dict:
        """Wipe the workflow store (dev/test affordance) — curator only."""
        _require_curator(request)
        wf.reset()
        return {"status": "reset"}

    return app


app = create_app()
