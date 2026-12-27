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
  Web app (Next.js, Vercel)  — Ask (one conversation window) · Add · My items · Review (admin) · Item pages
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
the **Anthropic API** does the reading and answering, on each person's own key (§5, T58). DuckDB runs
inside the API to compute numbers from tables.

---

## 4. The data

### 4.1 Files (GCS, bucket `wdb-kb`)

- `items/<item_id>/<original file name>` — the original, as uploaded. Never changed. A new version
  of it (T50, §6) is stored beside it as `<name>.<first 12 hex digits of its hash>.<extension>`.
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
| `type`, `type_by` | What the item is, as readers see it (T29): `scientific paper`, `report`, `proposal`, `presentation`, `protocol or manual`, `dataset`, `code repository`, `application or website`, `project`, `note`, `idea` or `other`; who chose it, empty while it is describe's. Whoever may edit the item changes it. |
| `kind` | Internal, never shown: written from `type` (`kind_of`): `dataset`, `note` and `idea` are their own kind, a `proposal` is an `idea` (what it plans is not work done), anything else is `document`. Processing and answering go by it (a dataset feeds numbers, an idea is never evidence). |
| `title`, `summary`, `authors`, `date`, `language` | Drafted by the system (§5), editable at review. |
| `owner`, `state`, `visibility` | Who added it; where it is in its life (§6); `private`, `org`, or `hidden` while processing, failed, retired or deleted (set from the state by `gate.apply()`). |
| `file` / `text` / `url` | The GCS path of the original, the text of a note or idea, or the source link. |
| `content_hash` | Catches duplicates at upload; keys the processing cache. |
| `source_date`, `received`, `as_of` | The content's own date as its source gives it (GitHub's last push, a page's Last-Modified), and when WDB received this version. `as_of` (computed, `Item.as_of`) is the source's date if known, else the date the item states, else when WDB read it: shown on the item page and with every citation (T50). |
| `etag`, `refresh` | A link's ETag, so the weekly check asks it cheaply; the last check: when, and unchanged, changed or failed with why (T50). |
| `versions` | The earlier content this item held (file or text, hash, source date, when received and replaced), oldest first. Kept for history; never read for answers. |
| `table` | Datasets only: each column's type, meaning and value domain (what `_dict.md` holds today). |
| `grain`, `grain_by` | Datasets only: what one row records, as a subject ("one catch item of a trip"), never a shape; who confirmed it, empty while it is the system's draft (T25). |
| `supersedes` | The item this one replaces, if any. Answers prefer the newer one. |
| `history` | Every state change: time, who, note. This is the audit log. |
| `steps` | How each processing step last ran: content hash, rule version, model. A step whose record matches the current ones does not run again. |

**`passages`** — the searchable pieces of an item's text: item id, text, location (page,
section), embedding, and a copy of the item's `owner`, `visibility` and `kind` so search can filter
in the same query: by scope, and ideas apart from every other item before its candidates are picked
(T66). A change of the item's kind reaches its passages in the same transaction (`Store.update_item`).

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
| `basis` | `extracted` (stated), `inferred` (concluded), or `curated` (added by a person on the item page, T24). |
| `note`, `author`, `author_name`, `at` | A curated link's why, who added it and when. |
| `model`, `rule_version`, `visibility` | How it was made; who may see it (copied from its item). |

**`conversations`** — a person's conversations (§7.1): owner, title, the draft's text and name if
they brought one, and the turns (message, the answer or the questions asked of the knowledge base,
the reply, the draft brought with it, and the owner's rating of it, T47), whether it is pinned.
Read only by its owner, but for the turns they rated (§7.1); never evidence, outside every scope.

**`claude_keys`** — each person's own Claude API key (T58), one per Clerk user id: sealed with
AES-GCM under `WDB_KEY_SECRET` and bound to its owner's id, its last four characters, and when it was
added. Only the API unseals one, to call Claude for its owner; it is never sent back to the browser,
and it is outside every scope and the store's version, as a conversation is.

**`settings`** — the current rule version, model ids per job, the reprocess history, and the store's
version: every write but a conversation's moves it, so the API reuses what it read until then.

Passages, things and links all carry `rule_version`; every query reads the current one. That one
field is what makes a full reprocess safe to preview and roll back (§8).

### 4.3 How items connect

Two layers, as decided in [D10](platform-roadmap.md#d10-wdbs-own-extraction-and-matching-on-atlas-graphify-retired--decided-2026-12-15):

- **Shared things** — explainable: two items are connected because both are about Nile tilapia in
  Kenya. Stored as links, with quotes.
- **Similarity** — "related items", from the closeness of their summaries' embeddings. Computed
  when shown, never stored as a fact. It covers notes and ideas that name nothing specific.

Both follow the **format-blind rule**: connect on content, never on file shape or format.

### 4.4 Wholes and their parts (T57)

**Designed 2026-12-24 from the owner's answers, approved the same day; built, rebuilt on a copy and
scored the same day (results in the [T57 row](platform-roadmap.md#status)); switched 2026-12-26 with release 1.1.0.** A platform or package of work and what
lives within it (a country deployment, an app, a portal, a pipeline, a repository) were each a flat
record, with nothing between them the code could follow, and three rules flattened them: extraction
named a part by its whole's name, matching on arrival joined any thing holding one of a mention's
names, and the duplicates review counted a country deployment's components as one thing. A part
holding its whole's name as an alias then caught every later mention of the whole, and a question
naming a country deployment resolved to its pipeline.

**The relation.** *Part of* is the one relation between things that the code reads: a link
`part —part of→ whole` from a part to its nearest whole, with its quote and basis like any link
(extracted, inferred or curated). It is a link whose `relation` is exactly `part of`
(`extract.PART_OF`) between two things of category `project`. No field or collection is added. A
"part of" between things of other categories (a district and its country) stays an ordinary
relation, read as text as today.

| Question | Owner's answer |
|---|---|
| How deep | Any depth. Each part names its nearest whole (Peskas Kenya data pipeline —part of→ Peskas Kenya —part of→ Peskas). Answering walks the chain down and skips a thing it has seen, so a loop ends. Depth is never stored. |
| Which categories | Project to project, and no new category. A part is a project: the extraction prompt's *project* names an initiative's country deployments, apps, portals, pipelines and repositories. A tool an item only uses stays a topic. Places and organisations nest in free text as today, until a question needs more. |
| A whole's question | Includes its parts' links and items at every depth, never upward. A question about a part shows the part's own "part of" link, not the whole's other items. |
| Two parts of one whole | Not connected by it. A shared whole is a shared parent, so Mode A answers with its verified negative ("they meet only through Peskas") and shows the two "part of" links. Only a link between the two parts connects them. |
| What a project produced | Not a part, and no second fixed relation. A dataset or database is its own thing, named as itself, with the relation its item states ("produces"), read one step away as today. |
| T51's merged components | Split by making every thing again under the new rules, on a copy of the database (below). No merge is undone by hand. |
| Guessed "part of" | Followed like stated ones (owner, after the rebuild: 88 of 202 were inferred). Answers mark each as inferred, and following only stated ones would drop, for one, a country's pipeline from questions about the country deployment. |
| By hand | An owner or admin states "part of" as a curated link (T24). T57 adds no category edit. If the rebuild's report shows a part filed as a topic, a follow-up adds an admin control for a thing's category, kept across rebuilds as `type_by` keeps an item's type. |

**Extraction** (`extract.SYSTEM`, the first rule). The bare name is the whole's. A part is named as
itself, with its whole's name in it where the item gives one ("Peskas Kenya", "Peskas Kenya data
pipeline"), never by the whole's bare name. A repository's name is an alias of the part whose code
it holds, not of the whole. Neither a part nor its whole gets the other's name as an alias. What a
project produced is named as itself, never by its producer's name. A project that is part of
another is stated from the part to its nearest whole, with exactly "part of"; `check()` writes "is
part of" as `part of`.

**Matching on arrival** (`things.py`, the second rule).
- `named()` treats a project as it treats a place or a person: a hit on an alias alone, with no
  shared code, goes to Claude instead of merging, because a part holding its whole's name is such a
  hit.
- `MATCH_SYSTEM` adds a whole and its part (a platform and one country deployment, a deployment and
  its pipeline) to the things that are alike but not the same.
- A part and its whole stated by one item never become one thing. Every match is decided before
  anything merges, and a "part of" whose two ends resolved to one thing makes the part a new thing.
  Today such a relation is dropped silently.

**Duplicates** (`duplicates.py`, the third rule). `REVIEW_SYSTEM` loses its component rule (a
country deployment's pipeline and dashboard were one record). A whole and its part are different
things, and so are two parts of one whole. A repository's name and the part whose code it holds are
still one thing. A pair joined by a "part of" link is never listed.

**Answering.** One walk, `Graph.part_links` in `connections.py`, follows "part of" links down (or up)
at any depth; `Graph.family` gives a thing with the things below it, and `families` each named
thing's, less another named thing's below it. Mode B, which never loads the whole graph, walks down
with one narrow read per level (`passages.with_parts`). Everything that answers about a named thing
reads it with its parts:
- **Mode A.** Each anchor stands for itself and its parts. With one anchor, the subgraph holds the
  anchor's links and its parts' links. With several, it holds the links between two anchors'
  families, directly or through one thing or item, plus the "part of" chain that ties each member to
  its anchor. A link that joins two families directly counts as direct, so it gives no verified
  negative. About one named thing the reasoner reads up to 450 links (`REASONER_EDGES`), so a whole
  as big as Peskas (575 links with its parts) reaches its parts' facts; between several named things,
  and in the connector's links tool, the cut stays at 150 (more links there drew the reasoner away
  from the path the question asks about). When
  either is cut, one link per "part of" pair is kept first, then stated links, then the other items
  stating a "part of" pair. The reasoner's
  prompt says what a "part of" edge means (a fact about a part is a fact about part of the whole,
  so name the part). It also says that two parts of one whole meet through a shared parent (rule
  5). The connector's links tool (§7.2) reads the same subgraph.
- **Mode B.** Its gate counts an item about one of a named thing's parts as being about the thing.
- **The opening (T27).** Its sections read a named thing with its parts. A named thing's parts and
  wholes are never listed as other initiatives.
- **The router and Mode C** do not change.

**By hand.** A curated link (T24) whose relation is "part of" is the fixed relation. The item page's
relation box offers it, and the API refuses one that does not join two projects.

**Rebuild, checks and scorecard.** Reading items again in place (T55's `reread`) cannot split a
merged thing: the thing keeps the names it was given, and the name match puts each mention back on
it. The full reprocess (§8) is not built. The rebuild therefore runs on a copy of the database, which
needs no code because `WDB_MONGODB_URI` names the database; rollback is pointing it back. It runs
within one week, between two of the Monday link checks (T50).
1. On the live store, count the things, links, curated links, links admins removed, dismissed
   duplicate pairs and possible duplicates.
2. Copy `wdb` to `wdb_t57`, collection by collection. The live database, untouched, is the saved
   state. The cluster allows three Atlas Search indexes and `wdb` holds them all, so the copy cannot
   have its own: steps 3 to 7 run on a copy in MongoDB Atlas Local (`mongodump`, `mongorestore`,
   then `ensure_indexes()` and `ensure_search_indexes()`), which has no such limit.
3. `python -m wdb_process.rebuild start` on the copy (`Store.next_rule_version`): rule version 2.
   Passages, curated links and the items' step records before things move to it (T57 changes
   none of them), the merges of version 1 are deleted, and version 1's things and found links stay
   where no read sees them.
4. Run `python -m wdb_process.reread` with the copy's URI on every item in use: a dry run, then
   `--go`. At T55 this cost $5.51 for 48 items.
5. `python -m wdb_process.rebuild carry`: each curated link's ends go to the one new thing of their
   category holding the old name (its canonical name first), and a link with an end that matches
   none is listed for the owner. This is the piece §8 still lacks.
6. Run the checks on the copy and compare them with step 1:
   - §11's checks;
   - no "part of" loop;
   - no part holding its whole's name, and no whole holding a part's;
   - each Peskas country deployment and its pipeline and dashboard are distinct things joined by
     "part of";
   - the Duplicates page and the count of things.
7. Run the scorecard with the copy's URI: the connection questions first, then all of them. Three
   new connection questions on wholes and parts, written into the private knowledge base, run with
   them: a whole answered from a part's item, two parts expected unconnected, and a question about
   a part alone. The change passes when it is not worse than T55's run: 59/69 correct, refusal
   recall 15/15, no errors, connection questions 11/13, and no question worse.
8. The owner reads the report and approves the switch, made with the release that deploys the new
   code (services deploy from `main`): the code reads the old data and the old code the new, but new
   items must be read under the new rules.
   - adding is paused from the copy to the switch;
   - the live `conversations` and `claude_keys` collections are copied over the copy's;
   - the rebuilt copy is restored into `wdb_t57` on Atlas, and the three search indexes move there
     from `wdb` (search is down for the minutes they take to build);
   - `WDB_MONGODB_URI` is pointed at `wdb_t57`, and `wdb-api` and `wdb-mcp` are redeployed with
     the new code.
   Rollback points the URI back at `wdb` and moves the search indexes back; `wdb` is dropped after
   a month. Done on 2026-12-26: live reads `wdb_t57`, and `wdb`, without search indexes now, is kept
   for rollback until 2027-01-26.

Tests run offline on Replay backends and cover:
- extraction's "part of" written one way;
- matching never makes a part and its whole one thing, and a project's alias-only hit goes to
  Claude;
- the Duplicates page skips a part and its whole;
- the walk at depth, and a loop that ends;
- Mode A's families, its cut order and the negative for two parts of one whole;
- Mode B's gate with an item about a part;
- T27's initiatives without the named thing's family;
- a curated "part of" between non-projects is refused;
- the next rule version and curated links carried over, and the rebuild refusing the live
  database.

---

## 5. Adding an item

Each step runs once per item and rule version, is cached by content hash, and can be retried
safely.

1. **Receive.** A file (uploaded to GCS), a link (fetched), or text written in the app (a note or
   an idea). A link to a GitHub repository is read through GitHub's API for what the repository is
   for (description, topics, website, README and small `docs/` Markdown files), never its code;
   a private one needs `GITHUB_TOKEN` (T28). Same content hash as an existing item → the user is
   shown that item instead.
2. **Read.** Documents: text with page and section locations (a light parser: PyMuPDF, python-docx;
   describe reads this text, and extraction may give Claude the original PDF). Tables: checked to
   be one tidy table (else the item fails with what to fix), loaded with DuckDB, profiled (types,
   value domains — today's enricher code), saved as Parquet.
3. **Describe.** One Claude call returns type, title, summary, authors, date, language and, for a
   table, what each column means and its grain: one line saying what one row records. A grain that
   names a shape fails the format-blind check and is not kept; one a person confirmed or wrote is
   kept when the item is described again, as is a type a person chose. A note or idea written in
   the app keeps the type its writer chose, and a link to a GitHub repository is a code repository;
   describe sees the link, and the kind follows the type. This replaces the companion notes and the curator agent.
4. **Passages.** The text is cut into passages, each prefixed with the item's title and summary so
   it makes sense alone, then embedded.
5. **Extract.** One Claude call returns the things the item is about (category, name, codes, a
   short description, the supporting quote) and the relations it states between them; a dataset's
   grain line is in what it reads, so the subject of its rows can be a thing, and two datasets
   whose rows are the same subject meet at it. Only things
   another item could also mention; a document's own outline stays in passage search. The
   format-blind rule is in the instructions and checked automatically afterwards.
6. **Match.** Each thing found is matched against the things the item's owner may read: same
   standard code → same thing; else a thing of its category that already holds one of its names,
   case, accents and punctuation aside, unless their codes disagree (T51), though a place, person
   or project held by an alias alone goes to Claude (§4.4); otherwise a few close
   candidates by meaning (Atlas Vector Search), and Claude decides "same" or "new". A part and its
   whole that the item states never become one thing (§4.4). The names are
   read again just before a new thing is made, so an item read at the same time that made it
   meanwhile is found. Every merge is logged and can be undone. A private item's
   other names for an organisation thing wait in the log until the item is approved; at approval
   a private thing whose code an organisation thing already holds is folded into it, without its
   private names. This replaces graphify's spelling-based dedup and the manual id remap in
   CLAUDE.md.
7. **Ready.** The item, its passages and its links become visible to the owner (§6).

**Keeping content current** (T50). Once a week Cloud Scheduler calls `/tasks/refresh` with the
queue's identity, and one Cloud Task per item read from a link and still in use asks its source
whether it changed (`wdb_process.refresh`): GitHub's last push, else the page's ETag or
Last-Modified in a conditional request, else the content hash of what it serves. An unchanged
source costs no model call. A changed one becomes the item's new version through the gate's
`refresh` move and is read again from step 2, like anything added. A source WDB cannot reach is
recorded on the item, which keeps the version it has; Review's admin tools list both.

**Whose Claude key** (T58). WDB holds no Claude key of its own: following Anthropic's guidance for
web apps, a person adds theirs in the web app, it stays on the back end (`claude_keys`, §4.2), and
every Claude call runs on one person's key. An item is read with its **owner's** key, whoever moved
it (an admin's new version, the weekly check, an admin's re-queue), so what someone added is always on
their own bill; a question or a consultation with the **asker's**; Claude's review of possible
duplicates (§6) with the admin's, or not at all without one. With no key nothing is added (the
request says where to add one), and an item whose owner has none by the time it is read fails saying
so, to be tried again once they add it. Embeddings and reranking stay on WDB's own Voyage key.

Processing is triggered through a queue (Cloud Tasks) that calls the API's processing endpoint,
so a failure that may pass (a timeout, a rate limit) is retried and the upload request returns at
once. A call WDB's AI service refuses (no credit, a bad key) fails the item at once, and the queue's
last attempt fails it too: no item stays in `processing` for good. Claude refusing the owner's own
key says so, and what to fix. In tests and on a laptop the steps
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
| `failed` | owner, with the reason | owner retries → `processing` |
| `retired` | admins; kept for history, out of every answer | — |
| `deleted` | admins; listed in Review, out of every answer, search, the Map and list | admin restores → the state it was deleted from |

- The owner deletes their own item in any state, an admin any item (T44): `delete` moves it to
  `deleted`. An admin may **erase** a deleted item for good (`Store.erase_item`, files first): the
  item, its passages, links and merges, every stored version of its files (the bucket's soft delete
  still holds them for its retention period), and the things no other item names. A thing another
  item names stays, without the names the erased item's merges gave it, and without its owner as a
  reader if none of their other items names it.

- **Duplicates** (T51). An admin's **Duplicates** page lists possible duplicates; nothing merges by
  itself. Things: pairs of one category the same readers read, with a name in common or at least
  0.93 alike in meaning (their text embedded afresh), and pairs of two categories with the same
  name (T56); a pair a "part of" link joins is never listed (§4.4), and Claude's review then drops
  homonyms, a whole vs its part and two parts of one whole. The kept thing keeps
  its category; the merge log holds the other's. Items: pairs sharing most of their wording
  (passages) or near-identical summaries; a copy is deleted, never merged. An admin keeps one of two
  things (`Store.merge_things`): the other's links, curated ones included, item merges, names,
  codes and readers move to it and it goes; a link between the two is set aside; the merge is
  logged in `merges` (method `admin`, with every id it moved) and undone exactly from the page.
  Only two things the same readers read merge (`Thing.readers`), so a merge never shows a reader a
  name they could not read.
- Uploading is private by default; "share with the organisation" at upload goes straight on to
  `pending` once processed.
- **New versions** (T50). `revise` (an uploaded file's owner while it is private, pending, returned
  or in the organisation; an admin while pending or in the organisation) and `refresh` (the weekly
  check of a link, a system move) take a private, pending, returned or organisation item back to
  `processing` with its new content; the content it replaces joins `versions`. Once read, `ready`
  returns it to the state it was in, so an organisation item stays the organisation's without a new
  review (owner decision, 2026-12-19: an owner keeps their dataset current as the weekly check
  keeps a link; Review's admin tools list each upload of the last 30 days), and a failed reading,
  retried, returns there too. Reading again replaces its passages and the links WDB found, so
  answers read only the current version; curated links stay.
- At approval the admin sees the summary and the links the system found, and can remove wrong
  ones (owner decision §9.6), then or at any later time. A removed link waits in `removed_links`,
  so the removal can be undone, until the item is read again or erased. Whoever may edit a dataset confirms or rewrites its grain; a grain
  that names a shape is refused.
- **Curated links** (T24). Whoever may edit an item (owner while private, pending or returned;
  admin while pending or in the organisation) adds, edits or removes a link thing —relation→ thing
  with a note saying why. It passes the format-blind check, is stamped and scoped like any link of
  the item (its rules, and a grain's, sit with the format-blind rule: `extract.curated_link`,
  `extract.dataset_grain`, T61), and may join only things every reader of the item may read (organisation things on an
  organisation item), so it never shows one reader another's private thing; the store refuses any
  other (`Store.put_curated_link`), whoever calls it. Reprocessing and an undone merge leave it as
  its author made it.
- **Permissions** (`gate.allowed`). What a reader may do with an item now (edit, share, review,
  consult about it, delete, restore, erase, see its merge log, say its file is uploaded) and whether they may remove a link (`gate.can_remove_link`) are worked out by
  the gate from its own tables, the same ones `gate.apply()` checks. The API sends them with the
  item and the web app only shows them. Only its owner consults about an idea that is not yet the
  organisation's; anyone does once it is. Only an admin sees an item's merge log, in any state, as
  only an admin undoes a merge (T59).
- **An item's page** (`wdb_store.page`, T59). The web app's item page and the Claude connector's
  **Open an item** read an item the same way: who may open it is decided once, at the item
  (`scope.item_access`: their own and the organisation's; an admin, any), and its links and the
  things they name follow it, read by id, since no scope holds a pending item's links for the
  admin who reviews it. An item the reader may not open reads as one that does not exist.
- `gate.apply()` sets the item's visibility from its state (`hidden` for processing, failed and
  retired and deleted; `private` for private, pending and returned; `org` for org), copies it onto its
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

Every Claude call in answering and consulting runs on the asker's own key (§5, T58); without one the
question is not asked, and a key Claude refuses is said to be the reason, never shown as no answer.

- **Router.** Claude reads the question and returns which modes to ask, and the things it names,
  matched against `things` by name, alias and code — so a question in Portuguese or Swahili finds
  the same things. No initiative lists anywhere.
- **Connections (Mode A).** Reads the links in scope into a small in-memory graph (a few thousand
  links need no graph database) and reasons over it; a named thing is read with its parts (§4.4).
  Its cite-check verifies every cited link
  exists, and now each link carries a quote. A curated link counts as stated (`EXTRACTED`), and
  its citation reads "Curated by <name>, <date>: <note>", so a reader sees a person stated it.
- **Passages (Mode B).** Keyword and meaning search in Atlas, filtered by scope and to the passages
  of items that are not ideas before its 30 candidates are picked, then reranked.
  Claude answers with the Citations API, and a mechanical check confirms every quoted span is in
  its passage. Refuses when the best passages fall below a floor calibrated on the scorecard, or
  when no passage is about the things the question names. **Proposals say (not checked)** (T68):
  apart, beside an answer or a refusal (whose note then says WDB has no checked answer, so a
  proposal is not read as one), the proposals search (`passages.proposals`) gives the best
  passages of the ideas and proposals in scope, from 30 candidates of their own, each above the same
  floor, at most 8, with no model call. They go in `Answer.proposals` (`Proposed`: the quote, where
  in the item, its title, authors and date), shown under the answer and never cited: Claude never
  reads them, and neither does the scorecard's judge (`render` leaves them out), so the gate and the
  cited answer are as before.
- **Numbers (Mode C).** Picks the table and columns from the items' column meanings, value
  domains and grain, runs SQL with DuckDB over the Parquet copy, and cites the query and its result
  rows. It aggregates at the unit the question asks for, collapsing finer rows to it first, and its
  citation says what one row of the dataset is (`grain`) and what the query assumed (`assumptions`).
  An empty or unresolvable query is a refusal, never a guessed number. A query runs with file
  access off, as one SELECT, for at most 30 seconds, and returns at most 50 rows.
- **Answer contract** (`wdb_contract`). Unchanged rules: every claim cites; a gap is stated, typed
  and never back-filled. One change: a citation points to an **item** (id, title, location) instead
  of a path in the knowledge-base folder, with the item's `as_of` date, which the web app shows beside it.
- **The wire form** (`wdb_contract.wire`). An answer or a reply as the API sends it and a
  conversation keeps it: `to_wire` writes it and `from_wire` reads it back, here and nowhere else.
  Each citation names its `type` (A, B or C) and carries what it states as fields (a link's
  subject, relation and object; a query's grain and assumptions), so nothing is written into a
  claim's text to be parsed back. A turn kept in an older form is re-encoded when it is read.
- **Speaking for the knowledge base.** Lists, counts and "which/all/only" answers say they are what
  the knowledge base records, and the UI says it under every answer.
- **How answers read** (T31c). The owner's guidelines are a plain file,
  [wdb_answer/GUIDELINES.md](../wdb_answer/GUIDELINES.md), the tool's own CLAUDE.md: ponytail's
  (answer first, cut filler but never content, never verbose, no sections the question does not
  need, every item of a list named) and the four behaviours of CLAUDE.md's coding guidelines, for
  answers (say which reading of an ambiguous question is answered; simple without losing accuracy;
  what explains the answer stays, nothing unrelated; every part answered or stated as not found). Every mode and consulting read it with the honesty
  rules (`HONESTY` in `cite.py`, which the file cannot change), and a test fails if a prompt stops
  reading either. Consulting adds reuse first, at most one question back, and, when drafting,
  changing only what was asked (§7.1). Like any change to answering, an edit merges when the
  scorecard is not worse.
- **Evidence.** What an answer may cite: the items in the reader's scope except ideas and, in a
  consultation, the item it is about. Mode A's and Mode B's evidence is one module each
  (`connections.evidence`, `passages.evidence`, T60): it leaves every idea out itself, reads the
  links or passages, and runs the mode's gate, returning what the mode may read or why it refuses.
  Answering and the Claude connector's links and passages tools both read it, so neither can let an
  idea in or skip a refusal; the one thing that varies is Mode A's cut about one thing (the reasoner
  450 links, the connector 150). Mode C reads only datasets. An idea (a proposal among them) is
  never cited, whether asked or consulted; people find ideas on their pages and in their lists, and
  what they say comes apart, marked not checked, under an answer in the web app (Mode B above,
  T68) and in Claude (§7.2, T65). Notes are cited with kind,
  author and date.
- **What the knowledge base holds around a text** (T27, `wdb_answer/idea.py`). From the things a
  text names, and those it is about by meaning (T52): datasets about its places and species, people
  and organisations linked to what it names, and other initiatives (things of category project) one
  link away, or two through one item about both, read from the links without a model; and what the
  knowledge base lacks, the things it names that no other item mentions and the names it holds no
  thing for. Each section is a `RouterAnswer`; every idea is left out of the evidence. T27 showed them as "Check this idea"; they are now the opening
  of a consultation (§7.1).

### 7.1 Consulting (T31) in one conversation window (T32)

The core use of the knowledge base. A person brings their own context (a draft proposal, an idea,
a paper) and talks with the knowledge base about it over several turns, as with someone who
remembers everything WorldFish has done and how it connects. Consulting uses the answering above
as its tools. It adds no search, mode or contract of its own.

**One window** (T32). Asking and consulting are one conversation, as in modern chat tools; the
person never chooses between them. Their conversations sit in a side list, private to them. WDB
picks the tools for each message (`wdb_api.app`):

- a draft arrives with it (attached, dropped, pasted, or an idea's **Consult about this**): the
  draft becomes the conversation's context and the reply is the opening below, on the person's
  message, or on the opening question when they wrote none. A conversation holds one draft;
- a message in a conversation with no draft is read by one small Claude call (`consult_kind`, about
  $0.002; its own call so answering a factual question, and so the scorecard, never changes) as one
  of three kinds:
  - **draft** (T53): the person's own substantive work (an idea, plan, proposal or paper written
    into the box rather than brought), whatever its length and even when it ends by asking what the
    knowledge base holds. It becomes the conversation's draft and the reply is the opening below on
    that message; the notice says what WDB took it for;
  - **consult**: a feasibility, strategy, design or handover question that needs WDB to reason over
    what the knowledge base holds rather than look up one recorded fact. WDB runs a consultation
    turn without attaching a draft (so one can still be brought later): it decomposes the message
    into concrete factual questions for `answer()`, states the cited facts it found, and adds
    marked advice grounded in them. If the knowledge base holds zero evidence on what was asked,
    WDB skips composing and returns an honest refusal with no advice;
  - **question**: a direct factual, relational or numeric lookup. On the conversation's first turn
    with no draft, it goes straight to `answer()`, exactly as before T32, shown as an answer (the
    scorecard measures the same call);
- any later message: a consultation turn, so "it" and "that project" resolve from the earlier turns.
  Without a draft the document slot says there is none, and if the conversation still holds zero
  knowledge-base evidence WDB refuses without advice.

Questions are therefore kept as conversations too, private and deleted only by their owner. The
window sets each turn as an entry headed by the person's words, the answer or reply below with its
sources in the margin (DESIGN.md).

```
document + earlier turns + message
        │
   plan (Claude) ─────────────► up to 3 questions to the knowledge base (8 in the opening), or none
        │
   answer() for each ─────────► router → connections · passages · numbers, scope "both",
        │                        each mode with its own refusal gate
   compose (Claude) ──────────► Citations API over those answers' claims
        │
   reply: cited claims · marked advice · what the knowledge base does not have
```

- **The document** is pasted text, or a file read in memory by §5 step 2's parser. It is kept with
  the conversation and nowhere else: it never becomes an item and is never cut into passages,
  embedded, linked or searched. To put it in the knowledge base, the person adds it as an item on
  purpose. Its length is capped; above the cap the person is asked to trim it.
- **Opening.** The turn a document arrives with starts with what the knowledge base already holds
  on it. The things it names are matched like a question's (the router above), and the things it
  is about by meaning are found beside them, the two searches side by side (T52): the document cut into eight pieces, one
  embedding call, each piece's nearest things kept when the reranker scores them above the
  router's floor. T27's sections are then read from the links without a model: datasets about its
  places and species, people and partners linked to what it names, other initiatives one or two
  links away (two only through one item about both: a shared standard or country is a shape, not
  a meaning; an item about more than five projects is a hub, left out), and what it names that the
  knowledge base lacks (named things only). Then a turn on the person's message, or, without one,
  on what work was done before on it, and what happened. The opening's plan also says what the
  document is, in the same call: an idea, a proposal (with its sections as the document titles
  them), a paper or other; it may write up to eight questions, one per proposal section the
  knowledge base could add to, and names each question's section. The composer is told the kind in
  the last message (the system prompt stays one, cached) and works the document that way: an idea
  through what to build on, data, partners and other initiatives, gaps and suggested additions; a
  proposal section by section, each cited sentence naming its section, then advice for it; a paper
  through the earlier work to cite and the data behind it. A line above the reply says what WDB
  did (`Reply.notice`, written in code from the plan: "Read as a proposal: 5 of 6 sections checked",
  a section counting as checked when a question was asked for it); it is a statement, not a
  control. **Ideas and proposals on the same things** (`Reply.ideas`): every idea in the reader's
  scope about the same things, read from the links, in one ranking, the reader's own among them and
  marked (a person can always recall what they added), only the draft consulted about left out.
  Each thing an idea shares with the draft counts 1/log(1 + n), n the items in scope naming that
  thing (Adamic-Adar): a thing nearly every item names, such as Peskas, counts little and a rare one
  a lot, so one person's many proposals on a common thing push no one out. No list is cut: the
  window shows ten at a time with the total and **Show more**, the connector a page of ten with the
  total and an offset for the next. They are listed with the reply as ideas, with who had them (a
  proposal's authors, else who added it), never as search results, so the composer never reads or
  cites them (§7: an idea is never evidence). This replaces "Check this idea": the
  idea page's button is **Consult about this**, which opens the window with the idea brought as
  the draft; `POST /ideas/{id}/check` is gone.
- **A turn.**
  1. *Plan.* One Claude call reads the document, the earlier turns and the message, and writes up
     to three questions to the knowledge base (eight in the opening), each with the section of the
     document it serves. It writes none when the turn needs nothing new, such
     as rephrasing a draft. Each question stands alone: "it" and "that project" are replaced by the
     names they refer to, taken from the document and the earlier turns, because the router reads
     one question with no history. When a reference stays ambiguous, it asks nothing and the reply
     asks the person which one they mean, rather than guessing.
  2. *Ask.* Each question goes through `wdb_answer.answer()` unchanged: router, modes, scope
     filter, refusal gates. An idea is never evidence. Consulting about an item leaves that item
     out of its own evidence (an `exclude` passed down, as T27 does for passages).
  3. *Compose.* One Claude call writes the reply with the Citations API. Each claim from this
     turn's answers and the earlier turns' becomes one search result, with its quotes, SQL rows or
     link. A cited span must be found in its claim (Mode B's quote check). The reply's claim then
     carries that claim's own citations, so every citation still points to an item, a location and
     a quote that its mode checked. The document and the earlier replies tell the composer what the
     person means. They are never search results, so neither can be cited as evidence. The reply is
     plain text, not structured output, because structured output gives few or no citations.
     The earlier turns are sent as the conversation they were, and the claims come only in the
     last message.
- **Advice is marked.** The composer writes its own advice (suggestions, questions back, caveats
  about what the knowledge base lacks) in paragraphs that begin "Advice:"; they become `Advice`,
  which the UI sets apart as "WDB's advice, not from the knowledge base". Outside them a claim is
  widened to its whole sentence (the words leading into a cited span, and the rest of a sentence it
  leaves open), and any other uncited text is left out, as Mode B leaves out uncited text. So a
  statement about WorldFish's work reaches the reader only with a citation. The first live run
  showed why: with every uncited word counted as advice, summary sentences and even figures from a
  study appeared as advice. What the reply says about the person's own document is advice too: the
  document is never cited.
- **Gaps are stated.** Every refusal from the asks (a typed `Unanswered`) is shown under the
  reply. The composer cannot fill one: uncited text outside advice is never shown.
- **Drafting on request.** "Write a previous-work paragraph" or "draft the Methods section" gives
  a reply whose cited sentences are claims; the sentences that carry the person's own plans from
  their document sit in advice paragraphs beside them, so they are shown, marked, and never cited. **Copy** gives the text with numbered sources (item title, location, quote) that a
  reader can check; **Markdown** and **Word** download the same (T47). One module writes all three
  from the kept turn (`wdb_api.export`): sources numbered once in reading order and listed at the
  end, advice labelled, and no draft among them, since a draft is never cited; an opening's notice
  comes first and its related ideas are listed after the reply, never numbered as sources; what
  proposals say comes after the answer or the reply, each quoted with its item, never numbered (T68).
- **Contract.** `wdb_contract` gains `Advice` (text only) and `Reply`, which holds the ordered
  parts (`Claim | Advice`), the `unanswered` from the asks, and the asks themselves, each a
  `RouterAnswer`, shown as "what WDB asked the knowledge base"; an opening's reply also carries its
  `notice` and its related `ideas` (`Idea`: item, title, who, the shared things, whether the reader added it; no citation).
  Every reply carries `proposals` (T68): what Mode B's proposals search found for its asks, each
  passage once at its best score, at most 8, shown under the reply as "Proposals say (not checked)";
  the composer never reads them. `Claim` keeps rule 1: no claim
  exists without a citation. A reply's claim that cites claims of several modes lists them in its
  `mode` ("BC"); each citation keeps its own shape, and rendering follows the citation's type.
- **Private to its owner, admins included.** Conversations live in their own collection, and the
  store reads one only when `owner` is the caller. There is no admin clause, no scope and no
  `item_access`. A conversation's text never reaches the cost log's recent questions, server logs
  or error responses. The owner can delete a conversation, which deletes it for good; otherwise it
  is kept. This differs from items, which admins can open (§6): the app gives admins no way into a
  conversation, though anyone with access to the database itself still has one. The UI says so
  where a conversation starts.
- **Feedback: one turn, by the owner's choice** (T47). The owner rates a turn up or down with an
  optional reason (`Feedback`, kept on the turn); the form says, before it is sent, that an admin
  will read that turn. The admin's one read is `Store.rated()`: each rated turn on its own (the
  message, the answer or reply with what WDB asked, the rating), never the conversation's owner,
  title, draft, the draft's name or its other turns. An admin may flag a rated turn **Add to the
  scorecard**, a flag only: the question is written into `knowledge_base/` by hand. Withdrawing the
  rating, or deleting the conversation, takes the turn out of the admin's view.
- **Why a fixed pipeline, not an agent loop.** Plan, ask, compose is two Claude calls plus the
  asks, the same every turn, so it replays offline and its cost is bounded. Letting the model
  choose its own searches in a loop costs more calls and more time, and measured gains in
  faithfulness from it are small.
- **Models.** `consult_kind`, `consult_plan` and `consult_compose` in `settings`, `claude-opus-5-5` by default. The
  document opens every plan and compose call with a cache breakpoint, so a later turn reads it at
  the cached rate.
- **Measured** on a few written consultations kept in `knowledge_base/`, at least one about
  something outside the knowledge base. Each claim in a reply is scored on its own. The measures:
  the questions asked (did the plan ask what the turn needed), expected items cited, refusals where
  expected, no statement about WorldFish's work left as advice, no idea cited as evidence, no other
  user's private item cited, and the cost of each turn. A refusal where one is expected counts as
  correct, so declining to answer is never scored below a cited guess.

Consulting delivers Phase 4's grounded chat and its `draft` answer kind (as `Advice`). The
workspace editor and the Word export stay in Phase 4.

### 7.2 Answering in Claude (T54)

People can ask from their own Claude instead of Ask. Claude answers; WDB serves the evidence through
`wdb_mcp`, a remote MCP server on its own Cloud Run service (`wdb-mcp`), so the API is not changed
for it (D11).

- **Who is asking.** Claude signs the person in with their WDB account through Clerk (OAuth, with
  client ID metadata documents). Each request carries an access token issued for the connector's URL,
  its `aud`; the reader is that token's Clerk id, never a tool argument. An admin reads as a member does.
- **Read tools, no model.** Eight tools wrap the engines answering uses: things by name (the router's
  matching), the links around things (Mode A's evidence: its subgraph, gate and verified negative), passages (Mode B's
  evidence: its search and refusal gate), the datasets and one DuckDB query (Mode C's sandbox and empty-result
  check), one item (the item page's read, `wdb_store.page`), the Library, and what the knowledge base holds around a draft (§7.1's sections, related ideas
  apart, a page at a time). Every read is in the reader's scope; ideas are never evidence; a gate's refusal comes back
  with its code and nothing in its place. Things that meet only through a third thing are not called
  connected: Mode A leaves that to its reasoner, and in Claude it is Claude's to judge from the links.
  No tool calls a model, so answering in Claude spends no Anthropic credit.
- **What proposals say, apart** (T65). Past proposals hold plans and track-record claims worth
  reusing, so the passages tool also returns, in a list of its own (`proposals`), the best passages
  of the ideas and proposals in the reader's scope, each above Mode B's floor and marked "proposed
  or claimed, not checked", with or without a refusal: the evidence list and its gate are Mode B's,
  unchanged. They come from a search of their own over ideas' passages (`passages.proposals`, which Ask's
  Mode B reads too),
  with its own 30 candidates, so neither list takes the other's places however many proposals the
  knowledge base holds (T66). Opened by id, an
  idea or proposal comes with its text (as written, or as read from its file, each block under its
  page), cut to fit the result and saying so. The skills give what proposals say in a part of its
  own, "Proposals say (not checked)", never as a fact and never in a refusal's place.
- **WDB's rules.** Two skills give Claude [GUIDELINES.md](../wdb_answer/GUIDELINES.md) and the
  honesty rules word for word (a test fails when they differ): `wdb-brain`
  (`wdb_mcp/wdb-brain/SKILL.md`), when to use each tool and how to cite, refuse, advise and give what
  proposals say, and
  `wdb-proposal` (`wdb_mcp/wdb-proposal/SKILL.md`), how to write a proposal with a colleague from a
  funder's call (the call's own structure and criteria, where WorldFish's work fits it, the project
  left to the colleague) or go through their draft section by section, as Consult's opening does
  (§7.1), review its logic as a peer reviewer would (evidence against it, work already done,
  objectives without a method or data), and write cited text for it, every plan the colleague's. What the two share they say
  word for word. The connector serves them to Claude itself (MCP's Skills extension), and zipped at
  `/wdb-brain.zip` and `/wdb-proposal.zip` for upload.
- **Weaker than Ask.** Claude writes the prose, so no mechanical check drops an uncited sentence, and
  the model and its updates are Claude's. The refusal gates and the skill carry the rules; the
  scorecard run through the connector measures the gap before Ask could be retired.
- **Logged and capped.** Each tool call's name, time, outcome and the Voyage tokens it spent, never its
  arguments or result. A reader's searches (the three tools that call Voyage) are capped at 60 per 10
  minutes on each instance.

---

## 8. When the rules change: full reprocess

Only for a new category, a new model, or a changed extraction rule. A Cloud Run Job reprocesses
every item under a new `rule_version` (Batch API, half price), writing next to the current data.
Automatic checks block it if any fails: no reader sees two things with one standard code, no shape-based links,
counts within a threshold, scorecard not worse. An admin reads the report (added, removed, merged)
and publishes, which switches `settings` to the new version; rollback switches it back.
Curated links (§6) are written under the version they were made in, between that version's
things: the reprocess must carry them over by matching their ends to the new things, or they drop
out of answers when the version switches (not built yet). Items
added meanwhile are processed under both versions. Old versions are deleted after a month.
Until this is built, T57's rebuild (§4.4) runs on a copy of the database and switches by its URI.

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
- Each call site choosing whose Claude API key it uses (`wdb_api.claude_key.own_claude`): the
  owner's to read an item, the asker's to answer, the admin's to review duplicates. An architecture
  review (2026-12-25) weighed one shared lookup on `Backends` and kept these: whose key pays is each
  call site's decision, the lookup is already one function, and the deployed setup, with no shared
  Claude, is tested.
- The store's conversation methods on `Store` and each storage adapter moving the version in its
  four write primitives: the same review weighed exposing conversations apart and moving the version
  above the adapters, and kept them, for about 8 lines saved against 17 call sites rewritten.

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
  vector search. Model calls go through Replay backends: one seam
  (`wdb_process.claude`) across processing and answering whose live adapter reads each job's model from the settings on every call.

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
- ~~Answering models (T20)~~ — settled: `claude-opus-5-5`, except connections on
  `claude-sonnet-5-5`; Sonnet for passages and Haiku for routing lost on the scorecard
  ([T39](platform-roadmap.md#cheaper-answering-models--2026-12-18-t39)).
