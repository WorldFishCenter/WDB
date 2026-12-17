# `wdb_api` — the web app's HTTP backend

A thin **FastAPI** service over answering ([`wdb_answer.answer`](../wdb_answer/__init__.py)) and the
item endpoints. It serializes the whole §6 answer ([`RouterAnswer`](../wdb_contract/contract.py)) to
JSON — **dropping nothing** the contract carries and **adding nothing of its own**. Every endpoint but
`/health` needs a signed-in user's Clerk session token ([`auth.py`](auth.py)). Runs locally; deploy
is T23.

## Endpoints

| Method & path | Body | Returns |
| --- | --- | --- |
| `POST /answer` | `{"question": "…"}` | the serialized `RouterAnswer`, from the organisation's items and the caller's own |
| `POST /ideas/{id}/check` | — | `{item, sections: [{key, answer}]}`: `before`, `datasets`, `people`, `gaps`, each a serialized `RouterAnswer`, from what the caller may read; 404 if the caller may not open the idea, 409 if it is not an idea WDB has read |
| `POST /consult` | `{title?, text}`, `{title?, file_name, file_data}` (base64) or `{item}` (an idea) | the new conversation `{id, title, document, item, created, turns}`, its first turn the opening; 413 above 200,000 characters or 20 MB |
| `GET /consult` | — | the caller's conversations `[{id, title, created, turns}]`, newest first |
| `GET /consult/{id}` | — | the conversation; 404 for anyone but its owner, admins included |
| `POST /consult/{id}/turns` | `{"message": "…"}` | the turn `{message, asked, reply, at}`: `asked` serialized `RouterAnswer`s, `reply` `{parts: [claim \| {type: "advice", text}], unanswered, unanswered_detail}` |
| `DELETE /consult/{id}` | — | 204; the conversation is gone for good |
| `GET /health`  | — | `{status, backend: "live"\|"replay"\|"off", cost_tracking}` |
| `GET /cost` · `/cost/report` | — | model calls and cost since startup (JSON · text) |

### Adding and reviewing ([`items.py`](items.py))

Signed in like the rest. Who may open an item is `wdb_store.scope.item_access` (an unknown id and one
you may not open are both 404); every state change is `wdb_store.gate.apply`.

| Method & path | Who | Does |
| --- | --- | --- |
| `POST /items` | anyone | add a `file` (name, hash, size, origin → an upload URL), a `link` (fetched here; public addresses only), a `note` or an `idea`; `share` defaults to false |
| `POST /items/{id}/uploaded` | owner | the browser finished uploading: process it |
| `GET /items` | anyone | your own items |
| `GET /items/{id}` | owner, admin, anyone for an organisation item | the item, its links, the things they name (never `owners`), its merges (owner and admin), and what you `can` do |
| `PATCH /items/{id}` | owner (private, pending, returned), admin (pending, org) | edit title, summary, kind |
| `POST /items/{id}/share` · `approve` · `return` | owner · admin · admin (`note` required) | one gate move |
| `GET /review` | admin | pending items, oldest first |
| `DELETE /items/{id}/links/{link}` | admin | remove a wrong link |
| `POST /merges/{id}/undo` | admin | the mention becomes its own thing again |

Processing runs after the response, in this process (Cloud Tasks at T23). It needs Atlas
(`WDB_MONGODB_URI`; else 503) and GCS credentials; it runs live models only when both
`ANTHROPIC_API_KEY` and `VOYAGE_API_KEY` are set, else Replay with nothing recorded, so every new
item fails with "No recorded description".

### `POST /answer` response shape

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

A claim's `citations` keep each mode's **native artifact** (keyed by `claim.mode`):

- **A** — `{source_file, item, title, note, locator, confidence}` — the link triple; `note` is its quote.
- **B** — `{source_file, item, title, location, quote}` — where in the item, and the verbatim quote.
- **C** — `{source_file, item, title, sql, result[]}` — the query and its result rows.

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
