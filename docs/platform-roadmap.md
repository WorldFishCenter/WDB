# WDB — platform roadmap: from a maintainer's terminal to a web platform

**Date:** 2026-12-14 · **Status:** PLAN — signed off by the owner 2026-12-14; work is tracked in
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
files, so lane A and lane B can run side by side. Later phases are broken into tasks when Phase 1
nears completion.

| ID | Task | Where in this plan | Lane | Needs first | Status | PR |
|---|---|---|---|---|---|---|
| T01 | Back up `knowledge_base/` to GCS (`wdb-kb`, versioning + soft delete). Done 2026-12-14: private bucket in `europe-west1` (uniform access, public access prevented, versioning, 30-day soft delete, noncurrent versions deleted after 365 days); the KB copied as it is under `legacy/`, without `.DS_Store` and `.index/`; restore from soft delete tested | Phase 0, D1 | — | GCP project id | done | [#25](https://github.com/WorldFishCenter/WDB/pull/25) |
| T02 | Track the plan docs; this status table; notices on docs that still describe the git flow | Phase 0 | — | — | done | [#24](https://github.com/WorldFishCenter/WDB/pull/24) |
| T03 | Scorecard runner + baseline | §5b Q1 | B | owner review of the questions | todo | |
| T04 | UI upgrade, Next.js 14 → 16 | Phase 1, D8 | A | T02 | done | [#26](https://github.com/WorldFishCenter/WDB/pull/26) |
| T05 | Clerk login (invitation-only, email code); roles checked server-side | Phase 1, D3 | A | T04, Clerk account | done | [#27](https://github.com/WorldFishCenter/WDB/pull/27) |
| T06 | Initiatives as tags, flat storage, registry from overview notes | Phase 1, D2 | B | T03 | todo | |
| T07 | Passage search fixes (embedder, hybrid, note-summary prefix, calibrated floor) | §5b Q2 | B | T06 | todo | |
| T08 | Checkable passage citations | §5b Q3 | B | T07 | todo | |
| T09 | LLM router + multilingual entity matching | §5b Q4 | B | T08 | todo | |
| T10 | Contribution workflow on Atlas (`MongoWorkflowStore`), audit log, items with owner/visibility. The workflow uses Atlas when `WDB_MONGODB_URI` is set (SQLite otherwise); each submission's history (state, time, actor, note) is the audit log. The items collection (owner, visibility, content hash) moves to Phase 2 | Phase 1, D4 | A | T05, Atlas project | in review | [#28](https://github.com/WorldFishCenter/WDB/pull/28) |
| T11 | Deploy: API to Cloud Run reading the published build from GCS, UI to Vercel. Left by T10: uploads are staged on local disk (`wdb_ingest/_staging`), the one-build-at-a-time lock holds only within one process, and Atlas accepts only listed IP addresses while Cloud Run has no fixed one (Cloud NAT, or open the list) | Phase 1, D8 | A | T01, T06, T10 | todo | |

---

## 1. The requirements (owner, 2026-12-14)

| # | Requirement | Short name |
|---|---|---|
| R1 | Everything is done from the web app: upload, curate/enrich, store, build, admin. No terminal. | Frontend-only |
| R2 | A few **admins** (owner + few others) are the only ones who approve content and run builds. | Admin role |
| R3 | Login and permissions: external service (e.g. Clerk) or built-in — choose the best. Staff have CGIAR (Microsoft) accounts; **no dependency on the organisation's IT**. | Login |
| R4 | A user can upload material that does **not** go into the organisation's knowledge base (an idea, a grant proposal) and explore or write it with the knowledge base as context. | Private work |
| R5 | Each user has **their own brain** (what they added); the **organisation brain** is everyone's approved material. | Two brains |

Answers given while planning: private material is visible to **its owner and the admins**;
sending documents to the **Anthropic API is fine**; **under 30 users** in the first year.

From the previous discussion (same day): drop the initiative folders and record initiatives as
tags; store files in Google Cloud Storage (GCS).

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
| One initiative per file, encoded in the folder; initiative lists hard-coded in two places that disagree. | [wdb_paths.py:31](../wdb_paths.py#L31), [mode_a/extract.py:36](../mode_a/extract.py#L36) | R4, R5 |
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
  - `builds/<version>/` — each build's outputs (`graph.json`, `graph.html`, `GRAPH_REPORT.md`,
    `BUILD_INFO.md`, per-file extraction fragments) and `builds/CURRENT` (the live version).
- Object versioning + soft delete on `wdb-kb` (soft delete is Google's recommended protection;
  3–90 days), lifecycle rule pruning old versions. Uniform bucket-level access, public access
  prevention.
- Files reach GCS **directly from the browser** through a resumable upload session the API opens
  (Google's recommended pattern; keeps large files off the API, which Cloud Run caps at 32 MB per
  request).
- The app never exposes bucket paths; it streams or signs short-lived URLs after checking access.

### D2. Initiatives are tags, not folders — *Decided*

- Each note's header carries `initiatives: [peskas, ssf_research]` (zero or more).
- The list of initiatives **is** the set of initiative overview notes (`<initiative>_about.md`,
  title = canonical name, optional `aliases:`). New initiative = new overview note, no code change.
- Notes link to files **by name**, not `../folder/` path. File names are unique (checked at upload).
- Replaces `KNOWN_INITIATIVES`, Mode A's `INITIATIVES`/`_ALIASES`, the folder-name match in Mode B's
  refusal check, and folder tokens in Mode C's catalog with one registry read from the notes.
- graphify ignores the new header field (it copies only four fields); the app reads it from a small
  catalogue built from the notes, and the graph keeps expressing membership as an edge to the
  initiative's overview node, as today.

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
  the existing `WorkflowStore` seam), the audit log, builds, workspaces, and from Phase 3 the passage
  vectors (Atlas Vector Search, filtered by owner/visibility in the same query).
- **Why Atlas:** the team already runs it for Peskas, the earlier design docs already chose it for
  workflow and vectors, and it removes the Chroma index file. **Alternative:** Postgres + pgvector
  on Cloud SQL, whose row-level security enforces visibility inside the database — worth it if WDB
  ever holds material that needs database-enforced isolation; at 30 users, one enforced filter in
  code plus leak tests (D6) is enough.

### D5. The build runs in the cloud, guards in code — *Recommended*

The key change for R1/R2. Today graphify's extraction is driven by a Claude Code session that pastes
the guards into its subagents. graphify's non-LLM steps are already plain library functions
(`build_merge`, `cluster`, `report.generate`, `export.to_json/to_html`, graphify 0.8.35), so WDB
takes over **only the extraction step**:

1. For each new or changed approved file: one Claude call with graphify's extraction instructions
   **plus both guards and the list of existing canonical node ids**, returning nodes/edges as
   structured output. Cached by file content hash. A full rebuild goes through the Batch API (half
   price).
2. Canonical-id remap (the CLAUDE.md merge step) as deterministic code.
3. graphify `build_merge` (label dedup on, LLM dedup off) → `cluster` → report → export.
4. Rebuild the passage index; write `BUILD_INFO.md` automatically (date, model id, graphify
   version, counts).
5. **Automatic checks** (block publish if any fails): no shape-based similarity edges; no new node
   whose label or alias equals an existing canonical node; node/edge change within a threshold;
   a fixed set of reference questions still answer the same way.
6. Result saved as a **candidate** in `builds/<version>/`. An admin reads the build report (what
   was added, removed, merged; check results) and clicks **Publish**, which moves `CURRENT`. The API
   loads the new version without redeploying. **Rollback** = move `CURRENT` back.

Runs as a Cloud Run Job started by the API; one build at a time (single-builder rule kept, now as
a lock). Before switching over, the cloud build must reproduce the current graph's properties
(Phase 2 exit check).

### D6. Visibility: private and organisation — *Decided (owner + admins)*

- Every item has an **owner** and a **visibility**: `private` (owner + admins) or `org`
  (everyone, only after admin approval).
- **Private items never feed organisation answers.** They appear only in the owner's brain, and in
  admin views labelled as someone's private item.
- The UI says it plainly on every private item: *"Private — visible to you and WDB admins."*
- **My brain** = my private items + my approved contributions. **Organisation brain** = all
  approved items. In Ask and in workspaces the user picks: Organisation, Mine, or Both.
- **Promote** a private item = submit it to the normal approval flow; it becomes `org` only when an
  admin approves and a build publishes it.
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

Current pins are still served and not deprecated: `claude-opus-4-8` (build, curate, Mode C) and
`claude-sonnet-4-6` (Mode B). Keep them until the cloud build exists, then bump deliberately to
`claude-opus-5-5` (cheaper: $4/$20 vs $5/$25 per million tokens) with one rebuild, compared through
the build report. The pin then lives in **one** config value instead of three files.

---

## 4. Roles and permissions

| Action | Member | Admin |
|---|---|---|
| Ask the organisation brain | ✅ | ✅ |
| Upload private material, use own brain and workspaces | ✅ | ✅ |
| Submit an item to the organisation (draft note, approve own draft) | ✅ | ✅ |
| Approve a submission into the organisation | — | ✅ (own included during testing — §9) |
| Run a build, publish, roll back | — | ✅ |
| Edit, supersede or retire organisation items | Propose | ✅ |
| Manage initiatives (create overview notes) | Propose | ✅ |
| Invite users, change roles | — | ✅ |
| See others' private items | — | ✅ (labelled) |

The existing state machine stays: `SUBMITTED → DRAFTED → UNDER_REVIEW → PENDING → QUEUED → BUILT →
LIVE`; "curator" and "maintainer" merge into **admin**; `gate.apply()` stays the only thing that
moves a submission.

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
  (owner, visibility, initiatives, content hash, status); audit log.
- Storage migration (D1 + D2): flatten, add `initiatives:` headers, rewrite the 14 `../` links,
  registry from overview notes, retire the hard-coded lists; one full graph rebuild (still by hand
  in this phase).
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
- Cloud build (D5): Build button → Cloud Run Job → build report → Publish / Roll back.
- Admin pages: approval queue, builds (history, report, publish, rollback), initiatives, users
  (invite, role).
- Lifecycle of organisation items: edit a note (append `## Updates`, per PROTOCOL §7), supersede,
  retire (removes the file's nodes via graphify's `prune_sources`).
- Contributions by link (web page, paper URL, repo) from the UI.
- **Check (switch-over gate):** rebuild the whole current knowledge base in the cloud and compare
  with the last hand build — no new duplicate canonical nodes, no shape-based edges, reference
  questions unchanged. Then: a member uploads a PDF, an admin approves, builds, publishes, and a
  question cites the new file — without any terminal.

### Phase 3 — Two brains (R5, and the base for R4)

- Private uploads: auto-drafted and indexed for their owner, no admin approval needed (nobody else
  sees them).
- Passage vectors move from the Chroma file to Atlas Vector Search with owner/visibility filters.
- Graph: private items get their own extraction fragment, pointed at organisation canonical ids;
  "my brain" = organisation graph + my fragments, merged in memory when I ask.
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
  "find evidence in the knowledge base", "which initiatives connect to this", "draft this section
  from my notes". Every factual statement the AI adds about WorldFish work carries a citation; text
  without one is marked as draft text.
- Answer contract extension: a `draft` kind in `wdb_contract` (generated prose allowed; claims about
  the knowledge base must cite; uncited sentences flagged), so the "never invents" promise still
  holds where it matters.
- Export to Word.
- **Check:** a user writes a proposal section that cites at least one organisation source and one of
  their own files, and the export keeps the references.

### Phase 5 — Open to more people

- Answer feedback ("this is wrong") → admin queue.
- Scorecard trend over builds (the scorecard itself starts in the Quality track, §5b).
- Per-user cost view and a monthly budget (the cost tracker exists today).
- Email notifications (submission approved / sent back; build published).
- Model bump (D9) through the build report.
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
- **With the cloud build (Phase 2):** Q5 WDB extraction schema with authority IDs; Q6 Docling
  parsing; Q7 verified queries for Mode C; the scorecard becomes one of the build's automatic
  checks.
- **With workspaces (Phases 4–5):** Q8 cluster/initiative summaries; Q9 per-paper fact tables.

---

## 6. Features you may not have listed

Folded into the phases above: build preview and rollback; duplicate-upload check; editing,
superseding and retiring organisation items; adding links/repos from the UI; audit log ("who
added/approved/built what"); answer feedback; notifications; per-user cost; restore from backup.

Worth deciding later: a **sensitivity flag** on items (e.g. contains personal data), browsing the
catalogue without asking a question, and better document parsing (Docling) if tables in PDFs come
out badly.

---

## 7. What does not change

- The answer contract (`wdb_contract`) and honest refusals; the router never back-fills one mode
  with another.
- Both extraction guards and the canonical-id remap — moved from a session's prompt into code and
  checked automatically.
- `gate.apply()` as the only mover of submissions; nothing reaches the organisation brain without
  admin approval and a published build.
- Tests offline and deterministic by default (Replay backends), now including the cloud extraction.

---

## 8. Risks

| Risk | Mitigation |
|---|---|
| The cloud extraction drifts from today's graph quality. | Phase 2 switch-over gate compares against the last hand build; automatic checks block publish. |
| Private material leaks into organisation answers. | One scope filter in code, leak tests on every mode, private never indexed into the organisation build. |
| Admins can read private proposals — users may not expect it. | Shown on every private item and at sign-up. |
| Workspace drafting erodes "never invents". | The `draft` answer kind marks uncited text; claims about WorldFish work must cite. |
| Clerk becomes a lock-in. | Auth check in one FastAPI dependency; WDB's own database holds ownership and visibility. |
| Cost creep from per-file Opus calls. | Content-hash cache, Batch API for rebuilds, cost view, D9 bump to the cheaper Opus 5.5. |

---

## 9. Owner decisions (2026-12-14)

1. **Self-approval: allowed during the testing phase.** An admin may approve their own submission.
   The audit log records it; revisit before opening to more people (Phase 5).
2. **Sign in with Microsoft: not now** — CGIAR IT registration is too heavy. Email code stays.
3. **Existing knowledge base:** all current ~50 items become `org`, with the owner as contributor.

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
- Data: [multi-tenant RAG with pgvector](https://render.com/articles/multi-tenant-rag-postgresql-pgvector),
  [Graphiti graph namespacing](https://help.getzep.com/graphiti/core-concepts/graph-namespacing)
  (considered for per-user graphs; not needed at this size)
- Jobs: [Cloud Run Jobs vs Batch](https://medium.com/google-cloud/cloud-run-jobs-vs-cloud-batch-choosing-your-engine-for-run-to-completion-workloads-8590a8e3a3b1)
- Frontend: [Next.js 16](https://nextjs.org/blog/next-16),
  [BlockNote vs Tiptap](https://tiptap.dev/alternatives/blocknote-vs-tiptap),
  [Docling](https://arxiv.org/html/2501.17887v1)
