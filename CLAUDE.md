# WDB — operator instructions

WorldFish's shared knowledge brain: people add files, links, notes and ideas as **items**; WDB
reads each one, finds the **things** it is about and the **links** it states between them, and
answers questions from the items a reader may see, citing them. The value is the
**cross-initiative connections** those links surface, not any single file.

Keep the knowledge **connected, honest, and de-duplicated**: links only on real domain meaning, one
thing per real-world entity, every link traceable to the quote that states it. Keep the answers
**honest**: they come from items the reader may see, or say they cannot — never invented.

| Need | Read |
|---|---|
| The design (data, adding, review, answering) | [docs/architecture.md](docs/architecture.md) |
| Tasks, status, decisions, scorecard results | [docs/platform-roadmap.md](docs/platform-roadmap.md) |
| Commands, environment, services | [RUNNING.md](RUNNING.md) |
| Using the web app | [USER_GUIDE.md](USER_GUIDE.md) |
| Using WDB in Claude (the connector) | [WDB_IN_CLAUDE.md](WDB_IN_CLAUDE.md) |

## Where things live

- **The application** — `wdb_store` (Atlas + GCS), `wdb_process` (reading an item), `wdb_answer`
  (answering), `wdb_contract` (the answer shape), `wdb_api` (FastAPI), `wdb_mcp` (the Claude
  connector: its own service, read-only, no model calls), `read-ui/` (Next.js),
  `scorecard/`, `cost_sim/` (cost tracking).
- **Items** — on MongoDB Atlas (`items`, `passages`, `things`, `links`, `settings`) and one GCS
  object per item (`wdb-kb` bucket).
- **`knowledge_base/`** (gitignored, private) — the original files, the scorecard's questions and
  results. `WDB_KB` points elsewhere.

**The repository is public.** Commit nothing from the knowledge base or quoting it: no data, no
extracted text, no scorecard questions or per-question results.

## Models

Each job's model is an exact id in the store's `settings` under `models` (`describe`, `extract`,
`match` for processing; `route`, `connections`, `passages`, `numbers` for answering;
`consult_kind`, `consult_plan`, `consult_compose` for consulting); all default
to `claude-opus-5-5` except `connections` (`claude-sonnet-5-5`, T39). Never a floating alias. Changing a processing model means a full reprocess
([architecture §8](docs/architecture.md#8-when-the-rules-change-full-reprocess)); a cheaper model
goes in only where the scorecard shows no loss.

## The two extraction rules, as code

- **Format-blind** (`wdb_process/extract.py`, `format_blind`): no stored link is a similarity, and
  none rests on a dataset's shape or format (wide/long, tidy, row-per-X, file type, encoding).
  Those are shared by every file of that form and would mint quadratic, meaningless links. Link
  only on domain meaning: same study, shared variables, one feeds the other, same
  site/species/subject. A dataset's grain is a subject, not a shape.
- **One thing per real-world entity** (`wdb_process/things.py`): a new mention is matched on
  arrival (standard code → candidates → Claude) before a thing is created, and every merge is
  logged so an admin can undo it. A whole and its part are two things joined by `part of`
  (`extract.PART_OF`, [architecture §4.4](docs/architecture.md#44-wholes-and-their-parts-t57)), never merged.

Change either rule in code with a test, then reprocess.

## Application invariants

Detail loads from `.claude/rules/` when you open the matching package. The ones that hold everywhere:

- **The §6 answer contract lives in `wdb_contract`.** Import `Citation` / `Claim` / `Answer` /
  `RouterAnswer` / `Verdict` / `Unanswered` from there and merge fragments with `merge()`.
- **`wdb_store.gate.apply()` is the only thing that moves an item between states.** Every move is a
  declared transition in `gate.py`, and each one appends to the item's history (the audit log).
- **Every read goes through `wdb_store.scope.scope_filter`.** A reader sees organisation items and
  their own; another user's private item never reaches an answer.
- **A mode's honesty gate decides refusals; answering surfaces them.** No mode back-fills another
  mode's gap, and nothing routes around a refusal.
- **Tests run offline and deterministically** by default, on Replay backends. Live models, Atlas and
  GCS sit behind adapters passed in at construction — see [RUNNING.md](RUNNING.md).
- **The scorecard is the gate** for changes to answering or processing: not worse than the last
  recorded run ([roadmap](docs/platform-roadmap.md)).

## Coding guidelines

These bias toward caution over speed. For trivial tasks, use judgment.

### 1. Think before coding

**Don't assume. Don't hide confusion. Surface tradeoffs.** Before implementing:

- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them — don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

### 2. Simplicity first

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical changes

**Touch only what you must. Clean up only your own mess.** When editing existing code:

- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it — don't delete it.
- Remove imports/variables/functions that *your* changes made unused; leave pre-existing dead code
  unless asked.

The test: every changed line should trace directly to the user's request.

### 4. Goal-driven execution

**Define success criteria. Loop until verified.** Turn tasks into verifiable goals:

- "Add validation" → write tests for invalid inputs, then make them pass.
- "Fix the bug" → write a test that reproduces it, then make it pass.
- "Refactor X" → ensure tests pass before and after.

For multi-step tasks, state a brief plan with a check per step (`1. [step] → verify: [check]`).
Strong success criteria let you loop independently; weak ones ("make it work") need constant
clarification.
