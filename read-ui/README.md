# `read-ui` — the WDB web app

A local **Next.js + SCSS** app over the API ([`wdb_api`](../wdb_api)), behind Clerk sign-in.

- **Ask (`/`, `/c/[id]`)** — the one conversation window: your conversations in a side list, the
  thread as a notebook of entries, each headed by your words. A question's answer is set as a short
  **annotated paper**: the written answer in a reading column, each numbered reference's verbatim
  quote in the margin beside the line that cites it, any computed figure with its query and rows,
  and the connections behind the answer, with the answer's own links drawn as a graph one toggle
  away. A draft (attached, dropped, pasted or an idea's **Consult about this**, `/?about=<id>`) gets
  replies whose cited sentences carry their sources in the margin and whose advice is set apart.
  `/?q=…` starts a conversation with that question. Every reference opens its item. Under each
  answer: **Copy**, **Markdown**, **Word** (the server's export) and a thumb up or down with an
  optional reason; the side list searches, and a conversation is renamed and pinned from its bar.
- **Map (`/map`)** — the knowledge base a reader may see, from `GET /graph`: things coloured by
  category in clusters (Louvain, `lib/mapData.ts`) drawn as named sheets, with clusters, bridges,
  thin clusters and unlinked things in the panel, a thing's links, quotes and items, **Ask about
  this** (`/?q=…`), and a list view of the same data.
- **Library (`/library`)** — every item a reader may see, from `GET /library`: searched, filtered
  (type, place, who added it, when) and sorted (newest, oldest, most connected) on the server, a page
  at a time; `/library?q=…` starts with a search.
- **Search everywhere** — the top bar's search box, or Cmd+K / Ctrl+K on any page: items, things and
  the reader's own conversations from `GET /search`, moved through with the arrow keys; a thing opens
  on the Map (`/map?thing=<id>`).
- **Add (`/add`), item pages (`/items/[id]`), Review (`/review`)** — adding, reading and reviewing
  items (below).
- **Feedback (`/feedback`, admins)** — the rated turns from `GET /feedback`, each alone, with **Add
  to the scorecard**.

Its whole job on the Ask page is to make the system's **honesty legible** — exactly what the API
returns, nothing added:

- **Every part shows its evidence type** in plain words and one colour each — *from documents*
  (a quoted passage), *computed from data* (the SQL + result rows), *connections* (the relationship
  and the item that states it).
- **Inferred links are marked distinctly** (ochre, dashed, the word "Inferred") — an inferred link
  never reads as a stated fact.
- **What was not found comes first** — `unanswered` parts sit above the answer, never in a footer.
- A **full refusal** renders as an honest "the knowledge base doesn't cover this", and a verified
  negative as a checked "no", never a blank screen or a fabricated-looking answer.

Mode B's Markdown is rendered (headings, lists, tables) and its `[n]` markers become passage
markers; the reformatting helpers in [`lib/answerFormat.ts`](lib/answerFormat.ts) only re-shape
text and fall back to the raw claim when the shape is unexpected. The visual system lives in
[`styles/tokens.scss`](styles/tokens.scss) and is documented in [`DESIGN.md`](../DESIGN.md).

## Run it (local)

```bash
uv run --env-file .env uvicorn wdb_api.app:app   # from the repo root → http://127.0.0.1:8000
cd read-ui && npm install && npm run dev         # → http://localhost:3000
```

Keys and the API address go in `.env.local` (see [`.env.local.example`](.env.local.example) and
[RUNNING.md](../RUNNING.md)).

## How it connects to the API

The browser never calls the API cross-origin. Same-origin route handlers forward the request with
the user's Clerk session token:

| Route | Proxies to | Purpose |
| --- | --- | --- |
| `GET /api/health` | `GET {WDB_API_URL}/health` | backend (live / off) + reachability |
| `/api/core/[...path]` | `{WDB_API_URL}/…` | conversations ([`lib/conversations.ts`](lib/conversations.ts)), items, review and merges ([`lib/items.ts`](lib/items.ts)), the Library and Search everywhere ([`lib/search.ts`](lib/search.ts)) |

## Built against the real contract

The renderer targets **actual** JSON captured from the API, saved in [`fixtures/`](fixtures) — one
file per state the UI must handle. `/preview` renders them with no backend running:

| Fixture | Exercises |
| --- | --- |
| `markdown_blend.json` | a live answer: Mode B Markdown with `[n]` markers, a computed figure, 104 associations |
| `single_mode_a.json` | Mode A only — graph-fact claims + associations |
| `quantitative_c.json` | Mode C — a scalar claim **and a figure** (bar chart + SQL + rows) |
| `blended_abc.json` | all three citation shapes at once + EXTRACTED/INFERRED edges |
| `partial_blend.json` | some grounded, some `unanswered` in one answer (`answered: true`) |
| `refusal.json` | a full honest refusal (`answered: false`) |

The TypeScript types in [`lib/contract.ts`](lib/contract.ts) mirror these shapes.

## Add and review

| Route | Who | What it does |
| --- | --- | --- |
| `/add` | everyone | add a file, link, note or idea, private unless "Share with the organisation" is ticked; your items below, with the Library's search and sort |
| `/items/[id]` | the owner, admins, anyone once in the organisation | summary, kind, state, what it is about and the connections it states, with quotes; the owner edits and shares; an admin reviewing it approves, returns with a reason, removes wrong links and undoes wrong matches |
| `/review` | admins | items waiting to join the organisation |

A file goes from the browser straight to storage through an upload session the API opens for it.
