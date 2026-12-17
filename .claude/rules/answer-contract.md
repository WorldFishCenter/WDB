---
paths:
  - "wdb_contract/**"
  - "wdb_answer/**"
  - "wdb_api/serialize.py"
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
   `CitationC` the SQL plus its result rows. Each names its `item` and that item's `title`;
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

Keep the wire **additive**: `answered` and `unanswered` (a list of rendered strings) keep their
meaning for `read-ui`; new information goes in new keys, as `verdict` and `unanswered_detail` did.
`read-ui/lib/contract.ts` is a hand-maintained mirror — update it in the same change, and add a
fixture under `read-ui/fixtures/` for any state it does not yet cover.

## Refusals

Give every refusal an `UnansweredCode` (`wdb_contract.refusal`). Assert on the code, never on the
prose, so rewording a message breaks no test.

## Seams

`Router`, `Reasoner`, `Writer`, `SqlWriter`, `Embedder` and `Reranker` are Protocols with a Live and
a Replay adapter each, gathered in `wdb_answer.Backends` and passed in. Construct model-backed
dependencies at the call site: one built inside a constructor cannot be substituted in tests.
