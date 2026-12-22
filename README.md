# WDB — WorldFish Digital Brain

![Version](https://img.shields.io/badge/version-1.1.0-blue) · [CHANGELOG](CHANGELOG.md)

One place to ask questions across all of WorldFish's initiatives: their datasets, documents, notes
and ideas. You add material in the web app; WDB reads it, finds what it is about and how it
connects to everything else, and answers questions only from what you are allowed to see, with
every part of an answer citing its source. What the knowledge base does not cover is said plainly,
never filled in.

**Using it:** [USER_GUIDE.md](USER_GUIDE.md) · **In Claude:** [WDB_IN_CLAUDE.md](WDB_IN_CLAUDE.md) ·
**Running it:** [RUNNING.md](RUNNING.md) ·
**How it works:** [docs/architecture.md](docs/architecture.md) · **Plan and status:**
[docs/platform-roadmap.md](docs/platform-roadmap.md)

## How it works

1. **Add** a file (PDF, Word, Markdown, or one table as `.csv`/`.xlsx`), a web link, a note or an
   idea at `/add`. It is private to you unless you share it with the organisation.
2. **WDB reads it**: Claude describes it (its type, such as report, dataset or code repository, title, summary, and for a table what each column
   means), cuts it into searchable passages, and extracts the **things** it is about (projects,
   places, species, datasets, people…) and the **links** it states between them, each with the
   quote that states it. A new thing is matched to one already known, so each real-world entity is
   one thing.
3. **An admin reviews** shared items at `/review`: approve, return with a reason, remove a wrong
   link, undo a wrong match. Approved items join the organisation's knowledge.
4. **Ask** a question at `/`. WDB answers in up to three ways, and each part cites the item it
   came from:
   - **Connections** between things, from the links (Mode A);
   - **Passages** quoted from documents (Mode B);
   - **Numbers** computed from a dataset with one SQL query, shown with its rows (Mode C).

   In the same conversation you can bring your own draft or idea and talk it through; it is never
   cited or stored.
5. **Map** shows how the knowledge you may see is structured: clusters, bridges, isolated things.

## The code

| Package | What |
|---|---|
| [`wdb_store/`](wdb_store) | items, passages, things, links and settings on MongoDB Atlas; files in GCS; the item states and the one scope filter |
| [`wdb_process/`](wdb_process) | reading an item: text and tables, description, passages and embeddings, things and links |
| [`wdb_answer/`](wdb_answer) | answering: routing, connections (with the cite-check), passages, numbers |
| [`wdb_contract/`](wdb_contract) | the answer shape every part shares |
| [`wdb_api/`](wdb_api) | the FastAPI service the web app calls, with Clerk sign-in |
| [`wdb_mcp/`](wdb_mcp) | the Claude connector: read-only tools Claude answers from, with Clerk sign-in, and the skill with WDB's answer rules |
| [`read-ui/`](read-ui) | the Next.js web app: Ask, Map, Add, Review, item pages |
| [`scorecard/`](scorecard) | measures answering on reviewed reference questions |
| [`cost_sim/`](cost_sim) | records each model call's tokens and cost |

The knowledge itself (the files and everything WDB derived from them) is private and never in this
repository.
