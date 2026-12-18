---
version: 1
slug: "read-ui-app-page-tsx"
primary_target: "read-ui/app/(chat)/page.tsx"
related_targets: ["read-ui/components/chat/Thread.tsx", "read-ui/app/(chat)/layout.tsx"]
---

# Ask page (read-ui) — surface brief

Scope: the Ask page, since T32 the one conversation window (`/` and `/c/[id]`: side list, thread
of entries, docked composer; DESIGN.md, Conversation window and The Notebook Rule), in its idle,
loading, answer, reply, refusal and error states, plus the shared
shell and tokens that Contribute and Curate inherit (their own brief:
`.impeccable/surfaces/read-ui-app-ingestion-contribute-page-tsx.md`). Visitor mode:
**Operate** (a working tool), with the answer column held to **Read** standards.

Audience and job: WorldFish researchers and managers ask a question in plain words and read a
grounded answer; researchers check and cite the evidence, managers read the answer and trust what
it says it could not answer. Constraint: render exactly what the API returns (reformat, never
rewrite), keep every honesty signal visible in plain words.

Memorable moment: the cited quote sitting in the margin beside the sentence that cites it.

Unresolved: whether a references list is wanted for printing/citing; a mobile pass beyond the
inline-note fallback.

## Direction contract

THESIS: The answer is set as a short annotated research note, a serif reading column whose numbered
references open their verbatim quote in the margin beside the line that cites them. It refuses the
dark "AI brain" dashboard and the chat-bubble answer engine with a sources carousel.

OWN-WORLD: White page, near-black ink #1D2125, hairline rules #E4E6E8. Source Serif 4 sets the
question and the answer prose; Public Sans sets the shell, labels, data and controls. Colour does
three jobs only, always with words: reference blue #2B4C8C for document passages, table green for
computed data, slate violet for graph links; inferred links are ochre and dashed; not-found is a
grey ellipsis.

STORY: The visitor sees at once what WDB is and what to ask; reads the answer like a paper; checks
any sentence against its quote without leaving the line; sees what the knowledge base could not
answer; opens connections, and the graph, only when they want them.

FIRST VIEWPORT: Slim white top bar: wordmark left, Ask / Contribute / Curate / Explore graph, a
compact question field right. Below, three columns: a ~200px sticky outline ("In this answer" with
counts and the plain-words symbol key), a 680px serif column (the question as title, the coverage
line under it, computed figure, written answer), a 300px margin holding the quotes for the visible
references. (Adapted from 240/340 at build: the three columns and gutters must fit a 1366-1457px
laptop with page padding; the reading column keeps its full 680px.)
Idle: the same column holds a serif title, a one-paragraph explanation, the question field and
example questions.

FORM: The Annotated Paper, position 1 on the ordered list (IMPECCABLE'S PICK, chosen by the user
over the rolled direction). seed:d61ddbeb96b8c502

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
