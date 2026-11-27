"""The companion-note drafter — deterministic, behind an explicit :class:`Drafter` seam.

For a **tabular** file :class:`SubprocessDrafter` runs ``.claude/scripts/dict_enricher.py``
(or an injected ``enricher_runner`` adapter in tests) and fills a Template-A ``## Columns``
block with the actual value domains the script extracts. For PDF/doc it returns a Template-B
scaffold. Column meanings and ``## Grain`` stay scaffolded — domains are real, prose is never
invented.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from .config import DEFAULT_CONFIG, IngestConfig
from .models import ColumnEntry, DraftedNote, SubmissionInput

EnricherRunner = Callable[[Path], dict | None]


class Drafter(Protocol):
    def draft(self, inp: SubmissionInput, staged_path: Path) -> DraftedNote: ...


def _missing(n: int | None) -> str:
    return f" ({n} missing)" if n else ""


def _domain(col: dict) -> str:
    """Render a column's value domain from the enricher's facts (never invented)."""
    kind = col.get("kind")
    miss = _missing(col.get("n_missing"))
    if kind == "categorical":
        vals = ", ".join(str(v) for v in col.get("values", []))
        return f"{col.get('n_distinct')} distinct ∈ {{{vals}}}{miss}"
    if kind == "high_cardinality":
        ex = ", ".join(str(v) for v in col.get("examples", []))
        return f"identifier — {col.get('n_distinct')} distinct (e.g. {ex}){miss}"
    if kind == "numeric":
        return f"range {col.get('min')}–{col.get('max')}{miss}"
    if kind == "datetime":
        return f"{col.get('min')} → {col.get('max')}{miss}"
    if kind == "constant":
        vals = ", ".join(str(v) for v in col.get("values", []))
        return f"constant — {vals}{miss}"
    bits = [f"{k}={col[k]}" for k in ("n_distinct", "min", "max") if col.get(k) is not None]
    return (", ".join(bits) + miss) or "value domain (review)"


def _subprocess_enricher(config: IngestConfig) -> EnricherRunner:
    def _run(path: Path) -> dict | None:
        try:
            proc = subprocess.run(
                ["uv", "run", str(config.enricher), str(path), "--json"],
                cwd=str(config.kb.repo_root),
                capture_output=True,
                text=True,
                timeout=180,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return None
            return json.loads(proc.stdout)
        except (subprocess.SubprocessError, json.JSONDecodeError, OSError):
            return None

    return _run


class SubprocessDrafter:
    """Default drafter: deterministic enricher for tabular files, Template-B scaffold for docs.

    Pass ``enricher_runner`` to test Template-A drafting without spawning ``uv``.
    """

    def __init__(
        self,
        config: IngestConfig = DEFAULT_CONFIG,
        enricher_runner: EnricherRunner | None = None,
    ) -> None:
        self._config = config
        self._run_enricher = enricher_runner or _subprocess_enricher(config)

    def draft(self, inp: SubmissionInput, staged_path: Path) -> DraftedNote:
        base = Path(inp.filename).stem
        if inp.format == "tabular":
            return self._draft_tabular(inp, base, staged_path)
        return _draft_doc(inp, base)

    def _draft_tabular(self, inp: SubmissionInput, base: str, staged_path: Path) -> DraftedNote:
        report = self._run_enricher(staged_path)
        common = dict(
            template="A",
            filename=f"{base}_dict.md",
            title=f"Data dictionary: {inp.filename}",
            related_files=[f"{inp.initiative}_about.md (the initiative this dataset belongs to)"],
        )

        if not report or not report.get("valid", False):
            problems = "; ".join(report.get("problems", [])) if report else "the enricher could not read it"
            return DraftedNote(
                **common,
                summary=f"{inp.filename} — part of the {inp.initiative} initiative. (Auto-drafted; review before approving.)",
                grain="One row = … (state what one row IS in domain terms).",
                columns=[],
                notes_caveats=f"Not a tidy single table yet — {problems}. Reshape to one tidy table, then the value domains can be enriched.",
            )

        columns = [
            ColumnEntry(
                name=col.get("column", "?"),
                meaning="(describe what this column means — review)",
                domain=_domain(col),
            )
            for col in report.get("columns", [])
        ]
        return DraftedNote(
            **common,
            summary=f"{inp.filename} — part of the {inp.initiative} initiative. {report.get('n_rows', '?')} rows × {report.get('n_cols', '?')} columns. (Auto-drafted; value domains are real, review meanings + grain before approving.)",
            grain="One row = … (state what one row IS in domain terms; the value domains below are filled deterministically by the enricher — review the grain).",
            columns=columns,
            notes_caveats="Column value domains were extracted deterministically; meanings and grain need a human/`/curate` pass.",
        )


def _draft_doc(inp: SubmissionInput, base: str) -> DraftedNote:
    return DraftedNote(
        template="B",
        filename=f"{base}_context.md",
        title=f"Context: {inp.filename}",
        summary=f"{inp.filename} — part of the {inp.initiative} initiative. (Auto-drafted scaffold; fill in the summary and concepts, or run /curate, before approving.)",
        key_concepts=["(topics, regions, methods, or entities this file is about — review)"],
        related_files=[f"{inp.initiative}_about.md (the initiative this file belongs to)"],
    )
