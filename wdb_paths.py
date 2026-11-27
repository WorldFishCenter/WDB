"""The one place WDB resolves the repo root, the knowledge-base root, and KB reads.

WDB separates two trees with different lifecycles (see
[docs/production-stack-design.md](docs/production-stack-design.md) §1.1):

* **REPO_ROOT** — the application: the modes, the router, the services, `.claude/`,
  `pyproject.toml`. Changes on release.
* **KB_ROOT** — the knowledge base: the initiative folders (`peskas/`, `fasa/`, …) plus the
  built graph in `graphify-out/`. Changes on contribution.

:class:`KnowledgeBase` is the deep module that owns KB paths, canonical ``graph.json`` loading
(reading NetworkX's ``links`` key, never ``edges``), graph snapshots, initiative discovery, and
path-traversal-safe source resolution. Callers and tests construct a :class:`KnowledgeBase`
directly instead of reloading module globals or re-deriving paths across languages.

**Paths stay KB-root-relative.** Every ``source_file`` in ``graph.json``, every catalog table key
and every citation is relative to ``KB_ROOT``, never to ``REPO_ROOT`` — so a table is
``peskas/kenya_validated_trips.csv``, never ``knowledge_base/peskas/…``. That is deliberate: the
first path segment is an **initiative name** throughout the system.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

#: The curated initiative folders in the knowledge base (single source of truth for ingestion
#: placement validation and UI dropdowns).
KNOWN_INITIATIVES: tuple[str, ...] = (
    "peskas",
    "fasa",
    "data_harmonization",
    "digital_transformation_accelerator",
    "ssf_research",
)

# Directories under a KB root that never represent initiatives.
_NON_INITIATIVE_DIRS = {
    ".git", ".github", ".claude", "__pycache__", ".venv", "venv",
    "node_modules", "dist", "build", ".eggs", ".pytest_cache", ".index",
    "graphify-out",
}


def load_graph_json(graph_path: Path | str) -> dict:
    """Parse ``graph.json`` and return the raw NetworkX node-link dict."""
    return json.loads(Path(graph_path).read_text(encoding="utf-8"))


def load_graph(graph_path: Path | str) -> tuple[list[dict], list[dict]]:
    """Load ``(nodes, links)`` from ``graph.json``."""
    data = load_graph_json(graph_path)
    return data.get("nodes", []), data.get("links", [])


@dataclass(frozen=True)
class KnowledgeBase:
    """Constructible handle for one WDB knowledge base + its companion app repo."""

    kb_root: Path
    repo_root: Path
    index_dir: Path
    initiatives: tuple[str, ...] = KNOWN_INITIATIVES

    @classmethod
    def from_env(cls, env: dict[str, str] | os._Environ[str] | None = None) -> KnowledgeBase:
        """Resolve roots from environment variables (using ``or`` so empty strings fall back)."""
        src = os.environ if env is None else env
        repo_root = Path(
            src.get("WDB_REPO") or src.get("WDB_ROOT") or Path(__file__).resolve().parent
        )
        kb_root = Path(src.get("WDB_KB") or repo_root / "knowledge_base")
        index_dir = Path(src.get("WDB_INDEX") or kb_root / ".index")
        return cls(kb_root=kb_root, repo_root=repo_root, index_dir=index_dir)

    @classmethod
    def from_root(
        cls,
        kb_root: Path | str,
        *,
        repo_root: Path | str | None = None,
        index_dir: Path | str | None = None,
        initiatives: tuple[str, ...] = KNOWN_INITIATIVES,
    ) -> KnowledgeBase:
        """Construct a :class:`KnowledgeBase` rooted at an explicit directory (e.g. a temp KB)."""
        kb = Path(kb_root)
        repo = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parent
        idx = Path(index_dir) if index_dir is not None else kb / ".index"
        return cls(kb_root=kb, repo_root=repo, index_dir=idx, initiatives=initiatives)

    @property
    def graphify_out(self) -> Path:
        return self.kb_root / "graphify-out"

    @property
    def graph_json(self) -> Path:
        return self.graphify_out / "graph.json"

    @property
    def build_info(self) -> Path:
        return self.graphify_out / "BUILD_INFO.md"

    def load_graph_raw(self) -> dict:
        """Read and return the parsed ``graph.json`` payload."""
        return load_graph_json(self.graph_json)

    def load_graph(self) -> tuple[list[dict], list[dict]]:
        """Read ``(nodes, links)`` from this KB's ``graph.json``."""
        return load_graph(self.graph_json)

    def graph_snapshot(self) -> dict | None:
        """Counts + mtime of the current built graph, or ``None`` if absent/unreadable.

        Reads NetworkX's canonical ``links`` key (falling back to ``edges`` only if a legacy
        fixture wrote it), so edge-count changes are detected on real builds.
        """
        if not self.graph_json.exists():
            return None
        try:
            data = self.load_graph_raw()
            links = data.get("links")
            if links is None:
                links = data.get("edges", [])
            return {
                "nodes": len(data.get("nodes", [])),
                "links": len(links),
                "mtime": self.graph_json.stat().st_mtime,
            }
        except (json.JSONDecodeError, OSError):
            return None

    def corpus_initiatives(self) -> set[str]:
        """First-segment initiative folders present under ``kb_root``."""
        if not self.kb_root.is_dir():
            return set()
        found: set[str] = set()
        for entry in self.kb_root.iterdir():
            if not entry.is_dir():
                continue
            name = entry.name
            if name.startswith(".") or name in _NON_INITIATIVE_DIRS or name.endswith(".egg-info"):
                continue
            # Only count directories that hold at least one file (matches walk_corpus).
            if any(p.is_file() for p in entry.rglob("*")):
                found.add(name)
        return found

    def resolve_source(self, rel: str) -> Path | None:
        """Resolve a KB-relative path inside ``kb_root``, or ``None`` if it would escape."""
        if not rel or not rel.strip():
            return None
        if Path(rel).is_absolute():
            return None
        base = self.kb_root.resolve()
        candidate = (base / rel).resolve()
        if candidate == base or not candidate.is_relative_to(base):
            return None
        return candidate


DEFAULT_KB = KnowledgeBase.from_env()

#: Module-level defaults kept for backward compatibility with existing callers.
REPO_ROOT = DEFAULT_KB.repo_root
KB_ROOT = DEFAULT_KB.kb_root
GRAPHIFY_OUT = DEFAULT_KB.graphify_out
GRAPH_JSON = DEFAULT_KB.graph_json
BUILD_INFO = DEFAULT_KB.build_info
INDEX_DIR = DEFAULT_KB.index_dir
