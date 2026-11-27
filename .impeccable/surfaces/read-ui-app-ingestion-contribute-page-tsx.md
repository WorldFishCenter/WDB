---
version: 1
slug: "read-ui-app-ingestion-contribute-page-tsx"
primary_target: "read-ui/app/(ingestion)/contribute/page.tsx"
related_targets: ["read-ui/app/(ingestion)/curate/page.tsx"]
---

# Contribute and Curate (read-ui write side) — surface brief

Scope: `/contribute` and `/curate`, every state of a contribution (drafting, to check, sent back,
with the curators, being published, live), adding a file, the curator's sign-off and send-back,
and the maintainer's build handoff. Visitor mode: **Operate**. Inherits the Annotated Paper world
(DESIGN.md) and the shared header.

Audience and job: contributors (occasional WorldFish staff who need guiding, plus regular data
stewards who need speed) add a file, read the note the system drafted, fill its gaps and send it
to the curators; a small team of curators reviews and signs off or sends back; only the maintainer
hands the signed-off queue to the pinned graph build. Constraint: the gate is server-side; the UI
never fakes a transition, and the drafted note stays faithful to the protocol templates.

Memorable moment: the draft's placeholders shown as dashed "To fill in" gaps, with "N gaps left"
next to the send button.

Unresolved: whether sending with gaps left should be blocked (today it only warns); deep links to
one contribution.

## Direction contract

THESIS: A contribution is a card that moves left to right across four stages, so anyone sees at a
glance where each file is and whose turn it is; opening a card shows its note to check and one
clear next action. It refuses the stacked panels, seven-state tracker and system jargon of the
old pages.

OWN-WORLD: The Annotated Paper: white page, hairline rules, grey ground for the stage columns,
white cards, Public Sans for the board, Source Serif 4 for the note in the drawer. Ochre and dashed
only for gaps still to fill in; green for done; ink for the column and button that is yours.

STORY: The visitor understands the journey (Added, Note checked, Curator sign-off, Live), sees
what needs them, fills the gaps the draft left, sends it on, and later sees it go live; a curator
sees what is waiting for review and signs it off or sends it back with a reason.

FIRST VIEWPORT: Shared header. A serif page title with one sentence on the journey and an
"Add a file" button at right. Four equal grey columns (Your turn, With the curators, Being
published, Live on Contribute; With contributors, To review, Being published, Live on Curate), the
viewer's own column headed in ink. Opening a card slides a ~720px drawer from the right over a
scrim: file title, the 4-step journey, one sentence of what to do, the note with gaps, a sticky
action bar with the gap count and the primary action.

FORM: Board by stage, position 7 on the ordered list, dealt by the roll and chosen by the user.
seed:22777d080c34c362

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
