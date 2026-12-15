---
paths:
  - "wdb_ingest/**"
  - "read-ui/lib/ingestion/**"
  - "read-ui/app/(ingestion)/**"
---

# The ingestion workflow

Design: [docs/ingestion-pipeline-design.md](../../docs/ingestion-pipeline-design.md). The
contribution protocol it implements: [PROTOCOL.md](../../PROTOCOL.md) §2.

## The gate owns the state machine

`wdb_ingest.gate.apply()` is the only function that moves a contribution between states. It
resolves the action against a declared table, checks it, and returns the advanced `Submission` with
its history entry appended.

- `USER_TRANSITIONS` — role-driven; `apply` requires a `role` and refuses the wrong one with 403,
  an illegal from-state with 409.
- `SYSTEM_TRANSITIONS` — the auto-draft, the build's `QUEUED → BUILT → LIVE`, and the annotations
  that record without moving: the handoff, the curator override, the owner's edit
  (`contributor_edit`, `to_state=None`: it stays where it is). `apply` refuses a `role` here: no
  actor may request them.

Each submission's `history` is the audit log: every entry comes from `apply`, so every move and
every note edit records who did it and when. Only a submission's `owner` (Clerk user id) takes its
contributor steps; an admin who adds something is its owner too (`_as_contributor` in `app.py`).

Adding a state or a transition means declaring it in one of those tables. A move absent from both
raises `GateError`.

Stage-1 is the furthest a contributor can move anything (`PENDING`); only a curator signs off to
`QUEUED`; only the build reaches `BUILT`/`LIVE`. `gate.contributor_reachable_states()` proves it,
and `wdb_ingest/tests/test_gate_is_sole_mutator.py` pins the property.

## Writes to the knowledge base

`validate_placement()` runs before anything touches staging OR the knowledge base — on `submit()`,
on `edit_draft()` (validating `draft.filename`), and again in `_promote_to_git()`: the initiative
must be in `config.initiatives` and every filename must be a plain single-segment name.

`_promote_to_git()` **writes into the knowledge-base folder**, which git no longer tracks (PR #23) —
nothing is committed anywhere. [Roadmap](../../docs/platform-roadmap.md) D1 moves this write to GCS.

## The build handoff

There is no faithful headless build: the two extraction guards and the canonical-entity remap are
injected by the maintainer's pinned session, not by the `graphify` CLI
([CLAUDE.md](../../CLAUDE.md)). So `BuildOrchestrator` hands off rather than pretending — it
snapshots `graph.json` via `KnowledgeBase.graph_snapshot()` (reading NetworkX's `links` key),
records the handed-off ids, and surfaces `config.pinned_build_command` for a human to run.

`poll_build(promote=…)` splits read from write: everyone may read the build status, and only a
curator's poll publishes.

## Configuration and adapters

`IngestionWorkflow` owns `IngestConfig` (built from `wdb_paths.KnowledgeBase`), `WorkflowStore`,
`Drafter`, and an instance-scoped build lock — no mutable module globals. Tests construct an
isolated `IngestionWorkflow(IngestConfig.from_kb(...), store, drafter=...)` without monkeypatching.

## The note the contributor approves

`wdb_ingest/notes.py::note_to_markdown` is the single source of truth for PROTOCOL §6/§8 markdown.
The UI previews it through `POST /preview` rather than maintaining a second TypeScript serializer.
