"""Settings for the ingestion workflow. **Paths come from :mod:`wdb_paths`, not from here.**

:class:`IngestConfig` bundles a :class:`~wdb_paths.KnowledgeBase` with the ingestion-local
state/staging/enricher paths so :class:`~wdb_ingest.service.IngestionWorkflow` and its tests
construct an isolated configuration directly — zero mutable module globals and zero ambient
env leakage when constructing from a specific :class:`~wdb_paths.KnowledgeBase`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

from wdb_paths import DEFAULT_KB, KNOWN_INITIATIVES, KnowledgeBase

# The pinned build command the maintainer runs (the only place the two CLAUDE.md guards + the
# canonical-entity remap apply). Surfaced by the build orchestrator as the handoff command.
PINNED_BUILD_COMMAND = "/graphify knowledge_base --update"
PINNED_MODEL = "claude-opus-4-8"


@dataclass(frozen=True)
class IngestConfig:
    """Constructible, immutable configuration for one ingestion workflow instance."""

    kb: KnowledgeBase
    state_dir: Path
    staging_dir: Path
    db_path: Path
    enricher: Path
    initiatives: tuple[str, ...] = KNOWN_INITIATIVES
    pinned_build_command: str = PINNED_BUILD_COMMAND
    pinned_model: str = PINNED_MODEL
    # Atlas connection string (WDB_MONGODB_URI); None keeps the workflow on SQLite at db_path.
    mongodb_uri: str | None = field(default=None, repr=False)

    @classmethod
    def from_kb(
        cls,
        kb: KnowledgeBase | None = None,
        *,
        state_dir: Path | None = None,
        staging_dir: Path | None = None,
        db_path: Path | None = None,
        enricher: Path | None = None,
    ) -> IngestConfig:
        """Pure derivation from ``kb`` — never reads ambient environment variables."""
        resolved_kb = kb or DEFAULT_KB
        s_dir = state_dir or (resolved_kb.repo_root / "wdb_ingest" / "_state")
        st_dir = staging_dir or (resolved_kb.repo_root / "wdb_ingest" / "_staging")
        db = db_path or (s_dir / "workflow.db")
        enr = enricher or (resolved_kb.repo_root / ".claude" / "scripts" / "dict_enricher.py")
        return cls(
            kb=resolved_kb,
            state_dir=s_dir,
            staging_dir=st_dir,
            db_path=db,
            enricher=enr,
            initiatives=resolved_kb.initiatives,
        )

    @classmethod
    def from_env(
        cls,
        kb: KnowledgeBase | None = None,
        env: dict[str, str] | os._Environ[str] | None = None,
    ) -> IngestConfig:
        """Resolve config from environment (``WDB_INGEST_DB`` and ``WDB_MONGODB_URI``, each if non-empty)."""
        src = os.environ if env is None else env
        resolved_kb = kb or KnowledgeBase.from_env(src)
        db_override = src.get("WDB_INGEST_DB")
        cfg = cls.from_kb(resolved_kb, db_path=Path(db_override) if db_override else None)
        return replace(cfg, mongodb_uri=src.get("WDB_MONGODB_URI") or None)

    def ensure_dirs(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.staging_dir.mkdir(parents=True, exist_ok=True)


DEFAULT_CONFIG = IngestConfig.from_env(DEFAULT_KB)

# Backward-compatible immutable aliases derived from DEFAULT_CONFIG (never re-derived).
WDB_ROOT = DEFAULT_CONFIG.kb.repo_root
KB_ROOT = DEFAULT_CONFIG.kb.kb_root
GRAPHIFY_OUT = DEFAULT_CONFIG.kb.graphify_out
GRAPH_JSON = DEFAULT_CONFIG.kb.graph_json
BUILD_INFO = DEFAULT_CONFIG.kb.build_info
STATE_DIR = DEFAULT_CONFIG.state_dir
STAGING_DIR = DEFAULT_CONFIG.staging_dir
DB_PATH = DEFAULT_CONFIG.db_path
ENRICHER = DEFAULT_CONFIG.enricher
INITIATIVES: tuple[str, ...] = DEFAULT_CONFIG.initiatives
