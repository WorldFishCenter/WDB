# WDB — architecture

**Date:** 2026-12-15 · **Status:** DRAFT for the owner's approval · **Replaced**, at the
switch-over (task T21, which deleted them; links are to the last commit that has them):
[three-mode-architecture.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/docs/three-mode-architecture.md),
[ingestion-pipeline-design.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/docs/ingestion-pipeline-design.md),
[production-stack-design.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/docs/production-stack-design.md),
[model-cost-strategy.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/docs/model-cost-strategy.md) and
[intelligence-review.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/docs/intelligence-review.md). The requirements, decisions and task list stay in
[platform-roadmap.md](platform-roadmap.md).

**What this is.** The system WDB is rebuilt into: one design, start to finish. It does not try to
keep today's graph, folder layout or build step working. Those were the prototype; the
**original files** are what we keep. Everything else is produced again from them by the new
system, measured with the scorecard, and then the old parts are deleted in one go.

---

## 1. What WDB is for

WorldFish's shared brain. People add what they know — reports, papers, datasets, notes, ideas —
without labelling anything ([R6](platform-roadmap.md#1-the-requirements-owner-2026-12-14)). WDB
reads each item, finds what it is about, and connects it to everything else it knows. Anyone can
then ask questions and get answers that cite their sources, or an honest "the knowledge base does
not cover this". Each person also has a private brain for their own material (R4, R5). Everything
is done in the web app (R1); a few admins decide what enters the organisation's brain (R2).

## 2. Principles

1. **The originals are the truth.** Summaries, passages, things and links are derived from them
   and can always be rebuilt. Nothing derived is edited by hand except through the app's review.
2. **One record per item.** An item's metadata, its review state and its history are one record.
3. **Honest answers.** Cite or refuse; a gap is stated, never filled by another mode; answers
   speak for the knowledge base, not the world.
4. **Visibility is enforced in one place.** Every read goes through one scope filter.
5. **No build step.** An item joins the brain when it is processed (private) or approved
   (organisation). A full reprocess exists only for when the rules change.
6. **Everything derived records how it was made:** model id and rule version.
7. **No models to host.** Claude, embeddings and reranking are API calls; the server stays small.

---

## 3. The picture

```
  Web app (Next.js, Vercel)  — Ask · Add · My items · Review (admin) · Item pages
        │  Clerk session token
        ▼
  API (FastAPI, Cloud Run)  — auth · scope filter · items · ask · review
        │                      │                          │
        ▼                      ▼                          ▼
  Google Cloud Storage    MongoDB Atlas               Anthropic API, embedding API
  originals (+ Parquet    items · passages · things   (describe, extract, match,
  copies of tables)       · links · settings          route, answer, embed, rerank)
        ▲
        │  processing queue (Cloud Tasks) → the API's processing endpoint
```

Three stores, each with one job: **GCS** holds files, **Atlas** holds everything known about them,
the **Anthropic API** does the reading and answering. DuckDB runs inside the API to compute numbers
from tables.

---

## 4. The data

### 4.1 Files (GCS, bucket `wdb-kb`)

- `items/<item_id>/<original file name>` — the original, as uploaded. Never changed.
- `items/<item_id>/table.parquet` — for a table: a typed copy DuckDB reads fast.
- `items/<item_id>/text.json` — for a document, note or idea: its text as blocks with their
  locations (page, section), read once (§5 step 2) and used by the later steps.
- `legacy/` — the backup made in T01. Untouched.

The browser uploads straight to the object through a resumable upload URL the API opens for that
one path. The path says nothing about visibility or topic: who may read a file is decided in Atlas,
and the API streams it or signs a short-lived URL after checking.

### 4.2 Atlas collections

**`items`** — one per thing someone added.

| Field | Meaning |
|---|---|
| `kind` | `document`, `dataset`, `note` or `idea`. Set by the system, changeable by the owner. |
| `title`, `summary`, `authors`, `date`, `language` | Drafted by the system (§5), editable at review. |
| `owner`, `state`, `visibility` | Who added it; where it is in its life (§6); `private`, `org`, or `hidden` while processing, failed or retired (set from the state by `gate.apply()`). |
| `file` / `text` / `url` | The GCS path of the original, the text of a note or idea, or the source link. |
| `content_hash` | Catches duplicates at upload; keys the processing cache. |
| `table` | Datasets only: each column's type, meaning and value domain (what `_dict.md` holds today). |
| `supersedes` | The item this one replaces, if any. Answers prefer the newer one. |
| `history` | Every state change: time, who, note. This is the audit log. |
| `steps` | How each processing step last ran: content hash, rule version, model. A step whose record matches the current ones does not run again. |

**`passages`** — the searchable pieces of an item's text: item id, text, location (page,
section), embedding, and a copy of the item's `owner` and `visibility` so search can filter in the
same query.

**`things`** — what items are about: one record per real-world entity.

| Field | Meaning |
|---|---|
| `category` | One of eight: `person`, `organisation`, `place`, `project`, `publication`, `dataset`, `species`, `topic` (everything else). Initiatives are `project`s. |
| `name`, `aliases` | Canonical name, and other names in any language (tilapia, tilápia, *Oreochromis niloticus*). |
| `codes` | Standard codes where they exist: ISO 3166 / FAO GAUL, FAO ASFIS / FishBase, DOI, ROR, ORCID. |
| `description`, `embedding` | Used to match new mentions to this thing. |
| `visibility`, `owners` | `private` while only private items mention it, readable only by its one owner (another user's item gets its own copy, §5 step 6); `org` once an organisation item does. |

**`links`** — every connection, with its evidence.

| Field | Meaning |
|---|---|
| `item` | The item that states it. Removing the item removes its links. |
| `subject`, `relation`, `object` | `item —about→ thing`, or `thing —relation→ thing` (e.g. Peskas —operates in→ Mozambique). |
| `quote`, `passage` | The words in the item that support it. |
| `basis` | `extracted` (stated) or `inferred` (concluded). |
| `model`, `rule_version`, `visibility` | How it was made; who may see it (copied from its item). |

**`settings`** — the current rule version, model ids per job, and the reprocess history.

Passages, things and links all carry `rule_version`; every query reads the current one. That one
field is what makes a full reprocess safe to preview and roll back (§8).

### 4.3 How items connect

Two layers, as decided in [D10](platform-roadmap.md#d10-wdbs-own-extraction-and-matching-on-atlas-graphify-retired--decided-2026-12-15):

- **Shared things** — explainable: two items are connected because both are about Nile tilapia in
  Kenya. Stored as links, with quotes.
- **Similarity** — "related items", from the closeness of their summaries' embeddings. Computed
  when shown, never stored as a fact. It covers notes and ideas that name nothing specific.

Both follow the **format-blind rule**: connect on content, never on file shape or format.

---

## 5. Adding an item

Each step runs once per item and rule version, is cached by content hash, and can be retried
safely.

1. **Receive.** A file (uploaded to GCS), a link (fetched), or text written in the app (a note or
   an idea). Same content hash as an existing item → the user is shown that item instead.
2. **Read.** Documents: text with page and section locations (a light parser: PyMuPDF, python-docx;
   describe reads this text, and extraction may give Claude the original PDF). Tables: checked to
   be one tidy table (else the item fails with what to fix), loaded with DuckDB, profiled (types,
   value domains — today's enricher code), saved as Parquet.
3. **Describe.** One Claude call returns kind, title, summary, authors, date, language and, for a
   table, what each column means. This replaces the companion notes and the curator agent.
4. **Passages.** The text is cut into passages, each prefixed with the item's title and summary so
   it makes sense alone, then embedded.
5. **Extract.** One Claude call returns the things the item is about (category, name, codes, a
   short description, the supporting quote) and the relations it states between them. Only things
   another item could also mention; a document's own outline stays in passage search. The
   format-blind rule is in the instructions and checked automatically afterwards.
6. **Match.** Each thing found is matched against the things the item's owner may read: same
   standard code → same thing; otherwise a few close candidates by meaning (Atlas Vector Search),
   and Claude decides "same" or "new". Every merge is logged and can be undone. A private item's
   other names for an organisation thing wait in the log until the item is approved; at approval
   a private thing whose code an organisation thing already holds is folded into it, without its
   private names. This replaces graphify's spelling-based dedup and the manual id remap in
   CLAUDE.md.
7. **Ready.** The item, its passages and its links become visible to the owner (§6).

Processing is triggered through a queue (Cloud Tasks) that calls the API's processing endpoint,
so a failure is retried and the upload request returns at once. In tests and on a laptop the steps
run inline with Replay backends.

---

## 6. Review, visibility and roles

An item's `state`, moved only by `gate.apply()`:

| State | Who sees it | Next |
|---|---|---|
| `processing` | owner (progress) | `private`, or `failed` |
| `private` | owner + admins (labelled) | owner shares → `pending` |
| `pending` | owner + admins; in the admin queue | admin approves → `org`; returns → `returned` |
| `returned` | owner + admins, with the admin's reason | owner edits and shares again → `pending` |
| `org` | everyone; feeds organisation answers | admin retires → `retired` |
| `failed` | owner, with the reason | retry → `processing` |
| `retired` | admins; kept for history, out of every answer | — |

- Uploading is private by default; "share with the organisation" at upload goes straight on to
  `pending` once processed.
- At approval the admin sees the summary and the links the system found, and can remove wrong
  ones (owner decision §9.6).
- `gate.apply()` sets the item's visibility from its state (`hidden` for processing, failed and
  retired; `private` for private, pending and returned; `org` for org), copies it onto its
  passages and links in the same transaction, and makes a thing `org` once an organisation item
  mentions it. A private item's links point at the organisation's things,
  so "my brain" is one query: organisation material plus mine.
- **Scope filter:** every search, graph read and table lookup takes the user and a scope
  (*organisation*, *mine*, *both*) and goes through one function. Leak tests check every answer
  mode: user A's private material never reaches user B.
- Roles: `member` and `admin` in Clerk; ownership and visibility in Atlas
  ([roadmap §4](platform-roadmap.md#4-roles-and-permissions)).

---

## 7. Answering

```
question → router → connections · passages · numbers → answer contract → UI
```

- **Router.** Claude reads the question and returns which modes to ask, and the things it names,
  matched against `things` by name, alias and code — so a question in Portuguese or Swahili finds
  the same things. No initiative lists anywhere.
- **Connections (Mode A).** Reads the links in scope into a small in-memory graph (a few thousand
  links need no graph database) and reasons over it. Its cite-check verifies every cited link
  exists, and now each link carries a quote.
- **Passages (Mode B).** Keyword and meaning search in Atlas, filtered by scope, then reranked.
  Claude answers with the Citations API, and a mechanical check confirms every quoted span is in
  its passage. Refuses when the best passages fall below a floor calibrated on the scorecard, or
  when no passage is about the things the question names.
- **Numbers (Mode C).** Picks the table and columns from the items' column meanings and value
  domains, runs SQL with DuckDB over the Parquet copy, and cites the query and its result rows.
  An empty or unresolvable query is a refusal, never a guessed number.
- **Answer contract** (`wdb_contract`). Unchanged rules: every claim cites; a gap is stated, typed
  and never back-filled. One change: a citation points to an **item** (id, title, location) instead
  of a path in the knowledge-base folder.
- **Speaking for the knowledge base.** Lists, counts and "which/all/only" answers say they are what
  the knowledge base records, and the UI says it under every answer.
- **Notes and ideas** are cited with kind, author and date. An idea is never evidence for a factual
  claim.
- **Checking an idea** (T27, `wdb_answer/idea.py`). From an idea's page: the things it is about
  (its own links) anchor four sections, each a `RouterAnswer`. Work done before is Mode B asked
  about the idea; datasets about its places and species, and people and organisations linked to
  what it names, are read from the links without a model; what the knowledge base lacks is the
  things no other item mentions. Every idea is left out of the evidence; nothing is stored.

---

## 8. When the rules change: full reprocess

Only for a new category, a new model, or a changed extraction rule. A Cloud Run Job reprocesses
every item under a new `rule_version` (Batch API, half price), writing next to the current data.
Automatic checks block it if any fails: no reader sees two things with one standard code, no shape-based links,
counts within a threshold, scorecard not worse. An admin reads the report (added, removed, merged)
and publishes, which switches `settings` to the new version; rollback switches it back. Items
added meanwhile are processed under both versions. Old versions are deleted after a month.

---

## 9. Choices and what they replace

| Part | Choice | Replaces | Why |
|---|---|---|---|
| Files | GCS, one object per item | `knowledge_base/` folders on a laptop | Backed up, versioned; no folder carries meaning. |
| Everything known about files | MongoDB Atlas | SQLite workflow, `graph.json`, Chroma `.index/`, `_dict`/`_context`/`_about` notes | One store, one scope filter, one backup. The team runs Atlas for Peskas. |
| Reading and connecting | WDB's own steps (§5) | graphify + the `/curate` and `/enrich` agents | Typed things, standard codes, matching on arrival, no terminal. |
| Search | Atlas Vector Search + keyword search | Chroma + a MiniLM model that cuts 42% of chunks | No index file, filters by visibility in the same query. |
| Embeddings, reranking | Voyage `voyage-4-large` (1024 dimensions) and `rerank-2.5`, picked by a bake-off on the scorecard's passage questions ([results](platform-roadmap.md#passage-search-bake-off--2026-12-16-t17)) | Local sentence-transformers + torch | No models to load; small server image; 32k-token input. |
| Graph reasoning | In memory per query (NetworkX) | `graph.json` loaded at start | A few thousand links; no graph database to run. |
| Numbers | DuckDB over Parquet | DuckDB over CSV in folders | Same engine; typed columns. |
| Processing | Cloud Tasks → API endpoint | A maintainer's `/graphify` session | Retries built in; one service to deploy. |
| Login | Clerk (done, T05) | — | — |
| Models | Exact ids in `settings`, one per job | Pins in three files | Starts on `claude-opus-5-5`; a cheaper model only where the scorecard shows no loss. |

---

## 10. Kept and removed

**Kept** — the parts that are product, not plumbing:

- `wdb_contract` and its rules; Mode A's reasoner and cite-check; Mode B's refusal gate; Mode C's
  grain and derived-metric guards (T20: Claude writes the DuckDB query); the router's no-back-fill
  rule.
- `gate.apply()` as the only thing that moves an item (with the states of §6).
- Clerk login, the Next.js app, the Atlas connection and audit history from T10, the `wdb-kb`
  bucket from T01, the cost tracker.
- The scorecard and its reviewed questions; offline, deterministic tests with Replay backends.

**Removed at the switch-over (T21, done)**, in one pull request:

- graphify: `graphify-out/`, `graph.json`, `BUILD_INFO.md`, `.graphifyignore`, and CLAUDE.md's
  build rules (the two guards live on as code: the format-blind check and matching on arrival).
- Chroma, `.index/`, sentence-transformers, torch.
- The companion-note format (`_dict.md`, `_context.md`, `_about.md`) and PROTOCOL.md's conventions
  for it; their content is imported once into the items (T19).
- The curator and enricher agents, `/curate` and `/enrich`, `dict_enricher.py` (its profiling code
  moves into §5 step 2).
- `wdb_paths`' folder model (`KB_ROOT`, `KNOWN_INITIATIVES`, "the first path segment is an
  initiative"), the build states `QUEUED`/`BUILT`, the build hand-off, the SQLite store.
- The five design documents this one replaces.

---

## 11. Quality and tests

- **The scorecard is the gate.** The new answering merges only when it is not worse than the
  [2026-12-15 baseline](platform-roadmap.md#scorecard-baseline--2026-12-15-t03): at least 34/70
  correct, refusal recall at least 6/15, no errors. Scorecard sources become original file names.
- **Connection checks** (from D10): no reader sees two things with one standard code (two users'
  private brains may each hold one); more things connect two or more items than today's 33; no
  shape-based links.
- **Tests stay offline by default.** Storage sits behind one interface with an in-memory version for
  unit tests; an integration suite runs against MongoDB Atlas Local in Docker, which supports
  vector search. Model calls go through Replay backends.

---

## 12. Getting there

Built next to today's code, then switched in one step — no adapters between old and new:

1. **Store** — items, passages, things, links; states; scope filter; files in GCS (T15).
2. **Processing** — read and describe (T16), passages and search (T17), things and links (T18).
3. **Load** today's originals through it, importing the curated notes once (T19).
4. **Answering** on the new store, merged only when the scorecard passes (T20).
5. **Remove** the old system (T21).
6. **Add and review in the web app** (T22), then **deploy** (T23).

Tasks, order and status: [platform-roadmap.md § Status](platform-roadmap.md#status).

## Open choices (settled inside their tasks, by measurement)

- ~~Embedding model and reranker (T17)~~ — settled: Voyage `voyage-4-large` + `rerank-2.5`
  ([bake-off](platform-roadmap.md#passage-search-bake-off--2026-12-16-t17)).
- Document parser (T16): a light text parser (PyMuPDF, python-docx) is in; a layout parser
  (Docling) only if table-heavy PDFs score badly.
- Answering models (T20): `claude-opus-5-5` by default; `claude-sonnet-5-5` for passages if the
  scorecard shows no loss.
