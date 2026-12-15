"""FastAPI app for the ingestion workflow — the write-side counterpart to ``wdb_api``.

Thin HTTP bridge over :class:`~wdb_ingest.service.IngestionWorkflow`. Run locally::

    uv run uvicorn wdb_ingest.app:app --port 8001
"""

from __future__ import annotations

from collections.abc import Callable

from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .auth import Caller, current_user
from .config import DEFAULT_CONFIG
from .gate import GateError, can_edit_draft
from .models import DraftedNote, Provenance, Role, Submission, SubmissionInput
from .service import IngestionWorkflow, InvalidPlacement, NotFound
from .store import MongoWorkflowStore, SqliteWorkflowStore


Who = Annotated[Caller, Depends(current_user)]
Signed = [Depends(current_user)]


def _dump(sub: Submission) -> dict:
    return sub.model_dump(by_alias=True)


class RejectBody(BaseModel):
    reason: str = ""


class PreviewBody(BaseModel):
    note: DraftedNote
    provenance: Provenance


def _default_workflow() -> IngestionWorkflow:
    cfg = DEFAULT_CONFIG
    store = MongoWorkflowStore(cfg.mongodb_uri) if cfg.mongodb_uri else SqliteWorkflowStore(cfg.db_path)
    return IngestionWorkflow(cfg, store)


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

    @app.get("/config", dependencies=Signed)
    def get_config() -> dict:
        """Canonical ingestion configuration (initiatives, pinned model, build command)."""
        return {
            "initiatives": list(wf.config.initiatives),
            "pinned_model": wf.config.pinned_model,
            "pinned_build_command": wf.config.pinned_build_command,
        }

    @app.post("/preview", dependencies=Signed)
    def preview(body: PreviewBody) -> dict:
        """Render canonical PROTOCOL §6/§8 markdown (the exact bytes promotion writes to git)."""
        return {"markdown": wf.preview_note(body.note, body.provenance)}

    @app.get("/submissions")
    def list_submissions(who: Who) -> list[dict]:
        return [_dump(s) for s in wf.list_for_role(who.role, who.id)]

    @app.get("/submissions/{sub_id}", dependencies=Signed)
    def get_submission(sub_id: str) -> dict:
        return _dump(wf.get(sub_id))

    @app.post("/submit")
    async def submit(
        request: Request,
        who: Who,
        filename: str,
        format: str,
        initiative: str,
        size_label: str = "",
        author: str = "",
        source_url: str = "",
    ) -> dict:
        body = await request.body()
        inp = SubmissionInput(
            filename=filename,
            format=format,
            sizeLabel=size_label,
            initiative=initiative,
            author=author,
            sourceUrl=source_url,
        )
        return _dump(wf.submit(inp, body, contributor=who.name, owner=who.id))

    # ── contributor transitions ──
    def _as_contributor(sub_id: str, who: Caller) -> Role:
        """Only a submission's owner takes its contributor steps; admins own what they add too."""
        if wf.get(sub_id).owner == who.id:
            return Role.CONTRIBUTOR
        if who.role == Role.CONTRIBUTOR:
            raise GateError("Only the person who added this contribution can do that.", forbidden=True)
        return who.role

    @app.post("/submissions/{sub_id}/open-review")
    def open_review(sub_id: str, who: Who) -> dict:
        return _dump(wf.act(sub_id, "open_for_review", _as_contributor(sub_id, who), actor=who.name))

    @app.post("/submissions/{sub_id}/approve")
    def approve(sub_id: str, who: Who) -> dict:
        return _dump(wf.act(sub_id, "approve", _as_contributor(sub_id, who), actor=who.name))

    @app.post("/submissions/{sub_id}/resubmit")
    def resubmit(sub_id: str, who: Who) -> dict:
        return _dump(wf.act(sub_id, "resubmit", _as_contributor(sub_id, who), actor=who.name))

    @app.patch("/submissions/{sub_id}/draft")
    def edit_draft(sub_id: str, draft: DraftedNote, who: Who) -> dict:
        # The owner edits as contributor while checking; once it is pending, an admin edits as curator.
        role = _as_contributor(sub_id, who)
        if not can_edit_draft(role, wf.get(sub_id).state):
            role = who.role
        return _dump(wf.edit_draft(sub_id, draft, role, actor=who.name))

    # ── curator transitions ──
    @app.post("/submissions/{sub_id}/curator-approve")
    def curator_approve(sub_id: str, who: Who) -> dict:
        return _dump(wf.act(sub_id, "curator_approve", who.role, actor=who.name))

    @app.post("/submissions/{sub_id}/reject")
    def reject(sub_id: str, body: RejectBody, who: Who) -> dict:
        return _dump(wf.act(sub_id, "reject", who.role, actor=who.name, reason=body.reason))

    # ── single-builder build (tracked handoff) — curator/maintainer only ──
    def _require_curator(who: Who) -> None:
        if who.role != Role.CURATOR:
            raise GateError("Only the curator/maintainer can run the build.", forbidden=True)

    @app.post("/build", dependencies=[Depends(_require_curator)])
    def build() -> dict:
        return wf.start_build()

    @app.get("/build/status")
    def build_status(who: Who) -> dict:
        return wf.poll_build(promote=who.role == Role.CURATOR)

    @app.post("/build/confirm", dependencies=[Depends(_require_curator)])
    def build_confirm() -> dict:
        return wf.confirm_build()

    @app.post("/reset", dependencies=[Depends(_require_curator)])
    def reset() -> dict:
        """Wipe the workflow store (dev/test affordance) — curator only."""
        wf.reset()
        return {"status": "reset"}

    return app


app = create_app()
