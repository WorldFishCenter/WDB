# Running WDB — the one reproducible environment

WDB runs entirely under **its own** environment now: all three modes (A/B/C), the router
harness, and every test suite share **one** declared dependency set, recreatable from
[pyproject.toml](pyproject.toml) + the committed [uv.lock](uv.lock) — no borrowed venv, no
"and also `pip install duckdb` by hand". (Historically this ran under `civ-kb/.venv`; that
coupling is gone. `civ-kb/` stays on disk but WDB no longer depends on it.)

## Prerequisites

- **Python 3.14** — pinned in [.python-version](.python-version); declared `>=3.14,<3.15` in
  the manifest. Exact-minor pin, matching the pinned-model reproducibility discipline
  ([CLAUDE.md](CLAUDE.md) §"Build model & provenance").
- **[uv](https://docs.astral.sh/uv/)** (developed against 0.9.x) — installs the interpreter
  and the locked dependency graph.

## Recreate the environment (from the manifest alone)

```bash
uv sync --extra dev        # creates .venv/ with the full stack + pytest, exactly per uv.lock
```

That single command is the whole setup. `uv sync` reads `uv.lock` (131 pinned packages) and
builds an identical `.venv` every time; `--extra dev` adds `pytest`. To refresh the lock after
editing dependency ranges in `pyproject.toml`: `uv lock`.

The stack it installs: **chromadb, sentence-transformers, torch** (Mode B retrieval + the
cross-encoder reranker), **pymupdf / python-docx / python-pptx** (document extractors),
**duckdb** (Mode C structured query), **anthropic** (live LLM calls), and **pytest** (dev).

## Run it

Prefix with `uv run` (resolves the env) or call `.venv/bin/python` directly.

```bash
# Per-mode CLIs — deterministic Replay backends by default (no model, no network)
uv run python -m mode_a "What projects operate in Kenya?"                # enumeration
uv run python -m mode_c "Average total catch per trip in Kwale?"         # quantitative
uv run python -m mode_b --list-corpus                                    # indexable files

# The system entry point — the production router dispatches a question across all three
# modes and composes one §6 answer (calls the real Mode A/B/C; see wdb_router/README.md).
uv run python -m wdb_router "Which datasets feed Peskas, and what is the average catch in Kwale?"
uv run python -m wdb_router --classify-only "Average catch by county"    # just the routing decision

# LIVE — Mode A Opus 4.8 reasoner, real Chroma + cross-encoder reranker (Mode B), Opus 4.8
# resolver (Mode C). Mode B's off-topic refusal needs the reranker but NOT an API key (the
# gate refuses before synthesis); live *synthesis*, the Mode C resolver and the Mode A
# reasoner need ANTHROPIC_API_KEY.
uv run python -m mode_b --ingest                                         # build the passage index first
uv run python -m wdb_router --live "What is the impact of salmon cage farming on Norwegian fjords?"
#   → UNANSWERED: top passage rerank score < floor → "not available", not a synthesis
```

Console-script aliases are also declared (`mode-a`, `mode-b`, `mode-c`, `wdb-router`), e.g.
`uv run wdb-router --classify-only "…"`.

## Tests

```bash
uv run pytest          # all four suites in one run (uses testpaths + --import-mode=importlib)
```

Per-suite counts (the green baseline): **mode_c 41 (`tests/`), wdb_contract 13, mode_a 21,
mode_b 39, wdb_router 32, wdb_api 31, wdb_ingest 65, wdb_store 41, wdb_process 70, scorecard 10** — 364 passed, 69 skipped. The combined run uses
`--import-mode=importlib` because some suites share test-file basenames (`test_gate.py`,
`test_pipeline.py`). `@pytest.mark.live` tests self-skip when what they need is missing, so offline
CI still passes: the reranker-refusal test without the models, live synthesis without
`ANTHROPIC_API_KEY` (Mode B synthesis and the new core's describe step), and the wdb_ingest tests' Atlas run (34) without `WDB_MONGODB_URI`. To run
those against Atlas (they use throwaway `test_*` collections and drop them):
`uv run --env-file .env pytest wdb_ingest -m live -x` (`-x` stops at the first failure: a wrong host otherwise waits 30 s per test).
The new store's tests (`wdb_store`) also run against MongoDB Atlas Local in Docker, which has
transactions, Atlas Search and Vector Search; `@pytest.mark.integration` tests skip without it:

```bash
docker run -d --name wdb-atlas-local -p 27018:27017 mongodb/mongodb-atlas-local
WDB_ATLAS_LOCAL_URI="mongodb://localhost:27018/?directConnection=true" uv run pytest wdb_store
```

Passage search uses Voyage's embedding and reranking API (`VOYAGE_API_KEY` in `.env`), chosen by
a bake-off on the scorecard's B and L questions. The bake-off script ran the local knowledge base
through the new processing into Atlas Local; it is kept in commit `24cb472`
(`wdb_process/bakeoff.py`, with the Cohere candidates), not on `main`'s current tree.

Processing calls Claude three times per item (describe, extract, match) and Voyage for passage
and thing vectors. Each job's model id is in the store's `settings` under `models`
(`describe`, `extract`, `match`); all three default to `claude-opus-5-5`, and changing one
reprocesses only the steps that use it. The tests replay recorded answers and run offline.

Today's knowledge base is loaded into the new core once (T19): every original file and overview
note goes through processing and approval, ending as an organisation item owned by the owner, with
its curated companion note imported as its starting description. Claude's describe and extract
answers are saved under `knowledge_base/.load/`, so a rerun pays only for matching. It prints
aggregate counts and the connection checks:

```bash
uv run --env-file .env python -m wdb_process.load_kb --uri "<Atlas URI>/<database>" \
    --owner <owner's Clerk user id> [--bucket wdb-kb]   # without --bucket, files stay in memory
```

Reading an XLSX table (`wdb_process`) uses DuckDB's `excel` extension, which DuckDB downloads once
per machine on first use; after that the tests run offline.

## Scorecard

One command measures the whole system on the reference questions in
`knowledge_base/.scorecard/questions.toml` (private, with the knowledge base; only questions with
`reviewed = true` count):

```bash
uv run --env-file .env python -m scorecard                       # Claude replayed: no Anthropic cost
uv run --env-file .env python -m scorecard --live --budget 15    # Claude routes, answers, judges
uv run --env-file .env python -m scorecard --live --only A01,B02 # a few questions, for a cheap check
```

Both read the knowledge base on Atlas (`WDB_MONGODB_URI`) and its files in GCS, and search with
Voyage (`VOYAGE_API_KEY`), through the new answering (`wdb_answer`) as a reader of the
organisation's items. The questions' `sources` are folder paths of the old knowledge base; the
scorer maps each to the item it was loaded as. It prints one row per group (A graph, B passages,
C numbers, X blended, R must refuse, L non-English) and one per expected mode: routing, expected outcome, must_include and must_not as graded by the judge
(pinned in [`scorecard/judge.py`](scorecard/judge.py)), source recall, refusal precision and
recall, Mode A cite-check and Mode C exact numbers. Per-question results go to
`knowledge_base/.scorecard/results/<date>.json` (`<date>-replay.json` offline; a later run the
same day writes `<date>-2.json`, never over an earlier one). A live run prints what it spent, and
stops early if the API rejects the account (no credit, bad key) or, with `--budget`, once it has
spent that many dollars.

## The services (read + write)

**Secrets from `.env`** — add `ANTHROPIC_API_KEY=sk-ant-…` (and optionally `GEMINI_API_KEY` /
`OPENROUTER_API_KEY`) to `.env` at the repo root (already gitignored). Pass `--env-file .env`
to uvicorn so the running process sees the key automatically — no manual `export` required:

```bash
uv run uvicorn wdb_api.app:app --env-file .env              # read API → :8000 (answers need Atlas + both API keys)
uv run uvicorn wdb_ingest.app:app --port 8001 --env-file .env  # ingestion write-side → :8001
```

**Sign-in (Clerk)** — every page and every endpoint except `/health` needs a signed-in user
(invitation-only, email code; [roadmap D3](docs/platform-roadmap.md)). The read UI sends the user's
Clerk session token to both services, which check it in [`wdb_ingest/auth.py`](wdb_ingest/auth.py).
Keys come from the Clerk dashboard (**API keys** page); never commit them:

| File | Variable | What |
|---|---|---|
| `read-ui/.env.local` | `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | `pk_test_…` / `pk_live_…` |
| `read-ui/.env.local` | `CLERK_SECRET_KEY` | `sk_test_…` / `sk_live_…` (server-side only) |
| `.env` | `CLERK_JWKS_URL` | the Frontend API URL + `/.well-known/jwks.json` (the services fetch Clerk's public keys here) |
| `.env` | `CLERK_AUTHORIZED_PARTIES` | comma-separated origins the UI runs on; default `http://localhost:3000` |

Roles: a user's public metadata `{"role": "admin"}` makes them a curator; `member` or no role makes
them a contributor. Only the person who added a submission takes its contributor steps (check the note, send it on);
admins contribute too, and sign off as curator. The services read the role and the user's name from the session-token claims
(dashboard → **Sessions** → **Customize session token**):
`{"metadata": "{{user.public_metadata}}", "name": "{{user.full_name || user.primary_email_address}}"}`.
The name is what the UI shows and what a note records as its `contributor`; the Clerk user id stays
behind the scenes as the submission's `owner`.
Copy [`.env.example`](.env.example) and [`read-ui/.env.local.example`](read-ui/.env.local.example).

**Workflow state (Atlas)** — with `WDB_MONGODB_URI` in `.env`, the ingestion service keeps the
contribution workflow in MongoDB Atlas ([roadmap D4](docs/platform-roadmap.md)): collections
`submissions` (one document per contribution; its `history` is the audit log: every move and every note edit, with who and when) and `meta` (build
state), in the database the connection string names (`wdb` if none). Without it the workflow stays
in local SQLite (`wdb_ingest/_state/workflow.db`, or `WDB_INGEST_DB`). `GET :8001/health` names the
store in use (`MongoWorkflowStore` / `SqliteWorkflowStore`). The Atlas project is `WDB`, cluster on
Google Cloud `europe-west1`; the database user may read and write only the `wdb` database, and
Atlas accepts connections only from IP addresses on the project's access list.

*Sign-in keeps returning to the sign-in page?* Another app that once ran on `localhost:3000` may
have left a service worker there; it re-sends every page load, and Clerk then cannot finish
signing you in. In that browser open DevTools → **Application** → **Service workers** →
**Unregister** (or `chrome://serviceworker-internals`), then reload.

**Verify live mode** — hit `http://localhost:8000/health`; should return `"backend": "live"` and
`"cost_tracking": true`. Without `WDB_MONGODB_URI`, `ANTHROPIC_API_KEY` and `VOYAGE_API_KEY` it
returns `"backend": "off"` and `/answer` answers 503, saying what is missing.

**Cost tracking** — `GET http://localhost:8000/cost/report` shows per-question LLM costs as they
accumulate. It needs a session token: in the signed-in UI's browser console run
`await Clerk.session.getToken()`, then `curl -H "Authorization: Bearer <token>" …` (tokens last 60 s).

**Adding and reviewing (new core)** — `/add`, `/items/…` and `/review` in the UI call the read API
([`wdb_api/README.md`](wdb_api/README.md#adding-and-reviewing-itemspy-the-new-core)). The API then
needs `WDB_MONGODB_URI`, Google credentials for the `wdb-kb` bucket
(`gcloud auth application-default login`), and `ANTHROPIC_API_KEY` plus `VOYAGE_API_KEY` to process
for real: **every item added costs a describe, an extract and a match call, plus embeddings**.
Browsers upload files straight to GCS; the API opens each upload session with the page's origin,
and that is all CORS needs: no bucket CORS rule (checked 2026-12-16, preflight and upload). Run
`MongoStore(uri).ensure_indexes()` once after upgrading: it replaces the code index an earlier
version made.

**Read UI** — run `npm run dev` from `read-ui/` (separate terminal):

```bash
cd read-ui && npm run dev      # → http://localhost:3000
```

`wdb_ingest` is the contribution workflow: submit → enrich-draft → the two-stage gate → note-to-git on
sign-off → single-builder build handoff. See [`wdb_ingest/README.md`](wdb_ingest/README.md). Its local
state (`wdb_ingest/_state`, `_staging`) is gitignored.

## Models (embedder + reranker)

Mode B loads two models from the Hugging Face hub **at runtime**, cached under `~/.cache/huggingface`
(override with `HF_HOME`). Weights are **never committed**:

- embedder — `paraphrase-multilingual-MiniLM-L12-v2` ([mode_b/model.py](mode_b/model.py))
- cross-encoder reranker — `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (Mode B's honesty arm)

First live run downloads them (a few hundred MB); subsequent runs hit the cache.

**The passage index** lives at `$WDB_KB/.index` (default `knowledge_base/.index`), not inside the
`mode_b` package — it is derived from a specific knowledge base's corpus, so it follows the KB
that `WDB_KB` points at rather than staying with the application. Override with `WDB_INDEX`;
rebuild with `uv run python -m mode_b --ingest`. It is gitignored and regenerable.

## Containerizing later (deployment-aware — not built here)

This environment is shaped so a `Dockerfile` is a short hop; **no deployment infra is built in
this task.** When that step comes:

- **Host must be persistent / container-style — Cloud Run (per team infra), NOT serverless
  (Vercel).** Mode B loads the embedder + reranker on startup; a serverless cold-start per request
  would reload them. (Vercel is for the future UI frontend only.)
- **Build:** `uv sync --frozen` against `uv.lock` reproduces the exact env inside the image — one
  line. Pin the base to `python:3.14-slim`.
- **Models:** pre-fetch the two HF models in the build (a `SentenceTransformer(...)` /
  `CrossEncoder(...)` warm-up step) or mount a cache volume, and set `HF_HOME` to a known path —
  so the container doesn't download on first request. Do not bake weights into the repo.
- **Entry point:** today the system entry is `python -m router` (the harness). The production
  router will define the served entry point in a later phase.
- **Secrets:** `ANTHROPIC_API_KEY` for live synthesis / the Mode C resolver, injected at runtime
  (never committed).
