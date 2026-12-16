# `read-ui` — WDB read query UI

A local **Next.js + SCSS** read interface over the Phase-A1 API ([`wdb_api`](../wdb_api)). You ask
a question; it sets the answer as a short **annotated paper**: the written answer in a reading
column, each numbered reference's verbatim quote in the margin beside the line that cites it, any
computed figure with its query and rows, and the graph links behind the answer, with the
interactive graph one toggle away. It is **read-only** (it queries, it never adds or edits
knowledge) and **local** (it talks to the local API; nothing is deployed).

Its whole job is to make the system's **honesty legible** — exactly what the API returns, nothing
added:

- **Every part shows its evidence type** in plain words and one colour each — *from documents*
  (a quoted passage), *computed from data* (the SQL + result rows), *graph link* (the relationship
  and the note that states it).
- **Inferred links are marked distinctly** (ochre, dashed, the word "Inferred") — an inferred edge
  never reads as a stated fact.
- **What was not found comes first** — `unanswered` parts sit above the answer, never in a footer.
- A **full refusal** renders as an honest "the knowledge base doesn't cover this", and a verified
  negative as a checked "no", never a blank screen or a fabricated-looking answer.

Mode B's Markdown is rendered (headings, lists, tables) and its `[n]` markers become passage
markers; the reformatting helpers in [`lib/answerFormat.ts`](lib/answerFormat.ts) only re-shape
text and fall back to the raw claim when the shape is unexpected. The visual system lives in
[`styles/tokens.scss`](styles/tokens.scss) and is documented in [`DESIGN.md`](../DESIGN.md).

## Run it (local)

```bash
# 1. Start the Phase-A1 API from the repo root (Replay = key-free, deterministic):
uv run uvicorn wdb_api.app:app          # serves http://127.0.0.1:8000

# 2. In another shell, start the UI:
cd read-ui
npm install
npm run dev                             # http://localhost:3000
```

Open http://localhost:3000 and ask a question, or click an example. The UI shows an honest status
of which backend the API loaded (Replay vs Live).

Point at a different API with `WDB_API_URL` (see [`.env.local.example`](.env.local.example)).

## How it connects to the API

The browser never calls the API cross-origin (the API is left untouched — no CORS middleware added).
Instead, same-origin Next route handlers proxy to it:

| Route | Proxies to | Purpose |
| --- | --- | --- |
| `POST /api/answer` | `POST {WDB_API_URL}/answer` | the question → the full §6 answer, verbatim |
| `GET /api/health` | `GET {WDB_API_URL}/health` | backend (Replay/Live) + reachability |
| `GET /api/source?path=` | reads the repo (read-only) | opens a citation's source note/doc |

## Built against the REAL contract

The renderer targets the **actual** JSON captured from the running API in STEP 0, saved in
[`fixtures/`](fixtures) — one file per state the UI must handle:

| Fixture | Exercises |
| --- | --- |
| `markdown_blend.json` | a live answer: Mode B Markdown with `[n]` markers, a computed figure, 104 associations |
| `single_mode_a.json` | Mode A only — graph-fact claims + associations |
| `quantitative_c.json` | Mode C — a scalar claim **and a figure** (bar chart + SQL + rows) |
| `blended_abc.json` | all three citation shapes at once + EXTRACTED/INFERRED edges |
| `partial_blend.json` | some grounded, some `unanswered` in one answer (`answered: true`) |
| `refusal.json` | a full honest refusal (`answered: false`) |

The TypeScript types in [`lib/contract.ts`](lib/contract.ts) mirror these shapes.

## Add and review (`/add`, `/items/[id]`, `/review`) — the new core

| Route | Who | What it does |
| --- | --- | --- |
| `/add` | everyone | add a file, link, note or idea, private unless "Share with the organisation" is ticked; your items below |
| `/items/[id]` | the owner, admins, anyone once in the organisation | summary, kind, state, what it is about and the connections it states, with quotes; the owner edits and shares; an admin reviewing it approves, returns with a reason, removes wrong links and undoes wrong matches |
| `/review` | admins | items waiting to join the organisation |

[`lib/items.ts`](lib/items.ts) → the same-origin proxy [`app/api/core/[...path]/route.ts`](app/api/core)
→ `WDB_API_URL` ([`wdb_api/items.py`](../wdb_api/items.py)). A file goes from the browser straight to
storage through an upload session the API opens for it. The nav shows these pages; `/contribute`
and `/curate` below stay reachable by URL until the old system is removed (T21).

## Ingestion — the write side (`/contribute` + `/curate`), wired to a REAL backend

Two routes realizing the write-side flow from
[`../docs/ingestion-pipeline-design.md`](../docs/ingestion-pipeline-design.md) — the *second page of
this same product* (same [`styles/tokens.scss`](styles/tokens.scss), root layout/fonts, component
idioms). These are **wired to a real backend** — the [`wdb_ingest`](../wdb_ingest) FastAPI service —
not mock data: submitting really stages a file, drafting really runs the enricher, sign-off really
writes the companion note into the initiative folder in git, and Build really hands off to the pinned
graph build.

| Route | View | What it really does |
| --- | --- | --- |
| `/contribute` | Contributor | upload a file → the enricher drafts the companion note (Template A/B, real value domains for tables) → review/edit → **approve → PENDING** ("awaiting curator review", *cannot go live*) |
| `/curate` | Curator | the **PENDING queue** → review/edit (curator override) → **sign off → writes note to git + QUEUED**, or send back; **Build** hands the queue off to the pinned single-builder build, then publishes QUEUED → BUILT → LIVE |

The **two-stage gate** is enforced **server-side** in [`../wdb_ingest/gate.py`](../wdb_ingest/gate.py)
(not just the UI): the role is derived from the route and sent as a header; a contributor request for
the curator sign-off is refused with **403**. The two views share the one backend, so a contributor
approval really appears in the curator queue.

**How it connects:** [`lib/ingestion/api.ts`](lib/ingestion/api.ts) → the same-origin proxy
[`app/api/ingest/[...path]/route.ts`](app/api/ingest) → `WDB_INGEST_URL` (default
`http://127.0.0.1:8001`). If the service is down, the views show an **honest offline banner** (the read
UI's Live/Replay posture) — they never fabricate data.

```bash
# 1. ingestion backend (write side):
uv run uvicorn wdb_ingest.app:app --port 8001
# 2. read API + UI as above; then open /contribute and /curate.
```

**Build fidelity (important):** the guarded WDB build (the two CLAUDE.md extraction guards + the
canonical-entity remap) only applies in the maintainer's pinned `claude-opus-4-8` `/graphify` session —
it is **not** in the `graphify` CLI. So Build does **not** fake a headless build: it hands the queue off
to the pinned build (surfacing the exact command) and detects completion. See
[`../wdb_ingest/README.md`](../wdb_ingest/README.md).

## Scope

The read side is the Ask page; the write side is the real `wdb_ingest` service above. Local,
production-shaped: the workflow store runs on SQLite or Atlas, blob staging is a swap-in seam for
GCS, and deploy is deferred — see [`../wdb_ingest/README.md`](../wdb_ingest/README.md).
