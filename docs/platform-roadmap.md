# WDB — platform roadmap: from a maintainer's terminal to a web platform

**Date:** 2026-12-14, revised 2026-12-15 (items without initiatives, WDB's own extraction —
[§9](#9-owner-decisions)) · **Status:** PLAN — signed off by the owner; work is tracked in
the [Status](#status) table below · **Replaces the open forks in:**
[production-stack-design.md](production-stack-design.md) and
[ingestion-pipeline-design.md](ingestion-pipeline-design.md) (both stay valid as background; where
this plan differs, this plan wins and says why).

**What this is.** The owner's new requirements (below), turned into decisions and an ordered set
of phases, each with a check that says when it is done. It keeps everything that makes WDB worth
having (honest answers, the two extraction guards, the approval gate, the three answer modes) and
changes how people reach it.

---

## Status

One row per pull-request-sized task. **Each task runs in its own session:** read this file,
[intelligence-review.md](intelligence-review.md) and [CLAUDE.md](../CLAUDE.md); branch
`lore/<topic>` off `main`; open a pull request into `main`; set the row to *in review* with the PR
link, then *done* once merged. Within a lane, run one task at a time — the lanes touch different
files, so lanes A, B and C can run side by side. Later phases are broken into tasks when Phase 1
nears completion.

| ID | Task | Where in this plan | Lane | Needs first | Status | PR |
|---|---|---|---|---|---|---|
| T01 | Back up `knowledge_base/` to GCS (`wdb-kb`, versioning + soft delete). Done 2026-12-14: private bucket in `europe-west1` (uniform access, public access prevented, versioning, 30-day soft delete, noncurrent versions deleted after 365 days); the KB copied as it is under `legacy/`, without `.DS_Store` and `.index/`; restore from soft delete tested | Phase 0, D1 | — | GCP project id | done | [#25](https://github.com/WorldFishCenter/WDB/pull/25) |
| T02 | Track the plan docs; this status table; notices on docs that still describe the git flow | Phase 0 | — | — | done | [#24](https://github.com/WorldFishCenter/WDB/pull/24) |
| T03 | Scorecard runner + baseline | §5b Q1 | B | owner review of the questions | in review | [#30](https://github.com/WorldFishCenter/WDB/pull/30) |
| T04 | UI upgrade, Next.js 14 → 16 | Phase 1, D8 | A | T02 | done | [#26](https://github.com/WorldFishCenter/WDB/pull/26) |
| T05 | Clerk login (invitation-only, email code); roles checked server-side | Phase 1, D3 | A | T04, Clerk account | done | [#27](https://github.com/WorldFishCenter/WDB/pull/27) |
| T06 | Items, not initiatives: flat storage; every item has a kind, owner and visibility and **no required initiative** (upload form and contribution record included); registry of initiatives from overview notes; retire the hard-coded lists; one last graph rebuild with graphify | Phase 1, D2 | B | T03 | todo | |
| T07 | Passage search fixes (embedder, hybrid, note-summary prefix, calibrated floor) | §5b Q2 | B | T06 | todo | |
| T08 | Checkable passage citations | §5b Q3 | B | T07 | todo | |
| T09 | LLM router + multilingual entity matching | §5b Q4 | B | T08 | todo | |
| T10 | Contribution workflow on Atlas (`MongoWorkflowStore`), audit log, items with owner/visibility. The workflow uses Atlas when `WDB_MONGODB_URI` is set (SQLite otherwise); each submission's history (state, time, actor, note) is the audit log. The items collection (owner, visibility, content hash) moves to Phase 2 | Phase 1, D4 | A | T05, Atlas project | done | [#28](https://github.com/WorldFishCenter/WDB/pull/28) |
| T11 | Deploy: API to Cloud Run reading the published build from GCS, UI to Vercel. Left by T10: uploads are staged on local disk (`wdb_ingest/_staging`), the one-build-at-a-time lock holds only within one process, and Atlas accepts only listed IP addresses while Cloud Run has no fixed one (Cloud NAT, or open the list) | Phase 1, D8 | A | T01, T06, T10 | todo | |
| T12 | WDB's own extraction and matching on Atlas, replacing graphify: the eight categories, standard codes, matching on arrival, links that record their source and visibility; writes `graph.json` in today's format so the answer modes keep working; passes the D10 switch-over check; updates CLAUDE.md, PROTOCOL and the curator agent. May split into several PRs | Phase 2, D10 (was §5b Q5) | C | T03, T06 | todo | |
| T13 | Answers speak for the knowledge base: lists, counts and which/all/most answers say what the knowledge base records (Modes A, B, C); Mode B's prompt drops 'complete'; a UI line under every answer: from the knowledge base, may not include everything | §5b | B | T03 | todo | |

---

## 1. The requirements (owner, 2026-12-14)

| # | Requirement | Short name |
|---|---|---|
| R1 | Everything is done from the web app: upload, curate/enrich, store, build, admin. No terminal. | Frontend-only |
| R2 | A few **admins** (owner + few others) are the only ones who approve content and run builds. | Admin role |
| R3 | Login and permissions: external service (e.g. Clerk) or built-in — choose the best. Staff have CGIAR (Microsoft) accounts; **no dependency on the organisation's IT**. | Login |
| R4 | A user can upload material that does **not** go into the organisation's knowledge base (an idea, a grant proposal) and explore or write it with the knowledge base as context. | Private work |
| R5 | Each user has **their own brain** (what they added); the **organisation brain** is everyone's approved material. | Two brains |
| R6 | Anything can be added — initiative material, a paper someone simply wants in the knowledge base, a note, an idea — **without declaring an initiative or labelling it**. The system connects items by itself, from what they are about. (Added 2026-12-15.) | Self-connecting |

Answers given while planning: private material is visible to **its owner and the admins**;
sending documents to the **Anthropic API is fine**; **under 30 users** in the first year.

From the previous discussion (same day): drop the initiative folders; store files in Google Cloud
Storage (GCS). R6 (2026-12-15) goes further: initiatives stop being a property of an item at all
(D2, D10).

---

## 2. Where WDB is today (verified 2026-12-14)

**Works:** the three answer modes (graph links, document passages, computed figures) behind one
router; the answer contract with citations and honest refusals (`wdb_contract`); the contribution
state machine with a server-side gate (`wdb_ingest/gate.py`); a Next.js read UI with Ask,
Contribute and Curate pages; ~50 files in 5 initiatives; a graph of 172 nodes / 324 edges.

**Gaps that block the requirements:**

| Gap | Where | Blocks |
|---|---|---|
| The knowledge base is gitignored since PR #23 and is **not backed up anywhere** — it exists only on one laptop. Docs that say approved notes are "written to git" are stale. | [.gitignore:35](../.gitignore#L35), [wdb_ingest/service.py:232](../wdb_ingest/service.py#L232) | Everything |
| No login: the role comes from a header anyone can set (`X-WDB-Role`). | [wdb_ingest/app.py:24](../wdb_ingest/app.py#L24) | R2, R3 |
| The build only runs by hand in a Claude Code session, because the two guards are injected by that session, not by code. | [wdb_ingest/README.md](../wdb_ingest/README.md) "The build" | R1, R2 |
| The web drafter writes a scaffold only (no LLM); the real curator runs only via `/curate`. | [wdb_ingest/drafting.py](../wdb_ingest/drafting.py) | R1 |
| One initiative per file, encoded in the folder and **required at upload**; initiative lists hard-coded in two places that disagree. | [wdb_paths.py:31](../wdb_paths.py#L31), [mode_a/extract.py:36](../mode_a/extract.py#L36), [wdb_ingest/models.py:74](../wdb_ingest/models.py#L74), [AddFile.tsx](../read-ui/components/ingestion/AddFile.tsx) | R4, R5, R6 |
| graphify was built for code: its node type says which kind of file a node came from, not what the thing is, so 135 of 172 nodes are an untyped "concept". Only 33 of those connect two or more documents (Kenya, WorldFish, Nile tilapia, FAO species codes…); the rest copy one document's outline. New names are matched to existing nodes by spelling only, so the same thing under two names becomes two nodes. | `knowledge_base/graphify-out/graph.json`, [CLAUDE.md](../CLAUDE.md) "Canonical-entity guard" | R6 |
| No notion of ownership or visibility anywhere; the passage index is a file rebuilt per publish. | `mode_b/index.py` | R4, R5 |
| Runs on a laptop only; workflow state in local SQLite. | `wdb_ingest/_state/`, `read-ui/package.json` | Opening to others |

---

## 3. Decisions

Each decision names what it replaces and the alternative it beat. "Decided" = settled in
conversation; "Recommended" = needs the owner's yes.

### D1. Storage: Google Cloud Storage, two private buckets — *Decided*

- `wdb-staging` — uploads waiting for review. Writable only by the API. Lifecycle: delete after
  30 days. Separate bucket so an upload credential can never touch approved content.
- `wdb-kb` — everything approved or private, **flat** (no initiative folders):
  - `org/` — the organisation's files and their notes (`<name>.pdf` + `<name>_context.md`).
  - `users/<user_id>/` — each user's private files, notes and workspace drafts (R4, R5).
  - `builds/<version>/` — the outputs of each full reprocess (D5): the `graph.json` export, the
    report, the provenance record; `builds/CURRENT` names the live version. The graph itself
    lives in Atlas (D10).
- Object versioning + soft delete on `wdb-kb` (soft delete is Google's recommended protection;
  3–90 days), lifecycle rule pruning old versions. Uniform bucket-level access, public access
  prevention.
- Files reach GCS **directly from the browser** through a resumable upload session the API opens
  (Google's recommended pattern; keeps large files off the API, which Cloud Run caps at 32 MB per
  request).
- The app never exposes bucket paths; it streams or signs short-lived URLs after checking access.

### D2. Items, not initiatives — *Decided (revised 2026-12-15)*

The first version of this decision made initiatives tags on each note. R6 replaces that: an item
does not carry an initiative at all.

- **The unit is the item**: a file, a link, or text written in the app. Each item has a **kind**,
  an **owner**, a **visibility** (D6), a content hash, and a note (title, summary, author, date)
  drafted by the system (D7).
- **Kinds:** `document` (paper, report, brief, slides), `dataset` (table), `note` (an observation
  written in the app), `idea` (a hypothesis or proposal written in the app). The system sets the
  kind — by format for files, by reading the text for notes and ideas — and the author can change it.
- **The user chooses one thing:** private, or share with the organisation. Nothing else is
  labelled by hand.
- **Initiatives are things in the graph, not fields on items.** An item is linked to an initiative
  when it is about it, by the extraction (D10); the admin sees that link at approval (§9.6).
- The list of initiatives stays the set of initiative overview notes (`<initiative>_about.md`,
  title = canonical name, optional `aliases:`). New initiative = new overview note, no code change.
  It replaces `KNOWN_INITIATIVES`, Mode A's `INITIATIVES`/`_ALIASES`, the folder-name match in
  Mode B's refusal check, and folder tokens in Mode C's catalog.
- Storage is flat. Notes link to files **by name**, not `../folder/` path; file names are unique
  (checked at upload).
- **Notes and ideas in answers:** cited with their kind, author and date ("note by A. Author, 15 Dec
  2026"), never presented as published findings. An idea is never evidence for a factual claim;
  it is shown as related material or explored ("what in the knowledge base supports or contradicts
  this?"). Notes and ideas can enter the organisation brain after admin approval (§9.7).

### D3. Login: Clerk, invitation-only, email code — *Recommended*

- **Why Clerk:** hosted sign-in screens, sessions, invitations and a user list — nothing to build or
  secure ourselves; it sends the sign-in emails itself; the free tier is 50,000 monthly users, far
  above 30. FastAPI checks Clerk's signed session token against Clerk's public keys.
- **No IT needed:** sign-up is **invitation-only** (an admin invites `name@cgiar.org`), and people
  sign in with a **one-time code sent to their CGIAR mailbox**. "Sign in with Microsoft" would need
  an app registered in the CGIAR Microsoft tenant, which usually means IT — so it stays optional for
  later.
- **Roles live in two places, each doing one job:** Clerk holds *who you are* and your role
  (`admin` or `member`, in the user's metadata, set from WDB's admin page). WDB's database holds
  *what you own* and *who may see it* (D6).
- **Rejected:** Better Auth (free and self-hosted, but we would host sessions, build invitations and
  run an email sender ourselves — more code to secure for no gain at 30 users); Google IAP (needs
  Google identities, or Microsoft federation set up by IT); Microsoft Entra SSO (needs IT).
- Keep the auth check in **one** FastAPI dependency so the provider can be swapped later.

### D4. Database: MongoDB Atlas — *Recommended*

- Holds: users' ownership records, items and their metadata, the workflow (replaces local SQLite via
  the existing `WorkflowStore` seam), the audit log, builds, workspaces, the graph's things and links
  (D10), and from Phase 3 the passage vectors (Atlas Vector Search, filtered by owner/visibility in
  the same query).
- **Why Atlas:** the team already runs it for Peskas, the earlier design docs already chose it for
  workflow and vectors, and it removes the Chroma index file. **Alternative:** Postgres + pgvector
  on Cloud SQL, whose row-level security enforces visibility inside the database — worth it if WDB
  ever holds material that needs database-enforced isolation; at 30 users, one enforced filter in
  code plus leak tests (D6) is enough.

### D5. Items join the graph on approval; full reprocess in the cloud — *Decided (revised 2026-12-15)*

The key change for R1/R2. Today graphify's extraction is driven by a Claude Code session that pastes
the guards into its subagents. D10 replaces that extraction with WDB's own code, which works one
item at a time, so there is no batch build for everyday contributions:

1. **When an item is drafted** (D7), the extraction (D10) runs on it and proposes its things and
   links. The contributor and the admin see them with the draft.
2. **When an admin approves the item**, it and its links go live. No separate build or publish
   step. Removing an item removes its links and any thing only it mentioned.
3. **Private items** are extracted on upload and go live for their owner at once (no approval, D6).
4. **Full reprocess** — only when the rules change (a new category, a new model, a changed guard):
   a Cloud Run Job reprocesses every item (Batch API, half price; cached by content hash and rule
   version) into a **candidate** version. **Automatic checks** block it if any fails: no
   shape-based links; no two things with the same standard code or name; change in thing/link
   counts within a threshold; the scorecard not worse. An admin reads the report (added, removed,
   merged; check results) and clicks **Publish**, which moves `CURRENT`. **Rollback** = move
   `CURRENT` back. One reprocess at a time (a lock).
5. **Provenance** replaces `BUILD_INFO.md`: every link records the model id and rule version that
   made it; every full reprocess records date, model id, rule version and counts.

Before switching over, the new extraction must pass the D10 switch-over check.

### D6. Visibility: private and organisation — *Decided (owner + admins)*

- Every item has an **owner** and a **visibility**: `private` (owner + admins) or `org`
  (everyone, only after admin approval).
- **Private items never feed organisation answers.** They appear only in the owner's brain, and in
  admin views labelled as someone's private item.
- The UI says it plainly on every private item: *"Private — visible to you and WDB admins."*
- **My brain** = my private items + my approved contributions. **Organisation brain** = all
  approved items. In Ask and in workspaces the user picks: Organisation, Mine, or Both.
- **Promote** a private item = submit it to the normal approval flow; it becomes `org` only when an
  admin approves it (D5). Its links follow it (D10).
- Enforced in **one place** in the API (every retrieval goes through one scope filter), and tested:
  a "user A never sees user B's material" test runs against all three answer modes.

### D7. Curate/enrich run in the cloud — *Recommended*

- **Enrich** (tables): the existing deterministic script, unchanged.
- **Curate** (notes): one Claude call per file — the curator agent's instructions as the system
  prompt, the file itself as input (Claude reads PDFs natively), the note fields as structured
  output, rendered by the existing `wdb_ingest/notes.py`. The contributor reviews and edits the draft
  as today. A single call, not an agent: the task is "read this file, fill these fields".

### D8. Hosting — *Recommended*

- API (FastAPI) and the build job on **Cloud Run** in the Peskas GCP project; secrets in Secret
  Manager; `min-instances=1` so the search models stay loaded.
- UI (Next.js, upgraded 14 → 16) on **Vercel**, like the Peskas portals.
- Claude through the **Anthropic API** (owner's answer).

### D9. Models — *Recommended*

Current pins are still served and not deprecated: `claude-opus-4-8` (extraction, curate, Mode C) and
`claude-sonnet-4-6` (Mode B). Keep them until WDB's own extraction exists (D10), then bump
deliberately to `claude-opus-5-5` (cheaper: $4/$20 vs $5/$25 per million tokens) with one full
reprocess (D5), compared through its report. The pin then lives in **one** config value instead of three files.

### D10. WDB's own extraction and matching on Atlas; graphify retired — *Decided 2026-12-15*

**Why.** R6 needs items to connect through what they are about, not through an initiative. The
graph today does that poorly (§2): graphify types nodes by source file, copies document outlines,
and matches new names by spelling. It also runs only inside a Claude Code session (R1).

**Considered and rejected:**

| Option | Why not |
|---|---|
| Graphiti (Zep) | The best at matching duplicates on arrival, with custom types. But it needs a second database (Neo4j or similar) beside Atlas, so visibility would be enforced in two places; it keeps groups in separate graphs, so a private note could not link to the organisation's things without copying them; it is built for chat memory, not long reports. |
| Microsoft GraphRAG, LightRAG, Neo4j's builder | They merge duplicates by matching names — today's problem. |
| MongoDB's GraphRAG integration (LangChain) | The right database, but it extracts without matching duplicates. |

None of them ships what makes WDB good — our categories, standard codes, names in several
languages, private vs organisation, honest answers — so those are ours in any tool. The ideas are
borrowed (typed extraction from GraphRAG, matching on arrival from Graphiti, candidate-then-decide
matching from current entity-linking research); the code is small and WDB's own.

**What it does:**

1. **Categories.** Each thing the extraction finds gets one: `person`, `organisation` (funders,
   partners, ministries), `place`, `project` (initiatives included), `publication`, `dataset`,
   `species`, and `topic` — the catch-all for everything else (gear, nutrients, methods,
   policies…). General on purpose (§9.5). Extract only things another item could also mention; a
   document's own outline stays in passage search. Adding a category later = a full reprocess, no
   restructuring.
2. **Standard codes** where they exist: ISO 3166 / FAO GAUL for places, FAO ASFIS and FishBase for
   species, DOI for publications, ROR for organisations, ORCID for people. Names in any language
   meet on one thing (tilapia = tilápia = *Oreochromis niloticus*).
3. **Matching on arrival.** Each thing found is matched against the graph: same standard code →
   same thing; otherwise a few close candidates by meaning (Atlas Vector Search over names and
   descriptions), and Claude decides same or new. This is the canonical-entity guard as code; the
   manual id remap in CLAUDE.md goes away. Merges are logged and can be undone.
4. **Two layers of connection.** *Shared things* — explainable links in the graph ("both are about
   Nile tilapia in Kenya"). *Similarity* — "related items" by meaning (vector search over item
   summaries), shown in a Related panel, computed and never stored as a fact; it covers notes and
   ideas that name nothing specific. The format-blind guard applies to both: similarity on content,
   never on file shape or format.
5. **Every link records** its source item, that item's kind, extracted or inferred, the model id and
   rule version, and its visibility. A link from a private item is private; a thing first found in a
   private item is private until the item is promoted.

**Storage.** Things and links are Atlas collections next to items. A few hundred items and a few
thousand things need no graph database: traversal runs in memory (NetworkX, as Mode A does today)
or with `$graphLookup`. The graph view moves to the read UI's explorer.

**Switch-over check.** Process the whole current knowledge base and compare with the last graphify
graph: no two things with the same standard code; more things connecting two or more items than
today's 33; no shape-based links; the scorecard (T03) not worse, Mode A questions better. During
the switch the new store writes `graph.json` in today's format, so the answer modes keep working
unchanged. If the owner wants proof before building, a 2–3 day trial of this against Graphiti on
the current files, scored the same way, settles it.

Folds in [intelligence-review.md](intelligence-review.md) Q5. Until T12 lands, CLAUDE.md's
graphify build rules stay in force.

---

## 4. Roles and permissions

| Action | Member | Admin |
|---|---|---|
| Ask the organisation brain | ✅ | ✅ |
| Upload private material, use own brain and workspaces | ✅ | ✅ |
| Submit an item to the organisation (draft note, approve own draft) | ✅ | ✅ |
| Approve a submission into the organisation, with the links the system found (removing wrong ones) | — | ✅ (own included during testing — §9) |
| Run a full reprocess, publish, roll back | — | ✅ |
| Edit, supersede or retire organisation items | Propose | ✅ |
| Manage initiatives (create overview notes) | Propose | ✅ |
| Invite users, change roles | — | ✅ |
| See others' private items | — | ✅ (labelled) |

The existing state machine stays: `SUBMITTED → DRAFTED → UNDER_REVIEW → PENDING → QUEUED → BUILT →
LIVE`; "curator" and "maintainer" merge into **admin**; `gate.apply()` stays the only thing that
moves a submission. Once items join the graph on approval (D5), `QUEUED` and `BUILT` collapse into
one processing step — still a declared transition in `gate.py`.

---

## 5. Phases

Each phase ships something usable and ends with a check. Phases 0–2 serve the current group;
3–4 add the personal features; 5 prepares opening to more people.

### Phase 0 — Protect and tidy (days)

- Create `wdb-kb` (versioning + soft delete) and copy `knowledge_base/` into it as it is.
- Fix the stale docs: README/PROTOCOL contributor steps (no pull requests into an ignored folder),
  "promoted to git" wording, the memory/notes that assume git.
- **Check:** object count in the bucket = file count locally; deleting a test object and restoring
  it works.

### Phase 1 — Foundation: login, database, cloud, flat storage

- Clerk: invitation-only, email code; Next.js middleware; FastAPI verifies the token; roles from
  Clerk. Remove the `X-WDB-Role` header trust.
- Atlas: `MongoWorkflowStore` behind the existing `WorkflowStore` protocol; items collection
  (kind, owner, visibility, content hash, status); audit log.
- Storage migration (D1 + D2): flatten; items with a kind and no required initiative (upload form
  and contribution record included); rewrite the 14 `../` links; registry from overview notes;
  retire the hard-coded lists; one last graph rebuild with graphify, by hand.
- Deploy: API to Cloud Run (reads the published build from GCS on start), UI to Vercel; Next.js
  14 → 16.
- Update PROTOCOL §3, CLAUDE.md ("first path segment is an initiative" no longer holds), the
  curator agent.
- **Check:** an invited user signs in with a code at the deployed URL and asks a question; a member's
  attempt to approve gets 403 (test); the test suite passes; the rebuilt graph keeps 0 shape-based
  similarity edges and ~172/324 nodes/edges.

### Phase 2 — Contribute and build from the web (R1, R2)

- Upload straight to GCS; duplicate check by content hash.
- Cloud curate/enrich (D7) producing the draft note; contributor edits and approves; admin approves.
- WDB's own extraction and matching (D10, T12) replaces graphify: items join the graph on approval;
  full reprocess as a Cloud Run Job → report → Publish / Roll back (D5).
- Admin pages: approval queue (item, note and proposed links), reprocesses (history, report,
  publish, rollback), initiatives, users (invite, role).
- Lifecycle of organisation items: edit a note (append `## Updates`, per PROTOCOL §7), supersede,
  retire (removes the item's links and any thing only it mentioned).
- Contributions by link (web page, paper URL, repo) from the UI.
- **Check (switch-over gate):** the D10 switch-over check passes against the last graphify graph.
  Then: a member uploads a PDF, an admin approves it and its links, and a question cites the new
  file — without any terminal.

### Phase 3 — Two brains (R5, and the base for R4)

- Private uploads: auto-drafted and indexed for their owner, no admin approval needed (nobody else
  sees them).
- Notes and ideas written in the app (D2), private by default, promotable like any item.
- A **Related** panel on every item: shared things plus similarity (D10).
- Passage vectors move from the Chroma file to Atlas Vector Search with owner/visibility filters.
- Graph: a private item's links are stored as private and point at the organisation's things;
  "my brain" = organisation links + mine, one query filtered by visibility (D6, D10).
- Mode C: private tables join the catalog for their owner only.
- Ask gets a scope switch: Organisation / Mine / Both. Answers label each citation's origin ("your
  file" vs "WorldFish knowledge base").
- "Promote to organisation" button → normal approval flow.
- **Check:** leak tests on all three modes (user A's private file never appears for user B, in any
  scope); a private PDF answers its owner's question; an admin sees it labelled as private.

### Phase 4 — Workspaces: think and write with the brain (R4)

- A workspace = a named private project (e.g. "Grant proposal: nutrition SSF Kenya") holding files,
  notes, a chat and drafts.
- Chat grounded in the workspace + organisation brain, with the same citations and refusals.
- A document editor (BlockNote or Tiptap — pick after a one-day prototype) with actions such as
  "find evidence in the knowledge base", "what supports or contradicts this idea", "which
  initiatives connect to this", "draft this section from my notes". Every factual statement the AI
  adds about WorldFish work carries a citation; text without one is marked as draft text.
- Answer contract extension: a `draft` kind in `wdb_contract` (generated prose allowed; claims about
  the knowledge base must cite; uncited sentences flagged), so the "never invents" promise still
  holds where it matters.
- Export to Word.
- **Check:** a user writes a proposal section that cites at least one organisation source and one of
  their own files, and the export keeps the references.

### Phase 5 — Open to more people

- Answer feedback ("this is wrong") → admin queue.
- Scorecard trend over time and full reprocesses (the scorecard itself starts in the Quality track, §5b).
- Per-user cost view and a monthly budget (the cost tracker exists today).
- Email notifications (submission approved / sent back; full reprocess published).
- Model bump (D9) through a full-reprocess report.
- Restore drill from soft delete / object versions; monitoring and error alerts.
- A read-only `viewer` role if wider audiences only need to ask.
- Revisit self-approval (§9.1): require a second admin once more people contribute.

---

## 5b. Quality track (runs alongside the phases)

From [intelligence-review.md](intelligence-review.md): the architecture stays, the parts inside
it get better, and a scorecard measures every change.

- **Now, on the local stack (before or during Phase 1):** Q1 scorecard (golden questions,
  including must-refuse and non-English); Q2 passage search fixes (long-input multilingual
  embedder — today's model cuts off 42% of chunks — keyword + vector hybrid, note-summary
  prefixes, calibrated refusal floor); Q3 checkable passage citations; Q4 LLM router.
- **With the new extraction (Phase 2):** Q5 is now D10 (task T12); Q6 Docling parsing; Q7
  verified queries for Mode C; the scorecard becomes one of the full reprocess's automatic
  checks.
- **With workspaces (Phases 4–5):** Q8 cluster/initiative summaries; Q9 per-paper fact tables.

### Scorecard baseline — 2026-12-15 (T03)

`uv run --env-file .env python -m scorecard --live` over the 72 reviewed reference questions:
modes A and C on Opus 4.8, B on Sonnet 4.6, judge `claude-opus-5-5`; $4.68. Each cell is
hits/applicable. *Correct* = the expected outcome, every expected fact and no trap claim. The two
errors are Mode C questions that crashed on a date filter instead of refusing (a bug, not counted
in the other columns).

| Group | n | Errors | Correct | Routing | Outcome | Facts stated | Traps claimed | Source recall | Refusal precision | Refusal recall | A cite-check | C exact |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A graph | 13 | 0 | 11/13 | 10/13 | 12/13 | 39/43 | 0/11 | 0.77 | 0/1 | — | 3/5 | — |
| B passages | 16 | 0 | 8/16 | 7/16 | 16/16 | 33/53 | 0/1 | 0.91 | — | — | 1/1 | — |
| C numbers | 18 | 2 | 6/16 | 7/16 | 11/16 | 10/32 | 1/5 | 0.44 | 0/5 | — | — | 5/16 |
| X blended | 5 | 0 | 2/5 | 1/5 | 4/5 | 7/10 | 0/1 | 0.60 | 0/1 | — | 3/3 | 1/3 |
| R must refuse | 15 | 0 | 4/15 | 7/15 | 5/15 | 1/3 | 1/17 | 0.67 | 5/5 | 5/14 | — | — |
| L non-English | 5 | 0 | 3/5 | 0/5 | 5/5 | 2/5 | 0/2 | 0.25 | 1/1 | 1/1 | — | 0/2 |
| **All** | 72 | 2 | **34/70** | 32/70 | 53/70 | 92/146 | 2/37 | 0.65 | 6/13 | 6/15 | 7/9 | 6/21 |

---

## 6. Features you may not have listed

Folded into the phases above: full-reprocess preview and rollback; duplicate-upload check; editing,
superseding and retiring organisation items; adding links/repos from the UI; audit log ("who
added/approved/built what"); answer feedback; notifications; per-user cost; restore from backup.

Worth deciding later: a **sensitivity flag** on items (e.g. contains personal data), browsing the
catalogue without asking a question, and better document parsing (Docling) if tables in PDFs come
out badly.

---

## 7. What does not change

- The answer contract (`wdb_contract`) and honest refusals; the router never back-fills one mode
  with another.
- Both extraction guards — moved from a session's prompt into code and checked automatically: the
  format-blind rule in the extraction instructions plus a check; the canonical-entity rule becomes
  matching on arrival (D10).
- `gate.apply()` as the only mover of submissions; nothing reaches the organisation brain without
  admin approval.
- Tests offline and deterministic by default (Replay backends), now including the cloud extraction.

---

## 8. Risks

| Risk | Mitigation |
|---|---|
| The new extraction (D10) is worse than today's graph. | The D10 switch-over check against the last graphify graph and the scorecard; automatic checks block a full reprocess. |
| Matching merges two different things (two projects with similar names). | Standard codes first; Claude decides with descriptions, not names alone; the admin sees links at approval; merges are logged and can be undone. |
| Notes and ideas read as evidence. | Cited with kind, author and date; an idea is never evidence for a factual claim (D2). |
| Private material leaks into organisation answers. | One scope filter in code, leak tests on every mode, private items and their links never reach organisation queries. |
| Admins can read private proposals — users may not expect it. | Shown on every private item and at sign-up. |
| Workspace drafting erodes "never invents". | The `draft` answer kind marks uncited text; claims about WorldFish work must cite. |
| Clerk becomes a lock-in. | Auth check in one FastAPI dependency; WDB's own database holds ownership and visibility. |
| Cost creep from per-item Opus calls. | Content-hash cache, Batch API for full reprocesses, Claude asked to match only when close candidates exist, cost view, D9 bump to the cheaper Opus 5.5. |

---

## 9. Owner decisions

Decided 2026-12-14:

1. **Self-approval: allowed during the testing phase.** An admin may approve their own submission.
   The audit log records it; revisit before opening to more people (Phase 5).
2. **Sign in with Microsoft: not now** — CGIAR IT registration is too heavy. Email code stays.
3. **Existing knowledge base:** all current ~50 items become `org`, with the owner as contributor.

Added 2026-12-15:

4. **No initiative required.** Anything can be added — documents, datasets, notes, ideas — and the
   user chooses only private or organisation; the system connects items by itself (R6, D2).
5. **Categories:** person, organisation, place, project, publication, dataset, species, and topic
   for everything else. General on purpose; a category is added only when many items need it (D10).
6. **Admins review links:** when approving an item, an admin sees the links the system found and
   can remove wrong ones.
7. **Notes and ideas can enter the organisation brain** after admin approval, always shown with
   author and date.
8. **graphify is replaced** by WDB's own extraction and matching on Atlas (D10). The current graph
   may change freely during the rebuild phase.

---

## Sources

- GCS: [soft delete](https://docs.cloud.google.com/storage/docs/soft-delete),
  [object versioning](https://docs.cloud.google.com/storage/docs/object-versioning),
  [resumable uploads](https://docs.cloud.google.com/storage/docs/resumable-uploads),
  [object contexts](https://docs.cloud.google.com/storage/docs/object-contexts),
  [Cloud Run 32 MB limit workaround](https://medium.com/google-cloud/bypass-the-cloud-run-32mb-limit-with-cloud-storage-65c24156189)
- Login: [Clerk pricing changelog (50k free users)](https://clerk.com/changelog/2026-02-05-new-plans-more-value),
  [Clerk pricing](https://clerk.com/pricing),
  [Better Auth vs Clerk for B2B](https://shiftfast.dev/blog/clerk-vs-better-auth-b2b-saas),
  [Better Auth JWT plugin](https://better-auth.com/docs/plugins/jwt),
  [IAP for Cloud Run](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run)
- Extraction and matching (D10): [GraphRAG](https://microsoft.com/en-us/research/blog/graphrag-new-tool-for-complex-data-discovery-now-on-github),
  [Graphiti](https://github.com/getzep/graphiti),
  [Graphiti on Neo4j](https://neo4j.com/blog/developer/graphiti-knowledge-graph-memory/),
  [Graphiti MCP server (groups)](https://github.com/getzep/graphiti/blob/main/mcp_server/README.md),
  [LightRAG extraction](https://neo4j.com/blog/developer/under-the-covers-with-lightrag-extraction/),
  [Neo4j KG builder](https://neo4j.com/docs/neo4j-graphrag-python/current/user_guide_kg_builder.html),
  [MongoDB GraphRAG](https://www.mongodb.com/docs/atlas/ai-integrations/langchain/graph-rag/),
  [name-matching leaves duplicates](https://arxiv.org/html/2510.14271v1),
  [LELA entity linking](https://arxiv.org/html/2601.05192v1),
  [schema before extraction](https://www.tigergraph.com/blog/how-to-build-knowledge-graph-with-llms-for-enterprise-ai/),
  [entity resolution as ongoing](https://atlan.com/know/ai-agent/knowledge-graph/knowledge-graph-construction-for-ai/),
  [Smart Connections](https://cdn.jsdelivr.net/gh/brianpetro/obsidian-smart-connections@main/README.md),
  [Connected Papers](https://libguides.lmu.edu/AIresearchtools/CP)
- Data: [multi-tenant RAG with pgvector](https://render.com/articles/multi-tenant-rag-postgresql-pgvector),
  [Graphiti graph namespacing](https://help.getzep.com/graphiti/core-concepts/graph-namespacing)
  (considered for per-user graphs; not needed at this size)
- Jobs: [Cloud Run Jobs vs Batch](https://medium.com/google-cloud/cloud-run-jobs-vs-cloud-batch-choosing-your-engine-for-run-to-completion-workloads-8590a8e3a3b1)
- Frontend: [Next.js 16](https://nextjs.org/blog/next-16),
  [BlockNote vs Tiptap](https://tiptap.dev/alternatives/blocknote-vs-tiptap),
  [Docling](https://arxiv.org/html/2501.17887v1)
