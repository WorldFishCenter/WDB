# WDB — WorldFish Digital Brain

![Version](https://img.shields.io/badge/version-0.0.5-blue) · [CHANGELOG](CHANGELOG.md)

A shared Graphify knowledge graph for the WorldFish Digital Brain (WDB). This README is the **practical
guide** to adding material; the complete, authoritative rules live in **[PROTOCOL.md](PROTOCOL.md)** —
when in doubt, that file wins.

> **⚠️ Current state (December 2026):** since the knowledge base was separated from the
> application (PR #23), `knowledge_base/` is **not in git**, so the steps below that commit
> knowledge-base files or open a pull request for them don't apply right now. Send new material to
> the maintainer, who adds it and rebuilds. The web contribution flow that replaces these steps is
> planned in [docs/platform-roadmap.md](docs/platform-roadmap.md).

> **📐 Full rules:** [PROTOCOL.md](PROTOCOL.md) is the single source of truth (placement, naming, tidy
> data, context notes, supersession, build/maintainer reference). This README states each rule briefly
> and links into it.
>
> **🧑‍💻 Not a coder?** [USER_GUIDE.md](USER_GUIDE.md) is this same protocol, click by click, with
> screenshots.

### 🧠 The knowledge graph

> **The graph is not in this repository.** WDB ships as the *system*; the knowledge base it
> reads — datasets, papers, notes and the built graph — stays private and is `.gitignore`d.
> You supply your own `knowledge_base/` (see [PROTOCOL.md](PROTOCOL.md) §3 for the shape), and
> the build renders your own `graph.svg`, `graph.html` and `GRAPH_REPORT.md` into it.

*Once built, `GRAPH_REPORT.md` is the readable view of your graph — each colour a community.* **Interactive version:** clone the repo and open **`graphify-out/graph.html`** in any browser (GitHub serves `.html` as raw source, so the live graph is local-only).

## What this is

Graphify points at a folder and builds a queryable knowledge graph instead of grepping files. A build
produces, in `knowledge_base/graphify-out/`: `graph.html` (interactive), `GRAPH_REPORT.md` (key concepts + suggested
questions), and `graph.json` (the full graph). Code is parsed locally; docs/PDFs/images go to the
model for semantic extraction; relationships are tagged `EXTRACTED`/`INFERRED`/`AMBIGUOUS`. It is *not*
filename matching — it connects what your files make **explicit** (see [PROTOCOL §8](PROTOCOL.md#8-how-graphify-extraction-works)).

**Who runs what.** Contributors self-check with **`/curate`** (placement, naming, context note) and
**`/enrich`** (table shape + value domains) before opening a PR. **Only the maintainer runs the build
(`/graphify`)** and commits `knowledge_base/graphify-out/`. One build owner keeps the shared map conflict-free
([PROTOCOL §1](PROTOCOL.md#1-roles-and-the-single-builder-rule)). This repo runs on **Claude Code**.

## Add something — the protocol in 7 steps

Full detail for each step is in [PROTOCOL §2](PROTOCOL.md#2-the-contribution-protocol).

1. **Sync & branch** — pull `main`, branch `yourname/short-topic`.
2. **Pick the initiative folder** — group by initiative, not file type ([§3](PROTOCOL.md#3-project-first-placement)). Unsure? **Ask the maintainer.**
3. **Add the file, named by the rule** — `lower_snake_case`, descriptive, year/region when they apply ([§4](PROTOCOL.md#4-naming)). Tables must be **tidy** — one header row, wide or long ([§5](PROTOCOL.md#5-tidy-data)).
4. **Write its context note** — required for every dataset/PDF/document. Run **`/curate`** to draft it; name it by replacing the extension with `_dict.md` (tables) or `_context.md` (else). Fill every section — especially **Related files** ([§6](PROTOCOL.md#6-context-notes)).
5. **Validate tables with `/enrich`** — gates the shape and fills the `## Columns` value domains.
6. **Commit source files only** (never `graphify-out/`), then open a **pull request**.
7. **Maintainer rebuilds** — `/graphify knowledge_base --update` after merge. *(Contributors never build.)*

The map below covers every path: adding a file, writing a note, sharing a link, or updating/superseding something already in the brain ([§7](PROTOCOL.md#7-recording-updates-and-supersession-over-time)).

```mermaid
flowchart TD
  S{"What are you doing?"}
  S -- "Adding a new file" --> A[Add file to its initiative folder]
  S -- "Writing an idea, overview,<br/>or timeline / note" --> N["Write the note in plain English<br/>(overviews & satellites use Template C)"]
  S -- "Sharing a URL" --> L["Tell the maintainer — don't commit a URL"]
  S -- "Updating / superseding<br/>something already in the brain" --> U["Append ## Updates + a superseded_by<br/>link to its companion note (or /curate)"]

  A --> B["/curate — place, name,<br/>draft the context note"]
  B --> C{"Tabular?<br/>(.csv / .xlsx)"}
  C -- "no (PDF, doc, image)" --> G[Commit source files only → open PR]
  C -- "yes" --> D["/enrich — 1) gate the shape<br/>2) fill value domains into the note"]
  D --> E{Tidy wide or long?}
  E -- "no" --> F[Reshape the table → re-run /enrich]
  F --> D
  E -- "yes" --> G
  N --> G
  U --> G
  L --> Z([Maintainer adds it])
  G --> H["Maintainer rebuilds:<br/>/graphify knowledge_base --update"]
```

### What am I adding?

| What you're adding | Context note |
|---|---|
| Dataset / spreadsheet (`.csv`, `.xlsx`) | **Required** — [Template A](PROTOCOL.md#template-a--tabular-data-csv-xlsx) (`…_dict.md`); run **`/enrich`** |
| Report / paper / document (`.pdf`, `.docx`, `.md`, `.txt`) | **Required** — [Template B](PROTOCOL.md#template-b--everything-else-pdfs-docs-images-audiovideo) (`…_context.md`) |
| Image / diagram / audio / video | Required if it carries information — Template B |
| External link / online paper / repo | Don't save a URL — tell the maintainer (`/graphify add <url>`) |
| A topic / whole-initiative overview | Standalone `_about.md` — **[Template C](PROTOCOL.md#template-c--initiative-overview-_aboutmd)**, the **living current-state node** ([§6](PROTOCOL.md#6-context-notes)) |
| A timeline / history / roadmap / design note | An aspect `_about.md` **child** of the hub ([satellite rules](PROTOCOL.md#initiative-perspective-docs-satellites--the-canonical-name)) — use the project's one **canonical name** and link up to the hub |
| An idea / observation | The note *is* the content: `idea_<topic>.md` |

### Context notes — the quality lever

Each note turns a lone file into a connected node; **`## Related files`** is where you hand the graph
its edges (list real siblings and **cross-link across initiatives**). Write `## Summary` and
`## Key concepts` so each sentence stands on its own, naming its subject by the project's **one
canonical name** ("Peskas", not "the platform" or a pronoun) — a line that reads well out of context
also retrieves and resolves well. Copy the **canonical templates +
worked examples** from [PROTOCOL §6](PROTOCOL.md#6-context-notes). Skeletons:

```markdown
# Data dictionary: <file>.csv           |   # Context: <file>.pdf
## Summary                              |   ## Summary
## Grain      (what one row is: /enrich)|   ## Key concepts / entities
## Columns    (value domains:  /enrich) |   ## Related files
## Related files                        |   (## Updates — only when superseded; see §7)
## Notes / caveats                      |
```

A whole-initiative overview instead uses **[Template C](PROTOCOL.md#template-c--initiative-overview-_aboutmd)** — a lighter *living-node* scaffold (proper-name
title, one-line identity, `## Related files`), not these frozen-snapshot notes ([§6](PROTOCOL.md#6-context-notes)).
Extra perspective docs on a project (timeline, history, roadmap, design notes) are **aspect `_about.md`
children** of that hub — [satellite rules](PROTOCOL.md#initiative-perspective-docs-satellites--the-canonical-name):
refer to the project by its **one canonical name**, anchor to the hub, and leave cross-initiative links to the hub.

Keep a table's **shape** (wide/long) and any **tooling/provenance** *out* of the note — that's habit 4,
and it's why the graph stays clean ([§6](PROTOCOL.md#6-context-notes)).

### Updating something already in the brain

Notes are **frozen snapshots** of when a file was added — so when knowledge changes you **append**, you
don't rewrite. The current state of an evolving project lives in its **living `<initiative>_about.md`**
(kept up to date in place). On a now-dated note, add a `## Updates` line and point `## Related files` at
the current version with `superseded_by`. A **rough or relational date is fine** ("~2026", "since the
2025 paper") — never invent one. Tell **`/curate`** what changed and it makes the edits. Full spec:
[PROTOCOL §7](PROTOCOL.md#7-recording-updates-and-supersession-over-time).

### Before you open the PR

- [ ] Correct **initiative folder**; **`lower_snake_case`** descriptive name
- [ ] Ran **`/curate`**; tables are **tidy** and passed **`/enrich`**
- [ ] **Context note** present, every section filled; **Related files** lists real siblings (+ a cross-initiative link)
- [ ] Only **source files** staged (nothing under `graphify-out/`); on **my branch**, opening a **PR**

## Setup (one-time, each team member)

Install **Claude Code** (VS Code extension, desktop app, or CLI) and Graphify so you can run `/curate`
and `/enrich`. You will **not** build the graph.

```bash
uv tool install graphifyy     # recommended (or: pipx install graphifyy / pip install graphifyy)
graphify install              # register the /curate and /enrich skills with Claude Code
```

Optional extras by file type: `graphifyy[pdf]`, `graphifyy[office]` (`.docx`/`.xlsx`),
`graphifyy[video]`, or `graphifyy[all]`. (Non-coders: [USER_GUIDE.md](USER_GUIDE.md) walks this through
click by click. Windows/PowerShell: drop the leading `/` where your shell needs it.)

## For maintainers

Building, model pinning + provenance (`BUILD_INFO.md`), git hygiene, `.graphifyignore`, external
sources, and the reference layout are all in
[PROTOCOL §9–10](PROTOCOL.md#9-maintainer-and-build-reference). Operator rules for the build itself
(model pin, the format-blind extraction guard, standard vs `--mode deep`) live in
[CLAUDE.md](CLAUDE.md).

---

Graphify is open-source (MIT): **[graphifylabs.ai](https://graphifylabs.ai/)** · source & issues:
**[github.com/safishamsi/graphify](https://github.com/safishamsi/graphify)** · PyPI: `graphifyy`.
