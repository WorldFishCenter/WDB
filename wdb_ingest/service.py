"""The ingestion workflow module — stage, draft, gate-checked transitions, git handoff, build.

:class:`IngestionWorkflow` is the single deep module owning the write-side lifecycle:
configuration (:class:`~wdb_ingest.config.IngestConfig`), persistence (:class:`WorkflowStore`),
drafting (:class:`~wdb_ingest.drafting.Drafter`), placement validation, canonical markdown
rendering, and the single-builder handoff (:class:`~wdb_ingest.builder.BuildOrchestrator`).

Invariants enforced at this module's interface:

1. :func:`wdb_ingest.gate.apply` is the **sole** function that moves a contribution between states.
2. :func:`validate_placement` runs before anything touches staging OR the knowledge base — on
   ``submit()``, on ``edit_draft()`` (validating ``draft.filename``), and again on promotion.
3. No mutable module globals: tests construct ``IngestionWorkflow(config, store, drafter=...)``
   against a temp :class:`~wdb_paths.KnowledgeBase` with zero monkeypatching.
"""

from __future__ import annotations

import shutil
import threading
import uuid
from collections.abc import Sequence
from pathlib import Path

from wdb_paths import KNOWN_INITIATIVES

from . import gate
from .builder import BuildOrchestrator
from .config import IngestConfig
from .drafting import Drafter, SubprocessDrafter
from .gate import now_iso
from .models import DraftedNote, Provenance, Role, Submission, SubmissionInput, WorkflowState
from .notes import note_to_markdown
from .store import WorkflowStore


class NotFound(Exception):
    pass


class InvalidPlacement(ValueError):
    """Target initiative or filename is not a legal placement inside the knowledge base."""


def validate_filename(filename: str) -> None:
    """Require a plain single-segment filename — never empty, never containing path separators."""
    p = Path(filename)
    if not filename or filename in (".", "..") or p.name != filename or "/" in filename or "\\" in filename:
        raise InvalidPlacement(f"Filename must be a plain name without path segments: {filename!r}")


def validate_placement(
    initiative: str,
    filename: str,
    *,
    initiatives: Sequence[str] = KNOWN_INITIATIVES,
) -> None:
    """Refuse unknown initiatives and path-bearing filenames before touching the filesystem."""
    if initiative not in initiatives:
        raise InvalidPlacement(
            f"Unknown initiative {initiative!r}. Must be one of: {', '.join(initiatives)}."
        )
    validate_filename(filename)


def _new_id() -> str:
    return f"sub_{uuid.uuid4().hex[:10]}"


class IngestionWorkflow:
    """Deep module owning the full write-side ingestion lifecycle."""

    def __init__(
        self,
        config: IngestConfig,
        store: WorkflowStore,
        drafter: Drafter | None = None,
    ) -> None:
        self.config = config
        self.store = store
        self.drafter: Drafter = drafter or SubprocessDrafter(config)
        self._builder = BuildOrchestrator(config, store)

    def _staged_path(self, sub: Submission) -> Path:
        return self.config.staging_dir / sub.id / sub.filename

    def get(self, sub_id: str) -> Submission:
        sub = self.store.get(sub_id)
        if not sub:
            raise NotFound(sub_id)
        return sub

    def list_for_role(self, role: Role, user: str) -> list[Submission]:
        """Contributor sees their own submissions; curator sees the whole board."""
        if role == Role.CONTRIBUTOR:
            return self.store.list_submissions(contributor=user)
        return self.store.list_submissions()

    def submit(
        self,
        inp: SubmissionInput,
        file_bytes: bytes,
        contributor: str,
        *,
        owner: str | None = None,
        background: bool = True,
    ) -> Submission:
        """Create a SUBMITTED contribution: validate, stage bytes, stamp provenance, kick draft."""
        validate_placement(inp.initiative, inp.filename, initiatives=self.config.initiatives)
        self.config.ensure_dirs()
        sub_id = _new_id()
        sub = Submission(
            id=sub_id,
            filename=inp.filename,
            format=inp.format,
            sizeLabel=inp.size_label,
            initiative=inp.initiative,
            targetPlacement=f"{inp.initiative}/{inp.filename}",
            state=WorkflowState.SUBMITTED,
            provenance=Provenance(
                contributor=contributor,
                author=inp.author or contributor,
                captured_at=now_iso(),
                source_url=inp.source_url or f"upload://{inp.filename}",
            ),
            draft=None,
            curatorEdited=False,
            history=[{"state": "SUBMITTED", "at": now_iso(), "actor": contributor}],
            owner=owner or contributor,
        )
        staged = self._staged_path(sub)
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(file_bytes)
        self.store.upsert(sub)

        if background:
            threading.Thread(target=self.run_draft, args=(sub_id,), daemon=True).start()
        else:
            self.run_draft(sub_id)
        return self.store.get(sub_id) or sub

    def run_draft(self, sub_id: str) -> Submission | None:
        """SUBMITTED → DRAFTED: run the configured drafter adapter and attach the note."""
        sub = self.store.get(sub_id)
        if not sub or sub.state != WorkflowState.SUBMITTED:
            return sub
        inp = SubmissionInput(
            filename=sub.filename,
            format=sub.format,
            sizeLabel=sub.size_label,
            initiative=sub.initiative,
            author=sub.provenance.author,
            sourceUrl=sub.provenance.source_url,
        )
        note = self.drafter.draft(inp, self._staged_path(sub))
        validate_filename(note.filename)
        drafted = gate.apply(sub, "autodraft", actor="Auto-draft (enrich + scaffold)").model_copy(
            update={"draft": note}
        )
        self.store.upsert(drafted)
        return drafted

    def act(
        self,
        sub_id: str,
        action: str,
        role: Role,
        *,
        actor: str | None = None,
        reason: str | None = None,
    ) -> Submission:
        """Apply a role-driven transition (gate-checked). ``curator_approve`` writes to git first."""
        sub = self.get(sub_id)
        actor = actor or role.value
        note = {
            "approve": "Approved for curator review",
            "resubmit": "Re-submitted after revision",
            "open_for_review": None,
            "curator_approve": "Signed off — file and note added to the knowledge base; queued for build",
            "reject": (f"Returned to contributor: {reason}" if reason else "Returned to contributor"),
        }.get(action)

        # Compute the gate transition first (pure — raises 403/409 before any disk write).
        updated = gate.apply(sub, action, role=role, actor=actor, note=note)
        if action == "reject":
            updated = updated.model_copy(update={"rejection_reason": reason})
        elif action == "resubmit":
            updated = updated.model_copy(update={"rejection_reason": None})

        if action == "curator_approve":
            self._promote_to_git(sub)

        self.store.upsert(updated)
        return updated

    def edit_draft(
        self,
        sub_id: str,
        draft: DraftedNote,
        role: Role,
        *,
        actor: str | None = None,
    ) -> Submission:
        """Edit the drafted note (contributor while reviewing; curator override while pending)."""
        sub = self.get(sub_id)
        if not gate.can_edit_draft(role, sub.state):
            raise gate.GateError(
                f"Role {role.value!r} may not edit the draft in state {sub.state.value}.",
                forbidden=True,
            )
        # Validate draft.filename at the edit seam so a crafted path cannot escape KB_ROOT later.
        validate_filename(draft.filename)
        updated = sub.model_copy(update={"draft": draft})
        if role == Role.CURATOR:
            updated = gate.apply(
                updated,
                "curator_override",
                actor=actor or "curator",
                note="Curator override: edited draft",
            ).model_copy(update={"curator_edited": True})
        else:
            updated = gate.apply(updated, "contributor_edit", actor=actor or "contributor", note="Edited the note")
        self.store.upsert(updated)
        return updated

    def preview_note(self, note: DraftedNote, provenance: Provenance) -> str:
        """Render the canonical PROTOCOL §6/§8 markdown (the exact bytes promotion writes)."""
        return note_to_markdown(note, provenance)

    def _promote_to_git(self, sub: Submission) -> None:
        """Copy the staged file into its initiative folder and write the companion note to git."""
        validate_placement(sub.initiative, sub.filename, initiatives=self.config.initiatives)
        if sub.draft:
            validate_placement(sub.initiative, sub.draft.filename, initiatives=self.config.initiatives)

        target_dir = self.config.kb.kb_root / sub.initiative
        target_dir.mkdir(parents=True, exist_ok=True)

        staged = self._staged_path(sub)
        if staged.exists():
            shutil.copy2(staged, target_dir / sub.filename)

        if sub.draft:
            (target_dir / sub.draft.filename).write_text(
                note_to_markdown(sub.draft, sub.provenance),
                encoding="utf-8",
            )

    # ── Single-builder build handoff ─────────────────────────────────────── #

    def start_build(self) -> dict:
        return self._builder.start_build()

    def poll_build(self, *, promote: bool = False) -> dict:
        return self._builder.poll(promote=promote)

    def confirm_build(self) -> dict:
        return self._builder.confirm()

    def reset(self) -> None:
        self.store.reset()
