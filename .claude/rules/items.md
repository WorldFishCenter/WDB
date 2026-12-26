---
paths:
  - "wdb_store/**"
  - "wdb_process/**"
  - "wdb_api/items.py"
  - "wdb_api/catalog.py"
  - "wdb_api/wiring.py"
  - "read-ui/lib/coreClient.ts"
  - "read-ui/lib/items.ts"
  - "read-ui/lib/admin.ts"
  - "read-ui/app/add/**"
  - "read-ui/app/items/**"
  - "read-ui/app/review/**"
---

# Items: the store and processing

Design: [docs/architecture.md](../../docs/architecture.md) §4–§6.

## The gate owns the states

`wdb_store.gate.apply()` is the only function that moves an item between states. It looks the
action up in `TRANSITIONS`, checks the actor (`system`, `owner`, `admin`) and the from-state, and
returns the item with a history entry appended: the history is the audit log (state, time, actor,
note). A wrong actor is a 403, a wrong state a 409. Adding a state or move means declaring it there.

What a reader may do with an item (`gate.allowed`: edit, share, review, retry, revise, consult, delete, restore, erase,
download, merges, upload) and whether they may
remove a link (`gate.can_remove_link`) come from the same tables. The API sends them and the web
app shows them: never re-derive a permission from a state or role in a handler or a page.

A new version (`revise` by a person, `refresh` by the weekly check) is a move like any other: its
content goes through `gate.apply(..., content=...)`, which keeps the old content in `versions`, and
`ready` returns the item to the state it was in before.

`gate.VISIBILITY` says what each state lets readers see, and is copied onto the item's passages and
links, so a search never has to join back to the item.

## One scope filter

Every read of items, passages, things and links goes through `wdb_store.scope.scope_filter`:
`org` is approved material, `mine` the reader's own, `both` either. `hidden` (processing, failed,
retired, deleted) matches no scope. Things name their readers in `owners`. An item's page
reads its links and things by id instead (`wdb_store.page.item_page`, for the web app and the
connector): who may open it is decided at the item (`scope.item_access`), and they follow it.

## Storage behind one interface

`Store` has `MemoryStore` (unit tests) and `MongoStore` (Atlas; integration tests on Atlas Local);
`Files` has `MemoryFiles` and `GcsFiles` (one object per item, never overwritten). Pass them in.
They, the embedder and the unified `Claude` seam (`wdb_process.claude`) sit in `wdb_answer.Backends`:
WDB's one setup, built once (`wdb_api.wiring.backends`; tests inject theirs). Deployed, it holds no
Claude of its own (T58): `wdb_api.claude_key.own_claude` gives it on one person's own key, the
owner's to read an item, the asker's to answer; never call Claude through the shared setup.
An endpoint that only reads or moves items takes the store alone (`wdb_api.wiring.store`), so a cold
start builds no model client for it.

The store keeps what it read until the store changes: every write but a conversation's or a Claude key's moves its
version (`Store._version`; on Atlas `settings.store_version`, moved after a transaction commits), and
a kept read is keyed by its whole query, the reader's scope included. A new write primitive moves the
version too, or reads go stale; so does a hand edit in Atlas: add 1 to `store_version` after it. Lists read items without `text`, `table` and `steps` (`brief=True`) and
the links as the ids each item names (`Store.named`): Atlas sends about 90 KB/s to WDB.

## Processing

`wdb_process.process` runs read → describe → passages → things and links, then the gate's `ready`
or `fail`; a failure states what to fix (an untidy table says how). A call WDB's AI service refuses
(`wdb_process.refused`: a 4xx other than 408/409/429) fails the item too; any other error is raised
for the queue to retry, until `process(..., last=True)` on its last attempt fails it. Claude calls go through the
unified `Claude` Protocol (`wdb_process.claude`: `LiveClaude` with `fallback=True` and `ReplayClaude`), Voyage
through `Embedder`. Every stored link keeps its quote, basis (`extracted`/`inferred`), model and
rule version; a curated link (T24, made by `extract.curated_link`, kept by `Store.put_curated_link`) keeps its note, author and date instead,
joins only things every reader of its item may read (`Store.linkable`; the store raises `ValueError`
otherwise), and is never replaced by reprocessing or moved
by an undone merge; the format-blind check (`extract.format_blind`) and matching on arrival (`things`:
code, then a known name, then Claude) run before anything is stored. An admin's merge of two things
(`Store.merge_things`, T51) moves everything to the kept one, curated links included, and only
between things the same readers read (`Thing.readers`); its log entry is what undoes it.
