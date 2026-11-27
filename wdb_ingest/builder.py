"""The single-builder build orchestrator — TRACKED HANDOFF to the pinned ``/graphify`` build.

Finding (see graphify-out/BUILD_INFO.md + CLAUDE.md): the two extraction guards and the
canonical-entity remap are **injected by the maintainer's pinned ``claude-opus-4-8`` session**,
not by the ``graphify`` CLI — so there is no *faithful* headless build. Instead:

  1. ``start_build`` — snapshots ``graphify-out/graph.json`` via :meth:`KnowledgeBase.graph_snapshot`
     (reading NetworkX's canonical ``links`` key), records which QUEUED contributions are handed
     off, and surfaces ``config.pinned_build_command``.
  2. ``poll`` / ``confirm`` — when the real build has run (graph.json changed vs. baseline, or
     the operator confirms), advances the handed-off contributions QUEUED → BUILT → LIVE through
     :func:`wdb_ingest.gate.apply`.

:class:`BuildOrchestrator` holds an instance-scoped lock (no module global) and reads paths
through its injected :class:`~wdb_ingest.config.IngestConfig`.
"""

from __future__ import annotations

import json
import threading

from . import gate
from .config import IngestConfig
from .gate import now_iso
from .models import WorkflowState
from .store import WorkflowStore

_BUILD_KEY = "build"


def _baseline_changed(baseline: dict | None, current: dict | None) -> bool:
    """Did a real build run since handoff? True if mtime advanced or node/link counts changed."""
    if current is None:
        return False
    if baseline is None:
        return True
    b_links = baseline.get("links", baseline.get("edges", 0))
    c_links = current.get("links", current.get("edges", 0))
    return (
        current["mtime"] > baseline["mtime"]
        or current["nodes"] != baseline["nodes"]
        or c_links != b_links
    )


class BuildOrchestrator:
    """Per-workflow single-builder handoff controller."""

    def __init__(self, config: IngestConfig, store: WorkflowStore) -> None:
        self._config = config
        self._store = store
        self._lock = threading.Lock()

    def _read(self) -> dict:
        raw = self._store.meta_get(_BUILD_KEY)
        return json.loads(raw) if raw else {"status": "IDLE"}

    def _write(self, state: dict) -> None:
        self._store.meta_set(_BUILD_KEY, json.dumps(state))

    def _finish(self, state: dict) -> dict:
        current = self._config.kb.graph_snapshot()
        for sub_id in state.get("handed_off_ids", []):
            sub = self._store.get(sub_id)
            if sub and sub.state == WorkflowState.QUEUED:
                sub = gate.apply(sub, "build_built", actor="Single-builder build")
                sub = gate.apply(sub, "build_live", actor="Single-builder build")
                self._store.upsert(sub)
        state.update(
            status="DONE",
            completed_at=now_iso(),
            result=current,
            message=f"Build complete — {len(state.get('handed_off_ids', []))} contribution(s) are now live.",
        )
        self._write(state)
        return state

    def start_build(self) -> dict:
        """Hand the queue off to the pinned build. Idempotent while a handoff is outstanding."""
        with self._lock:
            state = self._read()
            if state.get("status") == "AWAITING_BUILD":
                return state
            queued = self._store.list_submissions(states=[WorkflowState.QUEUED])
            if not queued:
                idle = {"status": "IDLE", "message": "Nothing queued to build."}
                self._write(idle)
                return idle
            baseline = self._config.kb.graph_snapshot()
            ids = [s.id for s in queued]
            for s in queued:
                self._store.upsert(
                    gate.apply(
                        s,
                        "handoff",
                        actor="Build orchestrator",
                        note="Handed off to single-builder build",
                    )
                )
            state = {
                "status": "AWAITING_BUILD",
                "command": self._config.pinned_build_command,
                "model": self._config.pinned_model,
                "baseline": baseline,
                "handed_off_ids": ids,
                "started_at": now_iso(),
                "message": (
                    f"Handed off {len(ids)} contribution(s). Run the pinned build to publish: "
                    f"`{self._config.pinned_build_command}` (pinned {self._config.pinned_model}). "
                    "They go live once the build completes."
                ),
            }
            self._write(state)
            return state

    def poll(self, *, promote: bool = False) -> dict:
        """Return the build status. With ``promote``, auto-detect completion and publish."""
        with self._lock:
            state = self._read()
            if state.get("status") != "AWAITING_BUILD":
                return state
            if promote and _baseline_changed(state.get("baseline"), self._config.kb.graph_snapshot()):
                return self._finish(state)
            return state

    def confirm(self) -> dict:
        """Manual fallback: the operator asserts the pinned build ran — advance handed-off → LIVE."""
        with self._lock:
            state = self._read()
            if state.get("status") != "AWAITING_BUILD":
                return state
            return self._finish(state)
