# WDB — platform roadmap: from a maintainer's terminal to a web platform

**Date:** 2026-12-14, revised 2026-12-15 (items without initiatives, WDB's own extraction, and
a clean rebuild instead of bridging the old graph — [§9](#9-owner-decisions)) · **Design:**
[architecture.md](architecture.md) · **Status:** PLAN — signed off by the owner; work is tracked in
the [Status](#status) table below · **Replaces the open forks in:**
[production-stack-design.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/docs/production-stack-design.md) and
[ingestion-pipeline-design.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/docs/ingestion-pipeline-design.md) (both deleted at T21; links are to
the last commit that has them; where
this plan differs, this plan wins and says why).

**What this is.** The owner's new requirements (below), turned into decisions and an ordered set
of phases, each with a check that says when it is done. It keeps everything that makes WDB worth
having (honest answers, the two extraction guards, the approval gate, the three answer modes) and
changes how people reach it.

---

## Status

One row per pull-request-sized task. **Each task runs in its own session:** read this file,
[architecture.md](architecture.md) and [CLAUDE.md](../CLAUDE.md); branch
`lore/<topic>` off `main`; open a pull request into `main`; set the row to *in review* with the PR
link, then *done* once merged. Within a lane, run one task at a time — the lanes touch different
files, so lanes A, B and C can run side by side. Later phases are broken into tasks when Phase 1
nears completion.

| ID | Task | Where in this plan | Lane | Needs first | Status | PR |
|---|---|---|---|---|---|---|
| T01 | Back up `knowledge_base/` to GCS (`wdb-kb`, versioning + soft delete). Done 2026-12-14: private bucket in `europe-west1` (uniform access, public access prevented, versioning, 30-day soft delete, noncurrent versions deleted after 365 days); the KB copied as it is under `legacy/`, without `.DS_Store` and `.index/`; restore from soft delete tested | Phase 0, D1 | — | GCP project id | done | [#25](https://github.com/WorldFishCenter/WDB/pull/25) |
| T02 | Track the plan docs; this status table; notices on docs that still describe the git flow | Phase 0 | — | — | done | [#24](https://github.com/WorldFishCenter/WDB/pull/24) |
| T03 | Scorecard runner + baseline | §5b Q1 | B | owner review of the questions | done | [#30](https://github.com/WorldFishCenter/WDB/pull/30) |
| T04 | UI upgrade, Next.js 14 → 16 | Phase 1, D8 | A | T02 | done | [#26](https://github.com/WorldFishCenter/WDB/pull/26) |
| T05 | Clerk login (invitation-only, email code); roles checked server-side | Phase 1, D3 | A | T04, Clerk account | done | [#27](https://github.com/WorldFishCenter/WDB/pull/27) |
| T10 | Contribution workflow on Atlas (`MongoWorkflowStore`), audit log, items with owner/visibility. The workflow uses Atlas when `WDB_MONGODB_URI` is set (SQLite otherwise); each submission's history (state, time, actor, note) is the audit log. The items collection (owner, visibility, content hash) moves to Phase 2 | Phase 1, D4 | A | T05, Atlas project | done | [#28](https://github.com/WorldFishCenter/WDB/pull/28) |
| T06 | ~~Items, not initiatives on today's folders and graph~~ — **replaced** by T15–T19: it bridged the old graph instead of rebuilding (work kept on branch `lore/items-not-initiatives`, not merged) | — | — | — | replaced | |
| T07–T09, T11–T13 | ~~Passage fixes, citations, router, deploy, own extraction, KB-scope answers~~ — **replaced**: folded into T17 (T07), T20 (T08, T09, T13), T18–T19 (T12), T23 (T11) | — | — | — | replaced | |
| T14 | [Architecture](architecture.md) and this task list for the clean rebuild | §9.9 | — | — | done | [#32](https://github.com/WorldFishCenter/WDB/pull/32) |
| T15 | **Store:** Atlas `items`, `passages`, `things`, `links`, `settings` with indexes; the item states in `gate.py`; the one scope filter; one GCS object per item; storage behind one interface (in-memory for unit tests, Atlas Local in Docker for integration). In `wdb_store/`; the vector and keyword search indexes are declared and created by T17 once the embedding size is known | [arch §4, §6](architecture.md#4-the-data) | A | T14 | done | [#33](https://github.com/WorldFishCenter/WDB/pull/33) |
| T16 | **Read and describe:** documents → text with locations; tables → profile and Parquet (the enricher's profiling code); one Claude call → kind, title, summary, authors, date, language, column meanings; Replay backend. In `wdb_process/`; tables must be tidy (the enricher's check), else the item fails with what to fix | [arch §5](architecture.md#5-adding-an-item) 1–3 | A | T15 | done | [#34](https://github.com/WorldFishCenter/WDB/pull/34) |
| T17 | **Passages and search:** chunks with locations and a title/summary prefix; embedder and reranker picked by a bake-off on the scorecard's B and L questions; keyword + vector search in Atlas, filtered by scope | arch §5.4, §7 | B | T16 | done | [#35](https://github.com/WorldFishCenter/WDB/pull/35) |
| T18 | **Things and links:** extraction (eight categories, codes, quotes); the format-blind rule and its check; matching on arrival (code → candidates → Claude); merge log; links with basis, model, rule version, visibility | arch §5.5–6 | C | T16 | done | [#36](https://github.com/WorldFishCenter/WDB/pull/36) |
| T19 | **Load today's knowledge base:** a one-time script runs the original files and overview notes through T16–T18; curated column meanings and context notes imported once as each item's starting description; all items `org`, owner as contributor (§9.3); report with the connection checks | arch §11–12 | A | T17, T18 | done | [#37](https://github.com/WorldFishCenter/WDB/pull/37) |
| T20 | **Answering on the new store** (likely two PRs): router on `things` (Claude, multilingual); connections from links; passages with the Citations API and a quote check; numbers over Parquet; citations point to items; answers speak for the knowledge base. Merges only if the scorecard passes ([arch §11](architecture.md#11-quality-and-tests)) | arch §7 | B | T19 | done | [#41](https://github.com/WorldFishCenter/WDB/pull/41) |
| T21 | **Remove the old system** in one PR ([arch §10](architecture.md#10-kept-and-removed)); rewrite CLAUDE.md, README, RUNNING, USER_GUIDE, `.claude/rules`; delete the five replaced design docs | arch §10 | A | T20 | done | [#44](https://github.com/WorldFishCenter/WDB/pull/44) |
| T22 | **Add and review in the web app:** Add (file, link, note, idea; private by default, "share with the organisation"); item page (summary, kind, links found, owner edits); admin queue (approve, return with a reason, remove links, undo a wrong merge from T18's merge log) | arch §5–6 | C | T18 | done | [#38](https://github.com/WorldFishCenter/WDB/pull/38) |
| T23 | **Deploy:** API on Cloud Run (no local models) with the processing queue (Cloud Tasks); UI on Vercel; Atlas network access (Cloud NAT or an open list); secrets in Secret Manager | D8 | A | T21, T22 | done | [#66](https://github.com/WorldFishCenter/WDB/pull/66) |
| T24 | **Curated links** (owner, 2026-12-16): on the item page an owner or admin adds a link (thing —relation→ thing, with a note saying why), stored with basis `curated`, its author and date; answers show and cite it like the others, and Mode A treats it as stated. Brings back the deliberate cross-links the companion notes carried | arch §4.2, §6 | C | T22 | done | [#55](https://github.com/WorldFishCenter/WDB/pull/55) |
| T25 | **Grain for datasets** (owner, 2026-12-16): describe drafts one line per dataset saying what one row is ("one catch item of a trip"), for new datasets and the 11 loaded ones; the reviewer confirms or edits it on the item page; Mode C aggregates at that unit, and datasets whose rows are the same subject may connect (grain is a subject, not a shape). Done 2026-12-18: the 11 loaded datasets drafted ($0.29), awaiting T26's confirmation; their row subjects connect once their links are extracted again (T26 or the next reprocess). Scorecard 58/72 against 56/72, refusal recall 15/15, traps 0/38, no errors, no question worse ($3.91) | arch §5, §7 | C | T24 | done | [#58](https://github.com/WorldFishCenter/WDB/pull/58) |
| T26 | **Review the loaded items once:** an admin reviews T19's 27 auto-approved items in place, without moving them out of `org` (summary, kind and links; adds curated links, confirms grain); then the scorecard runs again | arch §6, §11 | A | T24, T25 | todo | |
| T27 | **Check my idea** (owner, 2026-12-16): a person writes an idea (after a field trip, say) and gets back, each point citing its items: work done before on it and what happened, datasets that cover its place or species, people and partners who worked on it, and what the knowledge base does not have, said plainly. The idea stays private unless shared | arch §7 | B | T20 | done | [#45](https://github.com/WorldFishCenter/WDB/pull/45) |
| T28 | **GitHub repositories** (owner, 2026-12-16): a link to a GitHub repo is read for what the repo is for (description, README, topics, docs), never its code; describe says its purpose, who uses it and what data goes in and out; things link it to its project, places and datasets. Private WorldFish repos need a GitHub token. Done: `fetch` reads a `github.com/<owner>/<repo>` link through GitHub's REST API (description, topics, website, README as Markdown without badges or HTML, `docs/*.md` up to 32 KB, at most 10), never the page or the code; optional `GITHUB_TOKEN` (env locally, Secret Manager on Cloud Run) for private repos, and without it a private repo fails saying so; the token never follows a redirect; the duplicate check stays on the text; describe's summary says purpose, users and data in and out, extract lists the repo's projects, places, users and datasets, not its code. the three repos in the store (peskas-context, PondCube, peskas.management) were re-read on 2026-12-18 (about $1, estimated: the script's cost log does not count processing calls); their passages no longer quote page clutter and they link to projects, places, people and datasets, not code; the replay scorecard is unchanged, a live run was not made | arch §5 | A | T22 | done | [#80](https://github.com/WorldFishCenter/WDB/pull/80) |
| T29 | **Types** (owner, 2026-12-16; revised 2026-12-18, replacing the labels of #68): one type per item that readers see, from a fixed list (scientific paper, report, proposal, presentation, protocol or manual, dataset, code repository, application or website, project, note, idea, other); describe picks it from content and link (a github.com repository is a code repository), nobody is asked when adding; shown on the item page and changeable there in one click, by admins in Review. Kind becomes internal, derived from type (dataset, note, idea map to themselves, else document); the word "Kind" leaves the UI. Done: `type` and `type_by` on the item (`label` and `label_by` are no longer read); `kind_of`; describe sees the link and keeps a person's type; the type picker on the item page, in **Your items** and in Review; the Kind field is gone from the edit form; a one-off backfill typed the 27 items already in the store on 2026-12-18 ($1.13; 4 changed kind, the T19 initiative overviews now typed note); `project` added for pages about a project, programme or initiative, which those six overviews are. Answers do not read the type; filters come with T30 | arch §4.2, §5 | C | T25 | done | [#69](https://github.com/WorldFishCenter/WDB/pull/69) |
| T30 | **Overview page** (owner, 2026-12-16): charts of what the knowledge base holds by country, topic, type and date, with filters, always within what the viewer can see. Done: `GET /overview` counts the items the reader may read (the one scope filter, through the Library's own reads and filters, so a bar's count is what the Library then lists) by type, by the places and topics they name, and by the day added; counting only, no model call, no cost. An **Overview** page (one nav entry) draws each as ranked bars in plain HTML and CSS (one hue, the value at each bar's tip, the largest value said in the caption, a table view under each; a single value draws no bar), filtered by type and when added; a type or place bar opens the Library already filtered (`/library` now takes `?type=`, `?place=`, `?since=`), a topic opens on the Map. **Where it is thin**: topics and places resting on two items or fewer, and from the Map's own analysis of `/graph` its thin clusters and the things linked to no other thing. A test shows another user's private item counts nowhere | arch §6, §7 | C | T29, T46 | in review | [#90](https://github.com/WorldFishCenter/WDB/pull/90) |
| T31 | **Consult** (owner, 2026-12-17): the core feature. A person brings their own document (a draft proposal, an idea, a paper) and talks with the knowledge base about it over several turns. The document stays in the conversation only; facts come only from the knowledge base, cited; WDB's own advice is visibly marked; it drafts text on request with checkable citations; conversations are private to their owner, admins included. This row: the design | [arch §7.1](architecture.md#71-consulting-t31) | B | T27 | done | [#47](https://github.com/WorldFishCenter/WDB/pull/47) |
| T31a | **Consult, the conversation:** `Advice` and `Reply` in `wdb_contract`; the `conversations` collection, read only by its owner; `wdb_answer/consult.py` (the opening from T27's link sections, then plan → `answer()` → compose with the Citations API); an `exclude` on `answer()`; `/consult` endpoints. Offline tests: another user and an admin get 404; nothing reaches items, passages or links; advice is never a claim; a span not in its claim is dropped; refusals are shown; no conversation text in the cost log | arch §7.1 | B | T31 | done | [#48](https://github.com/WorldFishCenter/WDB/pull/48) |
| T31b | **Consult in the web app:** a Consult page (my conversations; a new one from pasted text or a file); the conversation (document, turns, cited claims, marked advice, gaps, what was asked, Copy with references, delete); the idea page's button becomes **Consult about this**, and `POST /ideas/{id}/check` goes; USER_GUIDE. A live run on written consultations, after the owner approves its cost | arch §7.1 | C | T31a | done | [#49](https://github.com/WorldFishCenter/WDB/pull/49) |
| T31c | **Answer rules** (owner, 2026-12-17): the owner tunes how WDB answers and consults with written rules and behaviours: simple and understandable without losing accuracy, never verbose or overcomplicated; CLAUDE.md's four coding behaviours (think first, simplicity, surgical, goal-driven) for answers; and ponytail's: answer first, no preamble or recap, every item of a list named, and the reuse ladder (point to what already exists in the knowledge base before suggesting anything new). Where they go: [wdb_answer/GUIDELINES.md](../wdb_answer/GUIDELINES.md), a plain file every mode and consulting read, the tool's own CLAUDE.md; rules only for consulting in `COMPOSE_SYSTEM` (`consult.py`). Honesty stays in code (`HONESTY` in `cite.py`, and the checks). Gated like any answering change: the scorecard not worse | arch §7, §7.1 | B | T31b | done | [#50](https://github.com/WorldFishCenter/WDB/pull/50) |
| T32 | **One conversation window** (owner, 2026-12-18): Ask and Consult become one frame, as in modern chat tools. A typed question gets an answer as Ask does today; an attached or pasted draft or transcript becomes the conversation's context; past conversations in a side list. The system picks the tools behind the scenes; the user never chooses between asking and consulting | arch §7 | C | T31b | done | [#54](https://github.com/WorldFishCenter/WDB/pull/54) |
| T33 | **Transcripts** (owner, 2026-12-18), two steps. (1) WDB reads `.txt`, `.vtt` and `.srt` (Teams, Zoom), so a transcript can be a conversation's context. (2) A transcript can also be added as an item: private by default; describe summarises first (date, speakers, decisions, actions) before things are extracted; type "transcript" (added to T29's list); answers attribute it ("said in a meeting on …"), never as a published result | arch §5, §7 | A | T31a; step 2 also T29 | todo | |
| T34 | **One wire form for answers** (architecture review, 2026-12-18): an answer is encoded and decoded once, in `wdb_contract.wire`; a citation names its type and carries what it states as fields (a link's subject, relation and object; a query's grain and assumptions), so the web app no longer parses claim text back (it had shown two assumptions as one). Conversations kept in the older form are re-encoded when read; the web app's fixtures are checked against the encoder. Scorecard 58/72 as T25 (the one passages question below it in the full run, which this change does not touch and which already varied between runs, passes on its rerun), refusal recall 15/15, traps 0/38, no errors ($4.10) | arch §7 | B | T32 | done | [#59](https://github.com/WorldFishCenter/WDB/pull/59) |
| T35 | **Permissions from the gate** (architecture review, 2026-12-18): what a reader may do with an item (edit, share, review, consult) and whether they may remove a link are worked out by the gate from its own tables; the API sends them and the item page only shows them. Fixes the two drifts the copies had: an admin can remove a wrong link WDB found after approval (the page offered it only while pending), and an admin is no longer offered Consult about another person's private idea. The store itself refuses a curated link to a thing not every reader of the item may read | arch §6 | C | T24 | done |[#60](https://github.com/WorldFishCenter/WDB/pull/60) |
| T36 | **An idea is never evidence** (architecture review, 2026-12-18): a plain question now leaves every idea out of its evidence, as a consultation already did; before, only a line in the prompt kept an idea from being cited. Answering does it once for every mode, and the opening of a consultation uses the same rule. Gated like any answering change: the scorecard not worse. Scorecard 59/72 against 58/72 (T34): no question worse, one better; refusal recall 15/15, traps 0/38, no errors ($3.95, in two runs: the first stopped when the API credit ran out) | arch §7 | B | T32 | done |[#61](https://github.com/WorldFishCenter/WDB/pull/61) |
| T37 | **One Claude call in answering** (architecture review, 2026-12-18): every answering job (route, connections, passages, numbers, consult_plan, consult_compose) calls Claude through one seam, `wdb_answer.claude`, which reads the job's model from the settings on every call; the connections model was read once at startup, so changing it needed a restart. Six model interfaces and twelve live and replay classes become one interface with two adapters; a job's name is its settings key, its cost line and its replay recordings. Prompts are unchanged. Scorecard 59/72 as T36: the full run gave 57/72, and its two questions below T36 (one passages, one numbers question that had passed in 2 of 7 earlier runs) pass on their reruns; refusal recall 15/15, traps 0/38, no errors ($4.07) | arch §7, §11 | B | T36 | done |[#63](https://github.com/WorldFishCenter/WDB/pull/63) |
| T39 | **Cheaper answering models** (owner, 2026-12-18): each answering job tried on `claude-sonnet-5-5` or `claude-haiku-5-5`, the scorecard as the gate, judge on `claude-opus-5-5`. Connections moves to Sonnet by default: 59/72, refusal recall 15/15, traps 0/38, no errors, no question worse; answering costs about $0.033 a question against $0.039 on Opus. Routing on Haiku (refusal recall 13/15) and passages on Sonnet (53/72) lost and stay on Opus; numbers (a tenth of the cost) and consulting (not on the scorecard) were not tried. The scorecard can now try a model for one run (`--model`) without changing the store's settings, and prints cost per job ([results](#cheaper-answering-models--2026-12-18-t39); trials $9.95) | arch §7, §11 | B | T37 | done | [#67](https://github.com/WorldFishCenter/WDB/pull/67) |
| T38 | **One setup** (architecture review, 2026-12-18): adding items and answering share one setup (`wdb_answer.Backends`), built once on first use: one store, one set of files, one Voyage embedder. With Atlas but no model keys, an added item now fails honestly as documented (it crashed before) and asking says what it needs. Wiring only: no answer changes, no scorecard | arch §5, §11 | C | T37 | done |[#65](https://github.com/WorldFishCenter/WDB/pull/65) |
| T40 | **Map** (owner, 2026-12-18): a page where a reader sees how the knowledge base is structured. `GET /graph` returns the things and links the reader may see (through the one scope filter), each thing with its category, how many items mention it and which; ideas included and marked as ideas. The page draws the whole graph, clusters found with Louvain and named by their main topic, coloured by category (a Map-only palette, every hue beside its name) and sized by items; a side panel counts things by category and lists clusters, isolated things, bridges between clusters and thin clusters; clicking a thing lights it and its neighbours and shows its items, link quotes and **Ask about this**. Search, category filter, neighbourhood depth 1–2, and a list view of the same data. Reads only: no answer changes, no scorecard | arch §4, §6 | C | T22 | done | [#70](https://github.com/WorldFishCenter/WDB/pull/70) |
| T41 | **Tests and API deploy on every merge** (owner, 2026-12-18): Vercel shipped the web app on every merge while the API was shipped by hand, so new pages broke live three times (404 on `/conversations` and `/graph`; the Add page crashed on a missing field), and nothing ran on a pull request. GitHub Actions ([ci.yaml](../.github/workflows/ci.yaml)) now runs the offline Python tests and the web app's test, typecheck, lint and build on every pull request and push to `main`; on `main` it builds the API image, deploys `wdb-api` (Workload Identity Federation as `wdb-deploy`, no key in GitHub) and runs a smoke check: `/health` ok and every API path the web app calls answers 401 signed out, never 404. The deploy waits for the owner's Google Cloud set-up and the `GCP_WIF_PROVIDER` variable; branch protection requiring the checks is the owner's to turn on ([RUNNING](../RUNNING.md#deploy)) | D8 | A | T23 | done | [#75](https://github.com/WorldFishCenter/WDB/pull/75) |
| T42 | **Add many at once** (owner, 2026-12-18): the Add page takes up to 20 files (chosen or dropped) or links (pasted one per line) in one go, each sent as its own request, three at a time, so one failure never holds up the rest; one list says how each went (added, already in WDB, or not added with the server's reason and a retry that resumes after the steps that went through) and one share choice covers them all. Web app only, no API change | arch §5 | C | T22 | in review | |
| T43 | **No item stuck being read** (live bug, 2026-12-18): four items stayed in `processing` for good after Anthropic refused describe for lack of credit, the task answered 500 three times and the queue gave up. A call WDB's AI service refuses (a 4xx from Anthropic or Voyage other than 408/409/429) now fails the item with a plain note; any other error is retried by the queue, whose last attempt fails the item too. A failed item offers **Try again** to its owner (item page, Add list); an admin re-queues items left being read for over an hour from Review | arch §5–6 | C | T22 | in review | |
| T44 | **Delete items** (owner, 2026-12-19): an owner deletes their own item in any state, an admin any item: `gate.apply("delete")` moves it to `deleted` (hidden; the history records who and when), so it leaves answers, search, the Map, lists and review at once. An admin **restores** it from its page (back to the state it was deleted from) or **erases** it for good: the item, its passages, links, merges, every stored version of its files and the things no other item mentions go; a thing another item mentions stays, without the names this item's merges gave it. Delete asks first, naming the item; erase asks twice. Delete on the item page and in **Your items**; Review lists deleted items | arch §6 | C | T22 | in review | [#85](https://github.com/WorldFishCenter/WDB/pull/85) |
| T45 | **Cheaper Claude calls** (owner, 2026-12-19, after the API credit ran out): every answering job and describe/extract/match send their fixed instructions as a cache breakpoint; a live scorecard judges all answers in one Message Batch (half price); the cost log counts cache writes and reads at their own rates, batch results at half price and the reading of added items (it missed all three), and the scorecard records cache tokens per job. Scorecard: no question lost to caching, refusal recall 15/15, traps 0/38, no errors; answering ~$0.027 a question against ~$0.033, a scorecard run ~$2.40 against $3.40. Numbers on `claude-sonnet-5-5` lost (three numbers questions worse, two exact numbers wrong) and stays on Opus; consult_plan was not tried (no scorecard covers consulting); describe/extract/match on Sonnet estimated, not switched ([results](#cheaper-claude-calls--2026-12-19-t45); trials $2.59) | arch §7, §8 | B | T39 | in review | [#86](https://github.com/WorldFishCenter/WDB/pull/86) |
| T46 | **Library and Search everywhere** (owner, 2026-12-19): a **Library** page lists every item the reader may see, the organisation's and their own, read only through the one scope filter (`GET /library`). It searches by words (every word, case and accents aside, in the title, the summary or the names of the things an item names), filters by type, place, who added it and when it was added, and sorts by newest, oldest or most connected (the most things named). The server does all of this and pages it; each row opens the item. **Your items** on the Add page gets the same search, sort and pages (`GET /items`). **Search everywhere** (the top bar's search box, or Cmd+K / Ctrl+K) searches items, things and the reader's own conversations in one list moved through by keyboard; an item opens its page, a thing opens on the Map (`/map?thing=`), a conversation opens in Ask (`GET /search`). Tests prove that another user's private item, thing or conversation never appears in any of the three. The search is a scan of what the reader may see, not an Atlas text index: neither the passages search nor an existing index covers titles, summaries and thing names. Scoped reads now leave out the embeddings, as the searches already did: nothing read them back, and leaving them out took the read of 518 things from 71 s to 2 s over a laptop's connection to Atlas. Reads only: no answer changes, no scorecard | arch §6 | C | T22 | in review || [#88](https://github.com/WorldFishCenter/WDB/pull/88) |
| T47 | **Chat tools** (owner, 2026-12-19): three improvements to the conversation window. (1) **Feedback**: a reader rates an answer or reply with a thumb up or down and an optional reason, kept with the turn; before sending they are told an admin will see that one turn (their message, WDB's answer, their reason) and nothing else of the conversation. An admin **Feedback** page lists the rated turns, read by the store one turn at a time, without the conversation around them, its owner or its draft, and flags one **Add to the scorecard** (a flag only: scorecard questions stay in `knowledge_base/`). The owner can withdraw a rating. (2) **Copy and export**: an answer or reply copies as plain text with its numbered sources, or downloads as Markdown or Word (.docx), sources listed at the end; WDB's advice stays marked; a draft is never a source (one server module, `wdb_api.export`). (3) **Find and rename**: the side list searches the reader's own conversations by words (the title and what they wrote, as Search everywhere), and a conversation can be renamed and pinned to the top. No answer changes, no scorecard | arch §7.1 | C | T32 | in review | [#89](https://github.com/WorldFishCenter/WDB/pull/89) |
| T48 | **Charts in number answers** (owner, 2026-12-19): a number answer shows a chart when its rows suit one, decided in plain code after the one query runs, with no extra Claude call: one category and one number make a bar chart (largest first, the top 10 drawn and the rest noted, all in the table), a date, month or year and one number make a line chart, counts (`n`, `n_trips`) are the rows behind the number and are charted only when there is no other; one row or any other shape makes none. The chart is a `Figure` built from the query's own rows, so it carries the SQL and the rows and shows them under it (§8); its caption says the main values in words. Plain SVG for the line, no new library. The claim and the Claude calls are unchanged (a test counts them); the scorecard's judge now also reads the figure, which repeats the cited query and rows, so no scorecard run | arch §7 | B | T45 | in review | [#91](https://github.com/WorldFishCenter/WDB/pull/91) |
| T49 | **Faster pages at no extra cost** (owner, 2026-12-19): the Library, Your items, the Overview, Search, the Map and the conversation list took 10–14 s because Atlas sends about 90 KB/s to WDB and every one read all links and things. Lists now read items without their text, table and steps, things without description and codes, and the links as the ids each item names, grouped on Atlas; the Map reads only the links between two things whole; the conversation list leaves out drafts and replies. The store keeps a read until anything is written (a version every write moves; a reader's kept read is keyed by their own scope), so a page shown again costs one small read. Pages that only read build no model client on a cold start, and the slow imports wait until used. Vercel's functions run in Paris, next to the API, not in Washington. The web app shows what the tab last had while the fresh reply loads, keeps the Map's analysis and layout, and adds a new turn to the conversation shown instead of reading it again. Reads only: no answer changes, no scorecard | arch §4.2 | C | T46 | in review | [#94](https://github.com/WorldFishCenter/WDB/pull/94) |
| T50 | **Fresh content** (owner, 2026-12-19): links and GitHub repositories were read once and datasets are snapshots, so content went stale unseen. (1) Every item has an **as of** date, the source's own if known (GitHub's last push, a page's Last-Modified, else the date the item states), else when WDB read it, shown on its page and beside every citation in answers and exports. (2) A **weekly check** of every link and GitHub item in use asks cheaply whether it changed (GitHub's last push; the page's ETag or Last-Modified; else the content hash): an unchanged source costs no model call, a changed one becomes a **new version of the same item** (gate `refresh`) and is read again through the normal pipeline on the `wdb-process` queue, then goes back to the state it was in (an organisation item stays the organisation's). Cloud Scheduler calls `/tasks/refresh` with the queue's identity (within its free jobs), one Cloud Task per link; `python -m wdb_process.refresh` asks every source without changing anything and prices what would be read again. (3) **Upload a new version** on an uploaded file's page, by its owner in any state in use or an admin, with no new review (owner decision; admin tools list each upload) (gate `revise`): the new file becomes current, the item keeps the earlier ones in `versions`, answers read only the current one (its passages and found links replace the old), curated links stay. (4) Review's admin tools list the links whose last check found a change or could not reach them. Estimate before switching the schedule on (2026-12-19): 9 link items, all GitHub repositories, none changed; reading all 9 again would cost about $1.57, so a week costs $0 to about $1.60, plus nothing on Google (Cloud Tasks and Cloud Run free tiers; the scheduler job is free within 3 per billing account, else $0.10 a month). Citations gain a field and no prompt changes: no scorecard run | arch §4.2, §5, §6 | A | T28 | done | [#97](https://github.com/WorldFishCenter/WDB/pull/97), [#99](https://github.com/WorldFishCenter/WDB/pull/99) |
| T51 | **Duplicates** (owner, 2026-12-19): two things that are one real entity could not be merged (live: two "Peskas Kenya", two "Peskas Zanzibar", "Peskas Mozambique" beside "Peskas Mozambique data pipeline", which held it as an alias), and near-duplicate items counted as different. (1) **Why they did not match**: matching never looked at names, only codes and the five closest things by meaning, then Claude; and three items read at once each made their own "Peskas Kenya", none there yet when it looked. A thing of the mention's category that already holds one of its names (case, accents, punctuation aside; codes must not disagree) is now that thing, checked before Claude and again just before a new thing is made (merge method `name`). Applies to items read from now; nothing to reprocess, the merge below cleans up what is there. (2) **Admin merge of two things** (`Store.merge_things`): links (curated too), item merges, names, codes and readers move to the kept thing, a link between the two is set aside, one transaction logged in `merges` (method `admin`) and undone exactly; only two things the same readers read merge. (3) **Possible duplicates** for admins (`GET /duplicates`, a **Duplicates** page): things of one category the same readers read with a name in common or ≥ 0.93 alike in meaning (text embedded afresh, ~12k Voyage tokens: Atlas sends the stored vectors in 71 s), items sharing ≥ 60% of their wording or ≥ 90% of their summary; floors set on the live store, which lists 22 thing pairs and no item pair. Nothing merges by itself. (4) **The top bar fits again**: the admin pages (Review, Feedback, Duplicates) open from one **Admin** menu built like the theme menu, and the brand and search shrink below 1,120 px instead of 900 px, so every link shows from 900 px up for admins and members. No answer changes, no scorecard | arch §5–6 | C | T22 | in review | [#98](https://github.com/WorldFishCenter/WDB/pull/98) |
| T52 | **Develop ideas and proposals** (owner, 2026-12-19): the conversation helps develop a draft with no new button, mode or page; it only says what it did. (1) The opening's plan call also says what the draft is (idea, proposal with its sections, paper, other) and may ask up to eight questions, one per proposal section the knowledge base could add to; later turns keep three. (2) Discovery by meaning over the whole draft: eight pieces, one Voyage embedding call, each piece's nearest things kept above the router's reranker floor, widening the link sections; a new section lists other initiatives one link away, or two through one item about both (never through a shared thing such as a standard or a country, never through an item about more than five projects). (3) The composer is told the kind in the last message: an idea through what to build on, data, partners and initiatives, gaps and suggested additions; a proposal section by section. (4) "Draft section X" works: the draft's own plans sit in marked advice beside cited facts instead of being dropped. (5) Colleagues' ideas about the same things are listed with the reply as ideas, never evidence (`Reply.ideas`). (6) A line above the opening says what WDB did (`Reply.notice`, "Read as a proposal: 5 of 6 sections checked"). On the live store with Claude replayed, a synthetic proposal naming nothing found six things by meaning in 5 s, and reached four other initiatives through papers about both; before the item-only rule, a shared location standard had joined unrelated projects. Two third-party tools that extraction had filed as projects (a survey app and a data repository, the only such of 58) were made topics on the live store with fresh vectors (2026-12-19; their old documents kept for undo), and extraction now files a tool or service an item only uses as a topic, so new mentions match them; no reprocess needed. The opening's cap stays at eight questions: it runs once per draft, and a proposal's sections need them. Measured live on two written drafts (2026-12-19, $1.30): an idea of 720 characters cost $0.64 in 87 s (7 questions asked), a proposal of 5,100 characters $0.67 in 82 s (8 questions, "5 of 8 sections checked"), against estimates of $0.21 and $0.45: the compose call reads far more evidence than estimated ($0.25–0.28 alone) and the plan asked 7–8 questions; later turns unchanged. `answer()`, the router and the modes are unchanged; the replay scorecard gives the same result on all 71 questions as the last replay (refusal recall 15/15, no errors) | arch §7, §7.1 | B | T32 | in review | [#103](https://github.com/WorldFishCenter/WDB/pull/103) |
| T53 | **An idea written into the box is read as one** (owner, 2026-12-19): an idea typed or pasted as a message (1,450 characters, under the 2,000 at which a paste becomes a draft) was answered as a plain question, so none of T52 ran: no reading as an idea, no discovery by meaning, no notice. The window chose by how text arrived, not by what it is. A first fix ([#104](https://github.com/WorldFishCenter/WDB/pull/104), merged) read a message of 600 characters or more as a draft, a hidden threshold the reader cannot see. Now one small Claude call (`consult_kind`, about $0.002) reads each message in a conversation with no draft and says question or draft; a draft becomes the conversation's draft and the reply is the opening on it; a question is answered as before. The question first went into the router's own call; the live scorecard then gave 54/71 against 57 (A01, A02, A13 lost a person or initiative from their answers), but main's code gives the same 0/5 on those questions today: the store changed, not the router. The cause was a deleted item (an owner's delete on 2026-12-19, kept deleted), the only source of the facts those questions expected; the scorecard's questions were updated to what the knowledge base still holds (three lose one or two expected facts, two whose only source it was no longer count), giving 69 counted questions and a baseline of 57/69. It is a separate call all the same, so answering and the scorecard cannot change: `answer()` and the router are identical to main. Live check ($0.009): the owner's risk-score idea and a one-line idea read as drafts, a short and a long question as questions. The window reads the conversation again when a later message became its draft, to show it | arch §7.1 | B | T52 | in review | [#104](https://github.com/WorldFishCenter/WDB/pull/104), [#105](https://github.com/WorldFishCenter/WDB/pull/105) |
| T54 | **WDB in Claude** (owner, 2026-12-21): people ask WDB from their own Claude (web, desktop, phone) through a remote MCP connector, so answering there spends no Anthropic credit. `wdb_mcp`, its own Cloud Run service `wdb-mcp` (deployed with the API from `main`), signs people in with Clerk (OAuth, client ID metadata documents, the connector URL as audience) and gives Claude eight read tools over the engines answering uses, in the reader's scope, ideas never evidence, refusals passed on. The `wdb-brain` skill carries GUIDELINES.md and the honesty rules (a test keeps them in step). The web app's **Ask in Claude** shows how to set it up ([WDB_IN_CLAUDE.md](../WDB_IN_CLAUDE.md)); Ask stays. Next: the Claude Team plan; the scorecard through the connector before Ask could be retired. | D11, architecture §7.2 | — | — | done | [#109](https://github.com/WorldFishCenter/WDB/pull/109), [#110](https://github.com/WorldFishCenter/WDB/pull/110) |
| T55 | **Links join the things they name** (live bug, 2026-12-24): a link's quote and relation were right but it joined the wrong things. Extraction named a relation's two things by their position in its own list, and on a long list Claude miscounted: in one item listing about 45 things, 15 of its 18 links between things joined the thing listed just before or two before the right one, found by Claude Desktop through the WDB connector (T54), which showed each link with its quote. A relation now names its things as the list names them, and one naming a thing that is not kept is dropped. Applies to items read from now. Items read before keep their links until read again: `python -m wdb_process.reread` reads chosen ones again, after a dry run that prices them; the full reprocess (§8) is not built. The item it was found on was read again on 2026-12-24 ($0.23): all 29 of its links between things now join what their quotes name. The other 47 items in use were read again the same day ($5.51, estimate $7.77; every link saved first in the private knowledge base): 1,987 links before, 1,989 after; links whose quote names another of the item's things but neither of its own fell from 70 to 31, and those checked are correct (a name written differently, as an author's initials). Reading again made 90 things and left 54 linked by nothing; three new ones duplicate an older thing, two of them under another category, which the Duplicates page cannot merge. Live scorecard 59/69 against 57/69, refusal recall 15/15, no errors, no question worse than the last full run, connection questions 11/13 against 7/13 ($2.48) | arch §5.5–6 | C | T18 | done | [#114](https://github.com/WorldFishCenter/WDB/pull/114) |
| T56 | **Duplicates across categories, and things nothing names** (owner, 2026-12-24): after T55's reading again, two new things duplicate older ones under another category (one entity as a dataset and as a project, another as a topic and as a dataset), and the Duplicates page only paired things of one category, so an item lost its link to the project. (1) The page now also pairs two things of different categories with the same name (case, accents and punctuation aside) that the same readers read; Claude's review sees them like any pair. On the live store it kept one and dropped the other as "a system vs its dataset", rightly: each of those two new things duplicated a different older thing under another name, so the page cannot list them and they were merged by hand (owner's decision). **Keep this one** keeps that thing's category (owner's decision); the merge log holds the other's and undo brings it back. A third duplicate T55 counted, of one category, was already listed. (2) `python -m wdb_process.prune` lists the things no link, set-aside link or merge names (60 on 2026-12-24, T55 counted 54; saved and deleted the same day, leaving 665 things), and `--go` saves them to the private knowledge base, then deletes them, refused while an item is being read (owner's decision). Matching on arrival still matches a name within one category: changing it is a processing rule (full reprocess and scorecard), not done here. No answer changes, no scorecard | arch §6 | C | T51, T55 | done | [#116](https://github.com/WorldFishCenter/WDB/pull/116) |
| T57 | **Wholes and their parts** (owner, 2026-12-24): WDB keeps each thing as one flat record, with no notion of a whole and its parts, so a platform or package of work and what lives within it (country deployments, apps, repositories, datasets) end up merged or misnamed. Seen after T55 (T56): a package of work and its app were one record, its July data was named after it, and a framework and the database it produced shared one name. Three rules flatten: (1) extraction names a thing by "the proper name a project uses for itself ('Peskas', not 'the Peskas platform')", so a part is named after its whole and the names collide; (2) matching on arrival joins by name, so once a part holds the whole's name as an alias, every later mention of the whole lands on the part; (3) the duplicates review (T51) counts distinct components of one country deployment (pipeline and dashboard, repository and project) as one thing, which is why each Peskas country is one record. Links already say "part of", "delivered under" or "produced", but in free text, so answering cannot follow what lies under a whole. **Design** ([architecture §4.4](architecture.md#44-wholes-and-their-parts-t57), the owner's answers of 2026-12-24): *part of* is the one relation between things the code reads: a link from a project to its nearest project whole, at any depth, stated by extraction with its quote or curated by a person (T24). A part is named as itself and the bare name is the whole's. Matching on arrival never makes a part and its whole one thing (a project's alias-only hit goes to Claude), and the duplicates review never lists them (T51's component rule goes). Answering reads a named thing with its parts at every depth (Mode A, Mode B's gate, the opening's sections, the connector), never upward. Two parts of one whole meet through a shared parent and are not connected by it. What a project produced is its own thing with its stated relation, not a part. No new category; no category edited by hand unless the rebuild files a part as a topic. **Rebuild**: reading again in place cannot split a merged thing (it keeps the names it was given), and the full reprocess (§8) is not built, so every thing is made again under the new rules on a copy of the database (`wdb_t57`, rule version 2), which splits T51's merged components; curated links are carried over by their ends' names. The checks and the scorecard run on the copy (connection questions first, plus three new ones on wholes and parts), which must be not worse than T55's run (59/69, refusal recall 15/15, connection questions 11/13); the owner approves the switch. Design approved by the owner the same day. **Built**: as designed, and three fixes the rebuild showed were needed. Many items stating one "part of" filled a whole's 150-link subgraph, so one link per pair goes first. The router let an alias outrank a name, so a question naming a whole was read as about a part holding its name (live, "Peskas Kenya" resolved to its pipeline), and a thing's own name now wins. About one named thing Mode A's reasoner reads up to 450 links, so a whole with 575 links reaches its parts' facts; between several, and in the connector, the cut stays at 150, since more links there drew the reasoner away from the path asked about. **Rebuilt** on a copy, 2026-12-24: Atlas Local, since the cluster allows three search indexes and the live database uses them. 48 items read again (about $6; the Anthropic credit ran out twice and was topped up), no curated link to carry. Things 665 → 688, "part of" links between projects 47 → 194, things connecting two or more items 203 → 208, shared codes, shape links and loops 0, duplicate candidates before review 18 → 14. Each Peskas country deployment, its pipeline and its dashboard are now distinct things, three levels deep. Six aliases on the wrong side of a part and its whole were removed on the copy (owner's decision); one overlap stays on purpose, a pipeline's package name that reads like its portal's name, since removing it would send that package's mentions to the portal. Two projects of one name, a package of work and its monitoring system, were merged on the copy too (owner's decision: one thing), and the three new questions joined the reviewed set (72), the one on two parts of a whole expecting no connection. 88 of the 202 "part of" links are inferred, and answers flag them. **Scorecard** on the copy, judge `claude-opus-5-5`: 56/69 in one full run; after reruns of each question that differed from T55's run, every question scores as at T55 (59/69), refusal recall 15/15, no errors, connection questions 11/13. One blended question passes in 4 of 6 runs at either setting. Three new connection questions on wholes and parts, kept apart in the private knowledge base until the owner reviews them: 3/3. Spent about $14 on scorecard runs. **Switched** on 2026-12-26 with release 1.1.0, on the owner's approval (steps in arch §4.4): live reads `wdb_t57`, and `wdb` is kept for rollback until 2027-01-26 | arch §4.4, §8 | C | T56 | done | [#117](https://github.com/WorldFishCenter/WDB/pull/117) |
| T58 | **Each person's own Claude API key** (owner, 2026-12-25): WDB called Claude on one fixed key, the owner's, for everyone. Now WDB holds none: each person adds their own in the web app (account menu, **Claude API key**), as Anthropic advises for web apps (the key stays on the back end, never in the browser). The API checks it with Anthropic (listing one model, free), seals it with AES-GCM under `WDB_KEY_SECRET` bound to its owner, keeps it in Atlas `claude_keys` and shows only its last four characters. A question or consultation runs on the asker's key, an item is read on its owner's (whoever moved it: an admin's new version, the weekly check, a re-queue), the duplicates review on the admin's. Without a key, asking and adding say where to add one; an item whose owner has none fails saying so; a key Claude refuses (wrong, or out of credit) is named as the reason. Voyage stays WDB's. **Before release**: the secret is added by hand, and WDB's own Claude key comes off the API only once the release is deployed, since the code it replaces needs it ([RUNNING.md → Deploy](../RUNNING.md#deploy)); then everyone, the owner included, adds a key once | arch §4.2, §5, §7 | A | — | done | [#120](https://github.com/WorldFishCenter/WDB/pull/120) |
| T59 | **One read of an item's page** (architecture review, 2026-12-25): the web app's item page and the Claude connector's **Open an item** read an item the same way (`wdb_store.page`): who may open it is decided once, at the item, and its links and the things they name follow it; the connector no longer imports the web API's item code. Who sees an item's merge log was decided three ways (the API sent it to the owner and admins, the page showed it to an admin only at review, and only an admin undoes a merge); now the gate decides it: an admin, in any state, so a wrong merge found after approval is undone from the item's page. No answer changes, no scorecard | arch §6 | C | T35 | done | [#121](https://github.com/WorldFishCenter/WDB/pull/121) |
| T60 | **One evidence module per mode** (architecture review, 2026-12-25): Mode A's and Mode B's evidence was wired twice, in answering and again in the Claude connector, and each caller had to leave ideas out itself; the two copies already differed in their link cut and in how they named what two things meet through. Now each mode has one (`connections.evidence`, `passages.evidence`) that leaves every idea out, reads the links or passages and runs the mode's gate, and both read it. The reasoner still reads up to 450 links about one thing and the connector 150; what two things meet through names each name once. Claude is sent the same prompts. The replay scorecard gives the same results on this branch and its base (72 questions), but offline the router routes nothing, so it does not reach the modes. No live scorecard: it merges on the offline tests, as Claude is sent the same prompts (owner's decision) | arch §7 | B | T36, T54 | done | [#122](https://github.com/WorldFishCenter/WDB/pull/122) |
| T61 | **A person's connections and grains under one set of rules** (architecture review, 2026-12-25): the rules for a connection a person adds (a relation and a note, two different things, the format-blind rule, "part of" only from a part project to its whole) and for a dataset's grain sat in the web API's handlers; they now sit with the format-blind rule (`extract.curated_link`, `extract.dataset_grain`), so any future caller keeps them. Whether a file's upload is waiting is the gate's to say, like every other permission, and the ten admin-only actions share one check. The review kept two of its candidates as they are, with the reasons in arch §10 (Kept). No answer changes, no scorecard | arch §6, §10 | C | T24, T25 | done | [#123](https://github.com/WorldFishCenter/WDB/pull/123) |
| T62 | **WDB's rules come with the connector** (owner, 2026-12-26): people downloaded the `wdb-brain` skill and uploaded it in Claude by hand, and an uploaded copy fell behind when the skill changed. Claude now loads skills from a connector (MCP's Skills extension, protocol 2026-07-28; generally available in Claude since 2026-12-18), so the connector serves the skill as `skill://wdb-brain/SKILL.md` (`mcp[skills]`), the same file the tests check, and whoever adds the connector gets it with each deploy. On Team and Enterprise an Owner turns on Skills over MCP once (on by default from 2027-01-21); the Free plan does not load skills from a connector, so the download stays as the fallback. No answer changes, no scorecard | arch §7.2 | C | T54 | done | [#126](https://github.com/WorldFishCenter/WDB/pull/126) |
| T63 | **Proposals written in Claude** (owner, 2026-12-26): in Claude, consulting on a colleague's draft was one short section of the `wdb-brain` skill, and most proposals start with no draft at all, only what a funder publishes about a grant (every call with its own aims, rules and structure; there is no standard template). A second skill the connector serves, `wdb-proposal`, starts either way. From a call: a brief of what binds the proposal (what it funds, eligibility, money and time, criteria and weights, the required sections and limits, the deadline), where WorldFish's work fits each priority (matching points: the call's terms put in WDB's, then links followed one or two steps across initiatives) and what the funder paid for before, useful outside sources labelled (stated only once read, else a lead to check), two to four angles for the colleague to choose from, inventive in how cited pieces combine, an outline in the call's own structure (built from its criteria when it sets none), then the proposal written together section by section, a reviewer's score on the call's criteria, every plan the colleague's or marked to confirm, a past partner never presented as a committed one. From a draft, it goes through it as Consult's opening does (§7.1): what it is and its sections, one question for each section WDB could add to, the additions section by section with advice and the sections WDB adds nothing to, a peer reviewer's reading of its logic (evidence against it, asked for as well as evidence for it; work already done; objectives without a method, data or a measurable result; claims WDB holds differently), only where there is a real weak point, then cited text for the document (a previous-work paragraph, say) with a marked gap where WDB holds nothing, checked against the honesty rules before it is handed over. What the two skills share they say word for word (a test); `wdb-brain` keeps questions, and advice without a draft. Ask does not change; the scorecard does not run through the connector yet | arch §7.2 | C | T62 | done | [#127](https://github.com/WorldFishCenter/WDB/pull/127) |
| T64 | **A proposal is never evidence of work done** (owner, 2026-12-26): an item of type "proposal" (a funding or project proposal, a concept note) was a document, so answering could cite what it planned as work WorldFish did. It is now of kind `idea` (`kind_of`): never evidence, listed with colleagues' ideas, and consultable, so a past proposal can be added to WDB and built on. The knowledge base held none, so no answer changes and no scorecard | arch §4.2 | C | — | done | [#128](https://github.com/WorldFishCenter/WDB/pull/128) |
| T65 | **What proposals say, usable and marked** (owner, 2026-12-26): about 77 past funding proposals are being added, and their plans and track-record claims are worth reusing, but as ideas (T64) they never reach an answer, and in Claude an idea opened by id showed only its summary and links. In the Claude connector (read-only, no model calls), **Search the documents** now also returns, in a list of its own, the best passages of the ideas and proposals in the reader's scope (`passages.search`, Mode B's floor), each with its title, authors, date and link and marked "proposed or claimed, not checked", with or without a refusal; the evidence list and its refusals are as before. **Open an item** gives an idea's or proposal's text, cut to fit and saying so, so a past proposal can be reused. Both skills give what proposals say in a part of its own, "Proposals say (not checked)", never as a fact or in a refusal's place, and `wdb-proposal` opens earlier proposals and marks a claim only a proposal makes as not checked in drafted text. Ask's answers do not change, so no scorecard. Ideas are kept from the store's 30 best passages of all items: once documents crowd them out, the passages' search indexes need a kind filter (T66) | arch §7, §7.2 | C | T64 | done | [#131](https://github.com/WorldFishCenter/WDB/pull/131) |
| T66 | **Proposals never take documents' places in search** (owner, 2026-12-26): passage search took the 30 best passages over all items and only then dropped ideas (for Ask and the connector's evidence) or kept them (for the connector's proposals), since the passages' search indexes filtered on scope alone. With about 77 proposals coming, most of WDB, they would take most of the 30 places and leave fewer document passages for Ask's Mode B and the connector. Now each passage carries its item's kind (stamped with its owner and visibility; a change of the item's kind reaches its passages in the same transaction, `Store.update_item`), both passage search indexes filter on it, and evidence (every kind but idea) and the proposals (ideas only) are two searches, each with its own 30 candidates. The cluster allows three search indexes, so the two are updated in place (`ensure_search_indexes`), and `wait_for_search` now waits until each serves its new definition, since Atlas keeps serving the old one while it rebuilds. Done on live on 2026-12-26: the indexes rebuilt in about a minute and the 706 passages of 50 items were given their item's kind (`stamp_passage_kinds`, no re-embedding); run it again after the deploy for passages stored in between. The live store held no ideas or proposals then, so evidence did not change. No scorecard (owner's decision; a run was stopped partway, before judging) | arch §4.2, §7, §7.2 | C | T65 | done | [#132](https://github.com/WorldFishCenter/WDB/pull/132) |
| T67 | **Your own ideas beside your draft** (owner, 2026-12-26): the ideas and proposals listed beside a draft (`related_ideas`, in a consultation and in the connector's `wdb_check_draft_context`) left out every idea the reader had added, so a person never saw their own ideas or proposals there. Now every idea in scope on the same things is listed, the reader's own marked, in one ranking: each shared thing counts 1/log(1 + n), n the items naming it (Adamic-Adar), so one person's many proposals on a common thing such as Peskas (about 77 are coming) push no one out, as "all of yours first, others up to ten" would have. None is cut (five before, a number with no reason behind it): ten at a time with the total, **Show more** in the window and `ideas_offset` in the connector, with only the draft consulted about left out; and each is credited to its authors when it has any (a proposal written by several people), else to who added it, as an item's label already was. The list is headed "Ideas and proposals on the same things". `MAX_HUB` (no initiative reached through an item about more than five) stays a cut-off: a weight only reorders, and that section must refuse, not list an overview's projects. Ideas stay out of the evidence and `answer()` is unchanged, so no answer changes and no scorecard | arch §7.1 | C | T52, T64 | done | [#130](https://github.com/WorldFishCenter/WDB/pull/130) |
| T68 | **What proposals say, in WDB's own answers** (owner, 2026-12-27): since T65 Claude gives what past proposals say apart, marked not checked, but Ask and Consult showed nothing of them: as ideas they never reach an answer. Now an answer from passages (Mode B) and a consultation reply have a part of their own, **Proposals say (not checked)**: the best passages of the ideas and proposals in the reader's scope, from the proposals search (`passages.proposals`, which the connector now reads too: ideas only, 30 candidates of their own, Mode B's floor, at most 8), each quoted with its item's title, authors and date, and no model call, beside a refusal too, whose note then says "WDB has no checked answer to this. These are plans or claims from past proposals, not checked" (owner, 2026-12-27, from an example of how it reads). A reply gathers them from its asks, each passage once at its best score, at most 8; the item consulted about is never among them. The contract gains `Proposed` and `proposals` on `Answer` (merged, so `RouterAnswer` has it) and on `Reply`, in the wire form; the window shows them under the answer or the reply, in the ideas' working voice, never numbered as sources, and Copy, Markdown and Word give them after the answer or the reply, quoted, never as sources (`wdb_api.export`). The cited answer, its gate and what Claude reads are as before, and the scorecard's judge grades the cited answer alone (`render` leaves them out). **Scorecard** (live, judge `claude-opus-5-5`, 72 questions, the store now holding 15 proposals): 59/72 in one full run; the three questions worse than their last run (one connection, one number, one blended question, none reading proposals, each flipping in earlier runs) pass when run again, so 62/72, as the last recorded run (T57: 59/69, and 3/3 on its three new questions), refusal recall 15/15, no errors ($3.08). Proposals came back for 5 of the 29 questions that read passages, one a must-refuse question whose refusal stands with them beside it | arch §7, §7.1, §7.2 | C | T66 | in review | [#133](https://github.com/WorldFishCenter/WDB/pull/133) |
| T69 | **A merged table cell in a Word file is read once** (owner, 2026-12-27): python-docx gives a merged cell once for each column and row it spans, so its text came back many times: one call for proposals read as 11,088 words, and it holds 520. Each cell is now read once, where the merge starts (`read._docx`); this applies to items and to consult drafts. Of the 13 Word items in use, 3 read differently (4–10% fewer words, 1–2 fewer passages each). They needed reading again from the text up, and `reread` redid only things and links, from the stored text, so it gains `--text`: the file is read and its passages cut again before its things and links, while the title and summary stay (tables are skipped). The three were read again on 2026-12-27 ($0.37, estimate $0.52; every link saved first in the private knowledge base): 150 links before, 141 after; after that, every Word item in use reads as the fixed reader reads it. The scorecard was not run (owner) | arch §5 | C | — | in review | [#134](https://github.com/WorldFishCenter/WDB/pull/134) |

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
| The knowledge base is gitignored since PR #23 and is **not backed up anywhere** — it exists only on one laptop. Docs that say approved notes are "written to git" are stale. | [.gitignore:35](https://github.com/WorldFishCenter/WDB/blob/78a4b21/.gitignore#L35), [wdb_ingest/service.py:232](https://github.com/WorldFishCenter/WDB/blob/78a4b21/wdb_ingest/service.py#L232) | Everything |
| No login: the role comes from a header anyone can set (`X-WDB-Role`). | [wdb_ingest/app.py:24](https://github.com/WorldFishCenter/WDB/blob/78a4b21/wdb_ingest/app.py#L24) | R2, R3 |
| The build only runs by hand in a Claude Code session, because the two guards are injected by that session, not by code. | [wdb_ingest/README.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/wdb_ingest/README.md) "The build" | R1, R2 |
| The web drafter writes a scaffold only (no LLM); the real curator runs only via `/curate`. | [wdb_ingest/drafting.py](https://github.com/WorldFishCenter/WDB/blob/78a4b21/wdb_ingest/drafting.py) | R1 |
| One initiative per file, encoded in the folder and **required at upload**; initiative lists hard-coded in two places that disagree. | [wdb_paths.py:31](https://github.com/WorldFishCenter/WDB/blob/78a4b21/wdb_paths.py#L31), [mode_a/extract.py:36](https://github.com/WorldFishCenter/WDB/blob/78a4b21/mode_a/extract.py#L36), [wdb_ingest/models.py:74](https://github.com/WorldFishCenter/WDB/blob/78a4b21/wdb_ingest/models.py#L74), [AddFile.tsx](https://github.com/WorldFishCenter/WDB/blob/78a4b21/read-ui/components/ingestion/AddFile.tsx) | R4, R5, R6 |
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
- `wdb-kb` — every original, one object per item: `items/<item_id>/<file name>`, plus a Parquet
  copy of each table. The path carries no visibility or topic; who may read a file is decided in
  Atlas (D6). Revised 2026-12-15 (§9.9): the `org/` / `users/` split and `builds/` are dropped —
  visibility lives on the item, and a reprocess is a rule version in Atlas
  ([architecture §4.1](architecture.md#41-files-gcs-bucket-wdb-kb)).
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
- An initiative is a `project` thing (D10), with its names and aliases. There is no separate list:
  `KNOWN_INITIATIVES`, Mode A's `INITIATIVES`/`_ALIASES`, Mode B's folder-name match and Mode C's
  folder tokens went at the switch-over (T21). Today's overview notes are loaded as items (T19).
- Storage is flat (D1). Companion notes are not a format any more: an item's description lives on
  its record ([architecture §4.2](architecture.md#42-atlas-collections)).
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
  (D10), and the passages with their vectors (Atlas Vector Search, filtered by owner/visibility in
  the same query) — from the start, not Phase 3 (§9.9).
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
   version) under a new **rule version**, next to the current one. **Automatic checks** block it
   if any fails: no shape-based links; no two things with the same standard code or name; change
   in thing/link counts within a threshold; the scorecard not worse. An admin reads the report
   (added, removed, merged; check results) and clicks **Publish**, which makes the new rule
   version current. **Rollback** = switch back. One reprocess at a time (a lock).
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

### D7. The system describes each item — *Revised 2026-12-15 (§9.9)*

- **Tables:** the enricher's deterministic profiling (types, value domains), kept as code inside
  processing.
- **Every item:** one Claude call — the file itself as input (Claude reads PDFs natively), kind,
  title, summary, authors, date, language and column meanings as structured output, stored on the
  item. The contributor reviews and edits it in the app. No companion note file, no curator agent
  ([architecture §5](architecture.md#5-adding-an-item)).

### D8. Hosting — *Recommended*

- API (FastAPI) and the build job on **Cloud Run** in GCP project `worldfish-ai-services`, next to
  the `wdb-kb` bucket (T23; first planned for the Peskas project); secrets in Secret Manager. Embeddings and reranking are API calls, so no models are loaded on the server;
  processing is triggered through Cloud Tasks (§9.9).
- UI (Next.js, upgraded 14 → 16) on **Vercel**, like the Peskas portals.
- Claude through the **Anthropic API** (owner's answer).

### D9. Models — *Recommended*

The new system starts on `claude-opus-5-5` (cheaper than today's `claude-opus-4-8`: $4/$20 vs
$5/$25 per million tokens); `claude-sonnet-5-5` only where the scorecard shows no loss. Exact ids,
one per job, in Atlas `settings` instead of three files; every link records the model that made it.
A later bump goes through a full reprocess (D5). The old code's pins went with it at T21.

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
today's 33; no shape-based links; the scorecard (T03) not worse, Mode A questions better. No
`graph.json` is written for the old modes: the answer modes move to the new store in T20 (§9.9).

Folds in [intelligence-review.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/docs/intelligence-review.md) Q5. CLAUDE.md's graphify build
rules went with the old code at T21.

### D11. Answering in Claude through a connector, beside Ask — *Decided 2026-12-21 (owner)*

**Why.** Claude's own apps already do what WDB would otherwise build (documents, slides, analysis,
other connectors), and a question asked in Claude runs on the person's Claude plan, not WDB's API key.
WDB only serves the evidence.

**What.** A separate read-only service, so the API is not changed for it; no model call from it; the
reader is the Clerk account behind the token; the same scope filter, refusals and idea rule as Ask
(architecture §7.2).

**Not now.** The Claude Team plan: until then colleagues use their own Claude accounts. Retiring Ask:
it needs the scorecard run through the connector to be not worse than the last run (CLAUDE.md) and a
decision on people without a Claude seat. Write tools.

**Kept.** Ask, consulting and the rest of the web app; Voyage for search; the API key for adding items
and the weekly check of links (each person's own since T58).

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
| Delete items (T44) | Own | Any; restore, erase for good |
| Manage things (merge, split, rename, add names; initiatives are `project` things) | Propose | ✅ |
| Invite users, change roles | — | ✅ |
| See others' private items | — | ✅ (labelled) |

`gate.apply()` stays the only thing that moves an item, through the states in
[architecture §6](architecture.md#6-review-visibility-and-roles) (`processing → private → pending →
org`, plus `returned`, `failed`, `retired`, `deleted`); "curator" and "maintainer" merge into **admin**. The
build states `QUEUED`/`BUILT` went at T21.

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

### Phase 1 — Foundation: login, database, cloud (done)

- Clerk login, invitation-only with an email code, roles checked server-side (T05); Next.js 16
  (T04); the workflow and its history on Atlas (T10); the knowledge base backed up to GCS (T01);
  the scorecard and its baseline (T03).

### Phase 2 — The new core, built clean (R1, R2, R6)

The system of [architecture.md](architecture.md), built next to today's code and switched in one
step (§9.9). Tasks T15–T23.

- Store: items, passages, things, links, rule versions; the item states; one scope filter; files
  in GCS (T15).
- Processing: read and describe (T16), passages and search (T17), things and links with matching
  on arrival (T18).
- Load today's originals through it (T19); answering on the new store (T20).
- Remove the old system in one PR (T21): graphify, `graph.json`, Chroma and local models,
  companion notes, the curator and enricher agents, the folder model, the build states.
- Add and review in the web app (T22): files, links, notes and ideas; private by default; the
  admin queue with the links found. Deploy (T23).
- **Check:** the scorecard is not worse than the baseline and the D10 connection checks pass
  (before T20 merges). Then: an invited user signs in at the deployed URL, uploads a PDF, an admin
  approves it and its links, and a question cites it — without any terminal.

Later in this phase: the full reprocess job with its report, publish and rollback (D5); admin pages
for reprocesses, initiatives and users; edit, supersede and retire organisation items.

### Phase 3 — Two brains (R5, and the base for R4)

Private items, their passages and links already exist in the core (Phase 2). This phase
makes them usable:

- Notes and ideas written in the app (D2), private by default, shareable like any item.
- A **Related** panel on every item: shared things plus similarity (D10).
- Ask gets a scope switch: Organisation / Mine / Both. Answers label each citation's origin ("your
  file" vs "WorldFish knowledge base").
- "Share with the organisation" on any private item → the normal approval flow.
- **Check:** leak tests on all three modes (user A's private file never appears for user B, in any
  scope); a private PDF answers its owner's question; an admin sees it labelled as private.

### Phase 4 — Workspaces: think and write with the brain (R4)

Consulting (T31, [architecture §7.1](architecture.md#71-consulting-t31)) comes first and delivers
the grounded chat: a person talks with the knowledge base about their own document, every fact
cited, WDB's own advice marked, drafts on request with checkable references. What stays here:

- A workspace = a named private project (e.g. "Grant proposal: nutrition SSF Kenya") holding files,
  notes, its consultations and drafts.
- A document editor (BlockNote or Tiptap — pick after a one-day prototype) with actions such as
  "find evidence in the knowledge base", "what supports or contradicts this idea", "which
  initiatives connect to this", "draft this section from my notes", each running a consultation
  turn. Every factual statement the AI adds about WorldFish work carries a citation; text without
  one is WDB's advice and marked as such (the contract's `Advice`, from T31).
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

From [intelligence-review.md](https://github.com/WorldFishCenter/WDB/blob/78a4b21/docs/intelligence-review.md): the architecture stays, the parts inside
it get better, and a scorecard measures every change.

- **Done:** Q1 scorecard (T03).
- **Built into the new core (Phase 2, §9.9):** Q2 passage search (T17), Q3 checkable citations
  and Q4 the router (T20), Q5 the extraction (T18), Q6 a layout parser only if table-heavy PDFs
  score badly (T16). Still to place: Q7 verified queries for Mode C. The scorecard becomes one of
  the full reprocess's automatic checks.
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

### Cheaper Claude calls — 2026-12-19 (T45)

One full live run (`--live --model numbers=claude-sonnet-5-5`, $2.29), then the questions it lost
rerun with every model at its default ($0.30). Baseline: T39's accepted run (59/72, $3.40). Both runs
kept refusal recall 15/15, traps 0/38 and no errors. The questions that differed: three numbers questions worse on Sonnet, all three right again
on Opus with caching; passages questions moving both ways, as between earlier runs on the same models;
one blended question that lost its expected source when that item was deleted that morning (T44),
so it fails on any model until the scorecard's sources are updated.

| Change | Measured in the run | Saving | Quality | Kept |
|---|---|---|---|---|
| Cache the fixed instructions | route read 63K tokens from the cache (0.9K written), passages 31K, connections 33K; numbers already cached | route $0.36 → $0.12 a run; answering ~$0.033 → ~$0.027 a question (−17%) | no question lost | **yes** |
| Judge in one Message Batch | 55 answers judged in one batch | judge $1.06 → $0.47 a run | same judge model and prompt | **yes** |
| Numbers on `claude-sonnet-5-5` | $0.34 → $0.22 a run | ~$0.002 a question | C exact 17/23 against 19/23 | no |

The cache saves only when calls come within five minutes of each other: a scorecard, a reprocess,
or a busy day. A question asked on its own pays 25% more on its ~900 cached tokens (about $0.001).

Not changed:
- **describe/extract/match on Sonnet.** The store holds 37 items whose prompts total about 590K
  characters (≈170K tokens); describe and extract each read the whole item, so a full reprocess reads
  ≈490K input tokens (≈$2 on Opus) plus thinking and output, which no run has measured: about
  $6–12 on Opus by the T28 and first-load costs, $3–6.5 on Sonnet, and half of either in a Batch.
  Sonnet would save ≈$0.08–0.15 per added item; switching needs a full reprocess and the scorecard
  (§8). Processing is now in the cost log, so the next items added give the real figure.
- **Batch for reprocess and backfills.** No reprocess job or backfill script exists yet; §8 already
  sends the full reprocess through the Batch API. A person's own add stays live.
- **An answer cache.** It would have to be keyed by question, store version and the reader's scope;
  the store changes with every add, approval and delete, exact repeats are rare, and a question
  costs ~$0.027. Not worth it now.

### Cheaper answering models — 2026-12-18 (T39)

`uv run --env-file .env python -m scorecard --live --model <job>=<model>` over the 72 questions, one
job changed at a time and the winners kept; judge `claude-opus-5-5`. The baseline is T37's full
run on `claude-opus-5-5` (59/72 after its reruns). Cost per question is answering only (the judge
is the scorecard's own cost). The connections run was made in two parts (the API credit ran out
after 8 questions) and merged.

| Job | Model tried | Correct | Refusal recall | Traps | Errors | Answering cost per question | Kept |
|---|---|---|---|---|---|---|---|
| — | all `claude-opus-5-5` (T37) | 57/72 (59 after reruns) | 15/15 | 0/38 | 0 | ~$0.039 | — |
| route | `claude-haiku-5-5` | 56/72 | 13/15 | 0/38 | 0 | — | no: two must-refuse questions answered |
| connections | `claude-sonnet-5-5` | 59/72 | 15/15 | 0/38 | 0 | ~$0.033 | **yes** |
| passages (+ connections) | `claude-sonnet-5-5` | 53/72 | 15/15 | 0/38 | 0 | — | no: five passages questions worse |

Share of answering cost on Opus: connections ~40%, passages ~35%, route ~13%, numbers ~12%.
Connections on Sonnet costs ~45% less than on Opus (it thinks more at its default effort). Passages
asks for `medium` effort, which Sonnet calibrates lower than Opus; Sonnet at `high` is untried.
Still open: connections on Haiku (~$0.025 a question if it held).

### Scorecard on the new store — 2026-12-16 (T20)

`uv run --env-file .env python -m scorecard --live --budget 15` over the same 72 questions,
answered by `wdb_answer` on the `wdb` database: routing and all three modes on `claude-opus-5-5`,
judge `claude-opus-5-5`; $3.78 (input and output tokens; the few cached reads are not counted).
The questions' folder-path sources are mapped to the items they were loaded as. Passes the gate
([arch §11](architecture.md#11-quality-and-tests)): 52/72 correct against 34/70, refusal recall
15/15 against 6/15, no errors. The passage floor (rerank-2.5 score 0.66) sits between the highest
must-refuse question (0.64) and the lowest passage question (0.69) on these same questions, so it
is tuned on the test set.

| Group | n | Errors | Correct | Routing | Outcome | Facts stated | Traps claimed | Source recall | Refusal precision | Refusal recall | A cite-check | C exact |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A graph | 13 | 0 | 6/13 | 9/13 | 10/13 | 36/43 | 0/11 | 0.90 | 0/1 | — | 11/12 | — |
| B passages | 16 | 0 | 13/16 | 9/16 | 15/16 | 46/53 | 0/1 | 0.91 | 0/1 | — | 4/5 | — |
| C numbers | 18 | 0 | 12/18 | 14/18 | 17/18 | 26/34 | 0/6 | 0.89 | 0/1 | — | — | 12/18 |
| X blended | 5 | 0 | 5/5 | 4/5 | 5/5 | 10/10 | 0/1 | 1.00 | — | — | 3/3 | 3/3 |
| R must refuse | 15 | 0 | 11/15 | 9/15 | 14/15 | 0/3 | 0/17 | 0.00 | 14/15 | 14/14 | 0/3 | — |
| L non-English | 5 | 0 | 5/5 | 5/5 | 5/5 | 5/5 | 0/2 | 0.88 | 1/1 | 1/1 | 1/1 | 2/2 |
| **All** | 72 | 0 | **52/72** | 50/72 | 66/72 | 123/148 | 0/38 | 0.86 | 15/19 | 15/15 | 19/24 | 17/23 |
| *expects A* | 18 | 0 | 10/18 | 14/18 | 14/18 | 42/49 | 0/16 | 0.92 | 1/3 | 1/1 | 14/17 | 1/1 |
| *expects B* | 32 | 0 | 27/32 | 20/32 | 31/32 | 59/69 | 0/12 | 0.77 | 9/10 | 9/9 | 8/11 | 2/2 |
| *expects C* | 30 | 0 | 22/30 | 23/30 | 29/30 | 37/47 | 0/14 | 0.92 | 6/7 | 6/6 | 2/2 | 17/23 |

Group A is the one that fell (11/13 to 6/13): the question is now answered from the links T18
extracted rather than from the curated graph. Mode C writes one DuckDB query itself (decision
taken in T20: the `Resolution` resolver's vetted band needs grain lines the items do not carry),
behind the resolver proof's grain and derived-metric guards.

**Follow-up, same day.** Group A's fall had three causes. (1) The quote check that keeps an
extracted thing read Markdown's `**` as words, so the Peskas timeline lost its central thing and
the 23 relations naming it ("led by", "formerly PeskAAS", "originated in"); the check now ignores
Markdown emphasis, and the two affected items were re-linked on `wdb` (24 more links; connection
checks still pass). (2) A reasoned "not connected" was surfaced as an answer or a refusal; with no
direct link between the named things it is now a verified negative naming what they meet through.
(3) Extraction gaps the answering cannot fill (a missing inferred link, a dataset not linked to
its producer). Re-run on the 18 questions expecting A: 14/18 correct (was 10/18), group A 10/13
(was 6/13), no question worse ($1.64). The full 72 again: 56/72 correct (was 52/72), refusal
recall 14/15, traps 0/38, no errors ($4.07); one must-refuse question was routed to connections
this time and answered "not recorded" instead of refusing.

### Passage search bake-off — 2026-12-16 (T17)

`python -m wdb_process.bakeoff` (in commit `24cb472`; removed after the choice) ran the knowledge base's 26 originals and overview notes through
read, describe (`claude-opus-5-5`) and passages into Atlas Local, then searched the scorecard's
reviewed B questions (16, English) and L questions with sources (4, reported only: users ask in
English). Each passage is about 1,500 characters, embedded under its item's title and summary;
hybrid is keyword + vector search fused by reciprocal rank, 30 candidates; rerankers reorder those
30. Recall@k: share of a question's expected source files among the items of the top k passages;
MRR: 1/rank of the first passage from an expected file. Google was dropped (2,048-token input
limit; no access to enable its APIs on the GCP project).

| Embedder | Search | B recall@5 | B recall@10 | B MRR | L recall@10 |
|---|---|---|---|---|---|
| voyage-4-large | keyword only | 0.81 | 0.97 | 0.65 | 0.62 |
| voyage-4-large | vector only | 0.94 | 0.97 | 1.00 | 0.62 |
| voyage-4-large | hybrid | 0.94 | 0.97 | 0.97 | 0.75 |
| **voyage-4-large** | **hybrid + rerank-2.5** | **0.97** | **0.97** | **0.93** | **0.75** |
| voyage-4-large | hybrid + rerank-v4.0-pro (Cohere) | 0.91 | 0.91 | 0.84 | 0.62 |
| embed-v4.0 (Cohere) | vector only | 0.91 | 0.91 | 0.91 | 1.00 |
| embed-v4.0 (Cohere) | hybrid | 0.94 | 0.97 | 0.86 | 0.75 |
| embed-v4.0 (Cohere) | hybrid + rerank-2.5 | 0.97 | 0.97 | 0.93 | 1.00 |
| embed-v4.0 (Cohere) | hybrid + rerank-v4.0-pro (Cohere) | 0.91 | 0.91 | 0.84 | 1.00 |

**Chosen: `voyage-4-large` + `rerank-2.5`.** With 16 questions one miss is 0.06, so the
reranked rows of both embedders tie on B; Voyage leads before reranking (MRR 0.97 against 0.86),
`rerank-2.5` beats Cohere's reranker on B, and one provider means one key. The reranker barely
moves recall here but is kept: its score is what T20 calibrates Mode B's refusal floor on. The
missed 0.03 is one source of a two-source question whose PDF yields little text (mostly images).
Cost: describing the 26 files (about $3 on the Anthropic API); embedding and reranking were
inside Voyage's free allowance and Cohere's trial.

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
| Admins can read private proposals — users may not expect it. | Shown on every private item and at sign-up. A proposal brought to a consultation (T31) is not an item: the app gives no admin a way into it, and the UI says it is kept until its owner deletes it. |
| Consulting and drafting erode "never invents". | Uncited text is `Advice`, marked in the UI; a claim needs a citation whose quote its mode checked; refusals are shown under every reply (T31). |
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
9. **Clean rebuild, no bridges.** Today's graph, folder layout, companion notes and build step are
   the prototype, not the source of truth; the original files are. The new system
   ([architecture.md](architecture.md)) is built next to the old one, loaded from the originals,
   switched over when the scorecard is not worse, and the old parts are deleted in one PR. Nothing
   is written to keep the old modes working (T06's bridge work stays unmerged).

Added 2026-12-17 (T31, [architecture §7.1](architecture.md#71-consulting-t31)):

10. **Consulting is the core feature.** A person talks with the knowledge base about their own
    document over several turns. The document stays in the conversation only; facts come only from
    the knowledge base, cited; WDB's advice is marked; it drafts text on request with checkable
    citations; it replaces T27's fixed idea check.
11. **Conversations are private to their owner, admins included,** and kept until the owner
    deletes them. Encryption beyond the database's own is not added; the UI says who can see a
    conversation.
12. **The person's own document is never cited.** What a reply says about it is advice.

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
