---
paths:
  - "wdb_contract/**"
  - "wdb_answer/**"
  - "scorecard/**"
  - "read-ui/lib/contract.ts"
  - "read-ui/components/AnswerView.tsx"
  - "read-ui/components/answer/**"
---

# The §6 answer contract

Spec: [docs/architecture.md](../../docs/architecture.md) §7. Declaration:
`wdb_contract/contract.py`. Import the shape from there; never re-declare it.

## The four rules the types enforce

1. **Every claim carries ≥1 citation.** `Claim.__post_init__` raises `ClaimWithoutCitation`, so the
   contract cannot represent un-sourced prose. When citations do not survive assembly, return a
   stated refusal instead (the cite-check's C1 passes vacuously on an empty cited list).
2. **A citation is a different artifact per mode**, keyed off `claim.mode`: `CitationA` is the link
   triple plus its EXTRACTED/INFERRED tag, `CitationB` the passage location + verbatim quote,
   `CitationC` the SQL plus its result rows. Each names its `item`, that item's `title` and its `as_of` date;
   `source_file` is the original file's name. Keep the three shapes distinct; render them through
   `wdb_contract.render`, which follows each citation's type. A consultation's claim (`Reply`,
   architecture §7.1) may cite several modes; its `mode` then lists them ("BC"). Uncited words in a
   reply are `Advice`, never a `Claim`.
3. **`Verdict` distinguishes the two ways an answer carries no claims.** `VERIFIED_NEGATIVE` means
   the links were consulted and the answer is *no* (set with `negative=True`), and it is
   `answered`. `UNGROUNDED` means nothing could be grounded. Branch on `verdict`; deriving it from
   empty lists is what once showed an honest "no" as "the knowledge base doesn't cover this".
4. **Ungrounded parts are stated, never dropped or back-filled** — one `Unanswered` per part.

## Adding to the contract

Add the field in `wdb_contract`, then extend `merge()` if fragments combine it. `RouterAnswer`
inherits from `Answer`, so it needs no change — that inheritance is what stops a field being dropped
by omission.

The wire form is `wdb_contract.wire` (`to_wire` / `from_wire`), the only encoder and decoder. Put
what a claim states in fields, never in its text for the UI to parse. Conversations keep turns in
the wire form, so a change to it is read back by `from_wire` from the older form (the API
re-encodes kept turns when it sends them). `read-ui/lib/contract.ts` is a hand-maintained mirror:
update it in the same change. `read-ui/fixtures/*.json` must be the current wire form
(`test_wire.py` checks it) and the UI's tests read them; add one for any state they do not cover.

## Refusals

Give every refusal an `UnansweredCode` (`wdb_contract.refusal`). Assert on the code, never on the
prose, so rewording a message breaks no test.

A mode's evidence decides what it may read and its refusals: `connections.evidence` (Mode A) and
`passages.evidence` (Mode B) leave every idea out themselves (`cite.ideas`) and run the mode's gate.
Answering and the Claude connector (`wdb_mcp`) read them; never wire `load`, `subgraph`, `search`
and `gate` again in a caller.

## Seams

Every Claude call in processing and answering goes through `wdb_process.claude`: one `Claude` Protocol with two
methods, `json` (structured output returning `JsonReply(data, model)`, with optional `fallback=True` for processing) and `cited` (text blocks with their search-result citations), and
two adapters. `LiveClaude` reads the model from the store's settings by job name on every call (so a
changed setting needs no restart); `ReplayClaude` returns recordings by job and key, raises
`NoRecording` for anything unrecorded, and keeps `calls` so a test reads what was sent. A job's name
is its settings key, its cost line and its recordings: `describe`, `extract`, `match`, `route`, `connections`, `passages`, `numbers`,
`consult_kind`, `consult_plan`, `consult_compose`. A mode keeps its prompt, builds its messages, reads the result and
takes its own offline path on `NoRecording`; it never builds a client. `Embedder` and `Reranker` are
Protocols with a Voyage and a fixed adapter. All of them sit in `wdb_answer.Backends`, passed in;
deployed, its Claude runs on the asker's own key (`wdb_api.claude_key`, T58).
