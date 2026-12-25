# `wdb_api` — the web app's HTTP backend

A thin **FastAPI** service over answering ([`wdb_answer.answer`](../wdb_answer/__init__.py)) and the
item endpoints. It sends the whole §6 answer ([`RouterAnswer`](../wdb_contract/contract.py)) in its
wire form ([`wdb_contract.wire`](../wdb_contract/wire.py)) — **dropping nothing** the contract carries
and **adding nothing of its own**. Every endpoint but
`/health` and the queue's call need a signed-in user's Clerk session token ([`auth.py`](auth.py)). Runs
locally and on Cloud Run ([RUNNING.md → Deploy](../RUNNING.md#deploy)).

## Endpoints

| Method & path | Body | Returns |
| --- | --- | --- |
| `POST /conversations` | `{message?, text?}`, `{message?, file_name, file_data}` (base64) or `{message?, item}` (an idea): a message, a draft, or both | the new conversation `{id, title, document, document_name, item, created, turns}` with its first turn; 422 with neither, 413 above 200,000 characters or 20 MB |
| `POST /conversations/{id}/turns` | the same | the turn `{message, asked, reply, brought, at}`; 409 for a second draft |
| `GET /conversations?q=` | — | the caller's conversations `[{id, title, created, turns, draft, pinned}]`, pinned first, then newest; `q` keeps those whose title or messages hold every word |
| `GET /conversations/{id}` | — | the conversation; 404 for anyone but its owner, admins included |
| `PATCH /conversations/{id}` | `{title?, pinned?}` | rename or pin; the conversation |
| `DELETE /conversations/{id}` | — | 204; the conversation is gone for good |
| `POST /conversations/{id}/turns/{n}/feedback` | `{rating: "up" \| "down", reason?}` | the turn with its `feedback`; from now on an admin reads this turn (and only it) |
| `DELETE /conversations/{id}/turns/{n}/feedback` | — | the turn, its rating withdrawn |
| `GET /conversations/{id}/turns/{n}/export?format=` | `text` (default), `markdown`, `docx` | the answer or reply with its numbered sources at the end (`export.py`) |
| `GET /feedback` | admin | every rated turn, newest first: `{conversation, turn, message, asked, reply, at, feedback}`, never the owner, title or draft |
| `PATCH /feedback/{id}/{n}` | admin, `{scorecard}` | flag a rated turn to add to the scorecard (a flag only) |
| `GET /claude-key` | — | the caller's own Claude API key (T58) as `{hint, added}`: its last four characters and when, never the key; both null without one |
| `POST /claude-key` | `{key}` | keep it once Anthropic accepts it (replacing the one before); `{hint, added}`; 422 when Anthropic refuses it |
| `DELETE /claude-key` | — | 204; WDB forgets it |
| `GET /health`  | — | `{status, version, backend: "live"\|"replay"\|"off", cost_tracking}` |
| `GET /cost` · `/cost/report` | — | model calls and cost since startup, per turn, never its text (JSON · text) |

**WDB picks the tools for each message** (architecture §7.1). A draft brought with it gets what the
knowledge base holds on the draft, then a consultation turn on the message (the opening question when
there is none): `asked` are the `RouterAnswer`s in wire form, `reply` `{parts: [claim \| {type:
"advice", text}], unanswered, unanswered_detail}`, `brought` the draft's name. A conversation's first
message with no draft is answered exactly as `wdb_answer.answer` answers it: `asked` holds that one
`RouterAnswer` and `reply` is `{}`. Any later message is a consultation turn.

Claude answers on the caller's own API key (T58, [`claude_key.py`](claude_key.py)): without one,
`POST /conversations`, its turns and `POST /items` answer 409 saying where to add it, and a key
Anthropic refuses while answering (wrong, or out of credit) answers 400 saying so.

### Adding and reviewing ([`items.py`](items.py))

Signed in like the rest. Who may open an item is `wdb_store.scope.item_access` (an unknown id and one
you may not open are both 404); every state change is `wdb_store.gate.apply`.

| Method & path | Who | Does |
| --- | --- | --- |
| `POST /items` | anyone | add a `file` (name, hash, size, origin → an upload URL), a `link` (fetched here; public addresses only), a `note` or an `idea`; `share` defaults to false |
| `POST /items/{id}/uploaded` | owner | the browser finished uploading: process it |
| `GET /items` | anyone | your own items, in every state you may open them, one page at a time; the same `q`, filters, `sort`, `offset` and `limit` as `/library` |
| `GET /library` | anyone | every item you may read (`scope_filter`, both scopes): `q` (every word, case and accents aside, in the title, the summary or the names of the things it names), `type`, `place` (a thing's id), `owner`, `since` (`week`, `month`, `older`: when it was added), `sort` (`newest`, `oldest`, `connected`: most things named), `offset`, `limit` (≤ 100); returns the page, the `total` and each filter's choices with counts |
| `GET /overview` | anyone | the Overview (T30): the items `/library` would list for the same `q` and filters, counted by `type`, by the `places` and `topics` they name (a thing's id, name and count) and by the day `added`; counting only, no model call |
| `GET /search?q=` | anyone | Search everywhere: the best few items and things you may read and your own conversations (title or your messages), the name itself first; `total_items` counts every item that matches |
| `GET /items/{id}` | owner, admin, anyone for an organisation item | the item, its links, the things they name (never `owners`), its merges (owner and admin), and what you `can` do |
| `PATCH /items/{id}` | owner (private, pending, returned), admin (pending, org) | edit title, summary, kind |
| `POST /items/{id}/share` · `approve` · `return` · `retry` | owner · admin · admin (`note` required) · owner | one gate move; `retry` reads a failed item again |
| `GET /review` | admin | pending items, oldest first |
| `POST /requeue?minutes=60` | admin | read again the items left being read for over `minutes` |
| `GET /graph` | anyone | the map (T40): the things and links you may read (`scope_filter`, both scopes), each thing with the items that mention it, and those items' title and kind |
| `GET /items/{id}/things?q=` | who may edit the item | things a curated link on it may join (every reader of the item may read them); no `q`: the item's own |
| `POST /items/{id}/links` · `PATCH /items/{id}/links/{link}` | who may edit the item | add or change a curated link: `subject`, `relation`, `object`, `note` (T24); the format-blind check applies |
| `DELETE /items/{id}/links/{link}` | admin; who may edit the item, for a curated link | remove a link |
| `POST /merges/{id}/undo` | admin | the mention becomes its own thing again |
| `POST /tasks/process/{id}` | the queue only | process the item (below) |

Processing goes on the Cloud Tasks queue when `WDB_TASKS_QUEUE` is set: the queue calls
`POST /tasks/process/{id}` with a Google identity token for `WDB_TASKS_SA`, audience `WDB_TASKS_URL`
(anything else is 401). An item is read with its owner's own Claude API key (T58), and without one it
fails saying where to add it. A call WDB's AI service refuses (a 4xx from Anthropic or Voyage other than
408, 409 or 429: no credit, a bad key) fails the item with a plain note and answers 200; any other
error answers 500, so the queue retries, and its last attempt (`X-CloudTasks-TaskRetryCount` against
`QUEUE_ATTEMPTS`) fails the item instead. No item is left being read. Without a queue it runs after the response, in this process, as a last attempt. It needs Atlas
(`WDB_MONGODB_URI`; else 503) and GCS credentials; it runs live models only when
`VOYAGE_API_KEY` and `WDB_KEY_SECRET` are set, else Replay with nothing recorded, so every new
item fails with "No recorded description".

### `RouterAnswer` shape (a turn's `asked`)

```jsonc
{
  "question": "…",
  "answered": true,                       // contract property
  "modes_fired": ["A", "B", "C"],         // modes routed-to
  "modes_grounded": ["A", "C"],           // modes that actually contributed a claim/figure
  "routes":  [{"mode": "A", "reason": "signal: which"}],
  "claims":  [{"mode": "A", "text": "…", "citations": [ /* mode-specific */ ]}],
  "associations": [{"source": "…", "relation": "…", "target": "…", "confidence": "…", "source_file": "…"}],
  "figures": [{"spec": {…}, "query": "SELECT …", "result": [{…}]}],   // Mode C only
  "unanswered": ["… — reason no mode could ground it"],
  "verdict": "GROUNDED",                  // or VERIFIED_NEGATIVE / UNGROUNDED
  "unanswered_detail": [{"part": "…", "mode": "B", "code": "NO_COVERAGE", "detail": "…", "text": "…"}]
}
```

A claim's `citations` keep each mode's **native artifact**, named by its `type`:

- **A** — `{type, source_file, item, title, note, subject, relation, object, confidence}` — the link; `note` is its quote.
- **B** — `{type, source_file, item, title, location, quote}` — where in the item, and the verbatim quote.
- **C** — `{type, source_file, item, title, sql, result[], grain, assumptions[]}` — the query, its rows, what one row is and what it assumed.

Honesty survives serialization: an `unanswered` entry stays in `unanswered`; a refusal returns
`claims: []` with `answered: false`; no claim ever lacks a citation.

## Run it

```bash
uv run --env-file .env uvicorn wdb_api.app:app      # see RUNNING.md for the variables
```

## Tests

```bash
uv run pytest wdb_api/tests      # offline (Replay), no model, no network
```
