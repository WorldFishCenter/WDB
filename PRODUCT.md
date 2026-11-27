# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Researchers and scientists** at WorldFish: know the domain, want an answer they can check and
  cite, and will open the source behind a claim.
- **Managers and leadership**: program and project leads who need a quick, trustworthy answer and
  should never have to understand the machinery (modes, graph edges, SQL) to read it.

Both are mostly non-technical readers of the answer. The data/tech team maintains the system but is
not the audience the Ask page is designed for; technical detail stays reachable, never in front.

On the write side (confirmed 2026-11-27):

- **Contributors**: any WorldFish staff adding a dataset or document occasionally (mostly
  non-coders who need guiding), plus a few data stewards who contribute regularly and need speed
  and a clear list of their items. A contributor reads the drafted note and lightly corrects it
  before approving; the technical parts (column value lists, related-file links) stay visible but
  secondary.
- **Curators**: a small team who review and sign off contributions. Only the maintainer runs the
  pinned graph build that publishes signed-off work.

## Product Purpose

WDB (WorldFish Digital Brain) is WorldFish's shared knowledge brain: one queryable graph over every
initiative's datasets, documents and notes, plus the application that answers questions from it.
Its value is the cross-initiative connections the graph surfaces, not any single file.

Success: a person asks a question in plain words and, within seconds, reads a clear answer, sees
where each part came from, and can tell what the knowledge base could not answer.

## Positioning

It answers only from committed WorldFish sources or says it cannot; it never invents. Every claim
carries its evidence in its native form: a relationship recorded in the graph, a verbatim passage
from a document, or a number computed from a dataset with its query. A general chatbot cannot
truthfully make that claim.

## Operating Context

- **Ask** (read side): a question goes to a router that dispatches it to three answer modes and
  merges what each grounds:
  - Graph facts (Mode A): relationships recorded in the knowledge graph, each stated in a source
    (EXTRACTED) or reasoned by the extractor (INFERRED, a lead rather than a fact).
  - Document passages (Mode B): a written answer synthesised only from retrieved passages, in
    Markdown, citing passages inline as `[1]`, `[2]`, … with the verbatim quote behind each.
  - Computed figures (Mode C): a number or table computed from a dataset, with the exact SQL and
    result rows, sometimes a chart.
  - Parts no mode could ground are returned as `unanswered` and must be shown.
  - A verdict distinguishes a grounded answer, a verified "no" (the graph was checked and records
    no connection), and an honest refusal (the knowledge base does not cover it).
- **Contribute** (write side): a contributor adds a file and says which initiative it belongs to;
  the system drafts the note that will sit beside it; the contributor fills the gaps the draft left,
  corrects it, and sends it to the curators. The journey reads Added, Note checked, Curator
  sign-off, Live.
- **Curate**: a curator reads each note sent to them and signs it off (the note is written to the
  knowledge-base folder and waits for the next graph build) or sends it back with a reason; only
  the maintainer hands the signed-off queue to the pinned graph build that publishes it.
- Runs locally for now (Next.js UI over a local FastAPI read API and ingestion service). The
  backend may be in Live or Replay (recorded, offline) mode.

## Capabilities and Constraints

- The UI renders exactly what the API returns. It may reformat (render Markdown, link `[n]` markers
  to their quotes, parse a triple) but never adds, removes or rewrites a claim.
- No claim without its citation; inferred links never read as stated facts; unanswered parts are
  never hidden; a verified negative never reads as missing coverage.
- Source files open read-only from a citation; binary sources (PDF, CSV) show their evidence in the
  citation itself.
- The full knowledge graph is explorable on its own, and an answer's connections can be explored
  around it.
- The contribution gate is enforced server-side; the UI never fakes a state transition.

## Brand Commitments

- Name: **WorldFish Digital Brain**, short form **WDB**. The organisation is spelled **WorldFish**.
- No binding visual identity: the earlier match to worldfish.digital (Noto Sans, Chivo, blue/teal,
  dark hero) was released by the owner for this redesign.
- Owner's direction for the redesign (2026-11-27): the current UI is too dark, too techy, messy and
  overwhelming. It must be comfortable for the eyes, clean and functional; a newcomer should
  understand at once what it is, what they can do, and read answers easily.

## Evidence on Hand

- Real answer payloads for every honesty state in `read-ui/fixtures/` (graph-only, computed with
  figure, full blend, partial, refusal, verified negative, disambiguation).
- No testimonials, usage figures or adoption claims exist; none may be invented.

## Product Principles

1. **The answer leads.** The reader sees the answer before any machinery; provenance is one glance
   away, never in the way.
2. **Honesty is legible, not loud.** Source type, inferred-versus-stated, and what was not answered
   are always visible, in plain words a manager understands.
3. **Plain language first, technical detail on request.** Modes, edge triples, SQL and node ids are
   available for checking, never the first thing shown.
4. **Connections are the point.** Cross-initiative links are what WDB adds over a search box; show
   them calmly, as a readable list first and a graph on demand.

## Accessibility & Inclusion

Long reading sessions on laptops: comfortable contrast, readable body size, WCAG 2.2 AA, keyboard
reachable, reduced motion respected. Colour is never the only carrier of an honesty signal.
