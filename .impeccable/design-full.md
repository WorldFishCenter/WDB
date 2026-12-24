---
name: WorldFish Digital Brain
description: An answer set as an annotated research note, every part carrying its source.
colors:
  paper: "#ffffff"
  ground: "#f7f7f8"
  track: "#efeff1"
  ink: "#18191b"
  ink-2: "#34363a"
  ink-3: "#4b4e54"
  ink-muted: "#5e6168"
  ink-faint: "#6f727a"
  rule: "#ececee"
  rule-strong: "#dcdde1"
  rule-input: "#cfd1d6"
  doc: "#2b4c8c"
  doc-bg: "#eef2f9"
  doc-rule: "#c5d1e8"
  data: "#2e6b4f"
  data-bg: "#edf5f0"
  data-rule: "#bfd8ca"
  graph: "#5a4e8c"
  graph-bg: "#f1eff8"
  graph-rule: "#d3cde8"
  inferred: "#81631a"
  inferred-bg: "#fbf6e9"
  inferred-line: "#b8963e"
  missing-bg: "#f3f4f6"
  accent-strong: "#1f3a6e"
  success: "#2e7d4f"
  danger: "#b42318"
  danger-bg: "#fdf1ef"
  danger-rule: "#f1c8c2"
typography:
  display:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "36px"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.021em"
  headline:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "28px"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-0.021em"
  figure:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "48px"
    fontWeight: 650
    lineHeight: 1
    letterSpacing: "-0.02em"
    fontFeature: "tnum, lnum"
  statement:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "22px"
    fontWeight: 400
    lineHeight: 1.45
  reading:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.7
  title:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 650
    lineHeight: 1.2
  body:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "cv11, ss01"
  label:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 500
    lineHeight: 1.5
  caption:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 400
    lineHeight: 1.4
  marker:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "11px"
    fontWeight: 700
    lineHeight: 1.55
    fontFeature: "tnum"
  mono:
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "12.5px"
    lineHeight: 1.6
rounded:
  sm: "5px"
  md: "8px"
  lg: "10px"
  xl: "14px"
  pill: "999px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "5": "20px"
  "6": "24px"
  "7": "32px"
  "8": "40px"
  "9": "48px"
  "10": "64px"
  "11": "80px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 16px"
  button-primary-hover:
    backgroundColor: "{colors.ink-2}"
    textColor: "{colors.paper}"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 16px"
  button-secondary-hover:
    backgroundColor: "{colors.ground}"
  button-small:
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    height: "32px"
    padding: "0 12px"
  composer:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.xl}"
    padding: "10px 10px 10px 16px"
  draft-chip:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "8px 8px 8px 12px"
  cite-marker:
    backgroundColor: "{colors.doc-bg}"
    textColor: "{colors.doc}"
    typography: "{typography.marker}"
    rounded: "{rounded.sm}"
    padding: "0 0.35em"
  cite-marker-active:
    backgroundColor: "{colors.doc}"
    textColor: "{colors.paper}"
  inferred-tag:
    backgroundColor: "{colors.inferred-bg}"
    textColor: "{colors.inferred}"
    rounded: "{rounded.sm}"
    padding: "0 6px"
  segmented-track:
    backgroundColor: "{colors.track}"
    rounded: "{rounded.md}"
    padding: "3px"
  segmented-on:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.sm}"
    height: "26px"
    padding: "0 12px"
  not-found-box:
    backgroundColor: "{colors.missing-bg}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "16px 20px"
  nav-link:
    textColor: "{colors.ink-muted}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    height: "30px"
    padding: "0 10px"
  nav-link-hover:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink}"
  nav-link-active:
    backgroundColor: "{colors.track}"
    textColor: "{colors.ink}"
  button-danger:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.danger}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 16px"
  button-danger-hover:
    backgroundColor: "{colors.danger-bg}"
    textColor: "{colors.danger}"
  button-text:
    textColor: "{colors.doc}"
    typography: "{typography.label}"
    padding: "0"
  button-text-hover:
    textColor: "{colors.accent-strong}"
  pill:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink-2}"
    typography: "{typography.caption}"
    rounded: "{rounded.pill}"
    padding: "1px 8px"
  select:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    height: "36px"
  select-small:
    typography: "{typography.label}"
    height: "32px"
  list:
    backgroundColor: "{colors.paper}"
    rounded: "{rounded.lg}"
  list-row:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    padding: "16px 20px"
  list-row-selected:
    backgroundColor: "{colors.doc-bg}"
  board-column:
    backgroundColor: "{colors.ground}"
    rounded: "{rounded.lg}"
    padding: "16px"
  contribution-card:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "12px 16px"
  your-turn-pill:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.pill}"
    padding: "1px 8px"
  journey-step:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.caption}"
    rounded: "{rounded.pill}"
    padding: "3px 10px"
  journey-step-done:
    textColor: "{colors.success}"
  journey-step-now:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
  journey-step-back:
    backgroundColor: "{colors.danger-bg}"
    textColor: "{colors.danger}"
  gap-tag:
    backgroundColor: "{colors.inferred-bg}"
    textColor: "{colors.inferred}"
    rounded: "{rounded.sm}"
    padding: "0 6px"
  gap-field:
    backgroundColor: "{colors.inferred-bg}"
    textColor: "{colors.ink}"
    typography: "{typography.reading}"
    rounded: "{rounded.md}"
    padding: "8px 12px"
  notice:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink-2}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    padding: "16px 20px"
  notice-danger:
    backgroundColor: "{colors.danger-bg}"
    textColor: "{colors.ink-2}"
  notice-gap:
    backgroundColor: "{colors.inferred-bg}"
    textColor: "{colors.ink-2}"
  drop-zone:
    backgroundColor: "{colors.ground}"
    textColor: "{colors.ink-3}"
    rounded: "{rounded.lg}"
    padding: "32px 20px"
  drawer:
    backgroundColor: "{colors.paper}"
    width: "min(760px, 100vw)"
---

# Design System: WorldFish Digital Brain

## Overview

**Creative North Star: "The Annotated Paper"**

An answer is set as a short research note: a white page, near-black ink, hairline rules, a reading column set larger and looser than the shell, and a margin that holds each cited passage's verbatim quote beside the line that cites it. The reader reads it like a paper and checks any sentence without leaving the line. The shell around it (top bar, outline rail, labels, data, controls) works quietly in smaller type in the same face, Inter, so the reading text is never mistaken for the machinery.

Colour carries meaning, not mood. Three evidence colours mark where a claim came from (a document passage, a computed figure, a graph link), each always paired with its words; inferred links are ochre and dashed; what the knowledge base could not answer is marked with a grey ellipsis. Everything else is ink on paper. Depth comes from rules and the pale ground shelf, not from cards. The density is that of a well-set report: generous line-height in the reading column, compact 13px working type in the rails.

This world replaces the earlier dark "AI brain" dashboard, which the owner rejected as too dark, too techy and overwhelming. Contribute and Curate, the write side, live in the same world: a board of contributions by stage on the Ground tone, and a right-hand drawer that opens one contribution's note to check. The board works at the working sizes; the note reads at the reading sizes; the only colour on it marks what a person still has to fill in.

The finish bar is Linear and Notion, the reference products the owner chose: one quiet typeface, soft neutral greys, controls lifted a hair off the page, and lists framed and split by hairlines.

**Key Characteristics:**
- White paper (#ffffff) and near-black ink by default; an opt-in dark theme swaps only the colour values (The Night Paper Rule).
- One typeface, Inter (cv11, ss01), for every role; reading text is told apart by size and leading, quotes by its italic.
- Three evidence colours, each always next to its words; inferred is dashed ochre; not-found is a grey ellipsis.
- A three-column sheet: outline rail, 680px reading column, 300px margin of quotes.
- Flat page built from 1px hairlines; shadows only on what floats above the page, and a 1px lift on controls.
- Sentence-case labels throughout; no uppercase eyebrows.
- The write side is a four-stage board and a right-hand drawer; ochre and dashed marks the gaps a person still has to fill.

## Colors

Ink on paper, with three quiet evidence hues that each mean one thing.

### Primary
- **Reference Blue** (doc): document passages. The citation marker, the margin note's rule and number, the evidence-key square, links, the focus outline, the loading sweep. Doubles as the interactive accent (links, text buttons, a hovered list-row name, the selected row's doc-bg tint). Its pale tint (doc-bg) fills the citation marker and an active margin note; its rule tint (doc-rule) draws the margin note's left hairline. Deepens to **Night Reference Blue** (accent-strong) on link hover.

### Secondary
- **Table Green** (data): computed from data. The big computed figure, inline numbers, chart bars on a data-bg track, the data side-note rule.
- **Slate Violet** (graph): graph links. The relation word in a connection, graph nodes' seed border, the graph side-note rule.

### Tertiary
- **Lead Ochre** (inferred): not yet a stated fact. On the Ask page, the text of an inferred relation and the inferred tag; on the write side, a gap the draft left for a person to fill (the "To fill in" and "Check this" tags, the dashed gap field, the gap notice, a card's "N gaps" status and the drawer's "N gaps left" count). Its brighter line tone (inferred-line) is always drawn dashed. Also the Replay status dot.

### Neutral
- **Paper** (paper): the page, the top bar, panels, inputs.
- **Ground** (ground): the one shelf tone. Code, SQL, table heads, outline-link and nav-tab hover, pill fill, the graph frame, skeleton bars.
- **Track** (track): the segmented control's track and the active nav tab.
- **Ink** (ink): titles, reading prose, the primary button (Ink 2 on hover).
- **Ink 2 / Ink 3** (ink-2, ink-3): secondary prose, quotes, captions, side notes.
- **Muted Ink** (ink-muted, 6.2:1 on paper): labels, counts, nav links, metadata.
- **Faint Ink** (ink-faint, 4.8:1): placeholders and list markers only.
- **Hairline** (rule): section rules, list dividers, table rows, panel borders.
- **Strong Hairline** (rule-strong): table head rules, blockquote and side-note rules, scrollbar thumb.
- **Control Edge** (rule-input): borders of fields, selects and secondary buttons, light enough to need the Control lift shadow that sits under each.
- **Not-found Grey** (missing-bg): the fill of the "not found" box; its border is rule-strong.
- State: **success** (Live dot; on the write side a done journey step and a card's done status, with a check), **danger** with **danger-bg** (error box, Down dot, the danger button's hover, a sent-back journey step and card status) and **Error Rule** (danger-rule), the border of error notices on both sides.

### Dark theme
A reader's setting in the top bar (sun or moon button): Light, Dark, or Match this device, the default. `[data-theme="dark"]` on `<html>`, set by an inline head script before first paint (`read-ui/lib/theme.ts`), swaps only the colour values in `tokens.scss`; layout, type, shapes and every rule stay the same. Values (light → dark):
- Paper #ffffff → #161719, Ground #f7f7f8 → #1d1e21, Track #efeff1 → #232428, chosen segment (raised) Paper → #34363b, row hover #fafafb → #1b1c1f.
- Ink #18191b → #ededef, Ink 2 → #d0d1d5, Ink 3 → #b4b6bc, Muted Ink → #9c9ea5 (7:1), Faint Ink → #878a91 (5.1:1).
- Hairline → #26272b, Strong Hairline → #313338, Control Edge → #3d3f45.
- Reference Blue → #8eb0ef (bg #1a2232, rule #2d3d5c), Table Green → #6fc79e (bg #15241d, rule #264536), Slate Violet → #b0a4ee (bg #211e31, rule #3b3560), Lead Ochre → #dcb45c (bg #262014, line #a8873c), success #5fc98d, danger #f38b7f (bg #2c1816).
- Shadows deepen to black at 0.4–0.6; the focus ring is Reference Blue at 0.35. `color-scheme: dark` carries native controls, scrollbars and Clerk's menus.
- Ink-filled controls (primary button, "Your turn" pill) invert to light ink on dark paper; text on the accent is #10131a.
- The graph and Map canvases read these tokens when they paint and repaint on a theme change (`cyColors()` in `components/graph/cyConfig.ts`); the Map Key's eight hues stay the same in both.

**The Night Paper Rule.** Dark is the same annotated paper at night: near-black paper, soft white ink, hairlines that stay hairlines, evidence colours lightened only enough to keep their meaning and 4.5:1. No glow, no neon, no gradients, no new colour job.

### Named Rules
**The Three Jobs Rule.** Colour does three jobs only (document blue, data green, graph violet), and never alone: every evidence colour sits next to the words that name it. A coloured square, rule or number without its label is a defect.

**The Dashed Lead Rule.** Ochre and dashed means "not yet a stated fact", and carries exactly two meanings: on the Ask page, an inferred link (a lead, not a stated fact); on the write side, a gap the draft left that a person still has to fill. Either way it is drawn dashed (dashed underline, key line, tag border, field border, notice border, graph edge), and a solid line never carries it. An empty gap field shows its prompt in Faint Ink placeholder, not ochre, so an empty gap looks empty.

**The Map Key Rule.** The Map alone colours things by category, with eight hues of its own (people rose #d0587e, organisations cyan #0092b8, places orange #d2741c, projects blue #2f6fd0, publications olive #6f9a2a, datasets magenta #b8509f, species gold #b5862a, topics purple #7a5cc7; checked for colour-blind separation on white), mirrored in read-ui/lib/mapData.ts. They are not evidence colours and never leave the Map; every hue sits beside its category's name (the panel's category counts are the key and the filter), so the Three Jobs Rule still holds wherever an answer is read. Links on the Map are grey hairlines, inferred ones dashed ochre (The Dashed Lead Rule).

**The Claude Button Rule.** The two buttons that open Claude (Ask in Claude under the question box, and Open Claude in its dialog) are filled in a deeper Claude orange, #b4532f (#a84e2c on hover), with white text at 5.0:1, the same in both themes: the owner's choice. It marks the way out to Claude, not evidence, and never leaves those two buttons; each names Claude in its words, so the Three Jobs Rule still holds wherever an answer is read.

**The Advice Voice Rule.** In a consultation reply, what the knowledge base holds is set in the reading voice with a numbered Reference Blue marker, its source in the margin; WDB's own advice is set inline, smaller (0.86em) and in Ink 3, with no colour, rule or marker, and each run of it opens with a visible label, "WDB's advice:" in 600 Ink 2. No key explains the difference: the label says it where it applies. Ochre is never used for advice: advice is not a gap to fill.

## Typography

**Display Font:** Inter (with ui-sans-serif, system-ui), normal and italic
**Body Font:** Inter
**Label/Mono Font:** Inter for labels; ui-monospace stack for SQL and code

**Character:** One quiet sans for everything, set with Inter's cv11 and ss01 alternates (open digits, single-storey a) on the body. What a person reads (the question, the answer, quotes, the computed statement) is told apart from what a person operates by size and leading, not by a second face; quotes take Inter's italic. Loaded through next/font (variable, so 650 renders as set) and exposed as `--font-sans`.

### Hierarchy
- **Page title** (650, 26px, 1.2, -0.021em, `--wf-page-title`): the title of every page (Ask's start page, the Map, Add, Review, an item), with its lead under it (15px/1.55, Muted Ink, `--wf-page-lead`). One size, so the pages read as one app.
- **Headings** (h1-h6, 600, -0.011em, 1.2): h1 26px, h2 21px, h3 18px, h4 16px.
- **Display** (600, 36px, 1.15): kept as a token; no page title uses it.
- **Headline** (650, 28px, 1.25, -0.021em; 26px on phones): the question set as the answer's title. Refusal titles use the same voice at 24px.
- **Figure** (650, 48px, 1, tabular lining numerals, Table Green): the one number a computed section leads with, under a 2px ink rule.
- **Statement** (400, 22px, 1.45; 19px on phones): a computed claim written as a sentence.
- **Reading** (400, 16px, 1.7, 680px measure): the written answer. Headings inside it are 16px/650. The start page's one-line standfirst is set like a page lead (15px/1.55).
- **Title** (650, 16px): section heads ("Computed from data", "Written answer", "How it connects"), each with its evidence square and a 13px muted count.
- **Body** (400, 14px, 1.55): shell text, connection facts, captions of figures.
- **Label** (500, 13px): buttons, nav, segmented options, text buttons, outline links, margin notes (notes at 400); small heads at 600.
- **Caption** (12px): note locations, outline block titles, key descriptions, a list row's meta.
- **Marker** (700, 11px, tabular): the raised `[n]` passage marker.

### Named Rules
**The One Voice Rule.** One face, Inter, for every role. Reading text (questions, answers, quotes, computed statements) is set larger and looser (16px/1.7 in a 680px measure) than the 13-14px working text of labels, controls, counts and tables, and quotes take Inter's italic. No second reading or display face: size, leading and weight carry the difference.

**The Sentence Case Rule.** Labels are sentence case at 12-13px in Muted Ink, weight 500-600. No uppercase, no tracked-out small caps, no eyebrow above a heading.

**The Write-Side Voices Rule.** On Contribute and Curate, the board, cards, column heads, journey pills, buttons, labels, tables and notices are set at working sizes; the page titles (26px/650), the page lead (15px/1.55), the drawer title (26px/650), the one-sentence "to do" (18px/1.55) and the note's prose and fields (15px/1.6; the field 15px/1.5) are set at reading sizes. Copy is sentence-case plain words: no system vocabulary ("enricher", "template", "pinned model", "git") in what a contributor reads.

## Layout

The answer page is a centred grid (max 1440px, padding 48px 32px 80px): a 196px sticky outline rail (top 92px), a 56px gap, then the sheet. Every row of the sheet is its own two-column grid of a 680px reading column, a 48px gutter and a 300px margin, so the margin lines up from section to section. Sections are separated by 64px and open with a 1px hairline and 16px of air above their title.

Margin notes are absolutely positioned in the margin column at the height of the marker that cites them. `stackNotes` (read-ui/lib/answerFormat.ts) pushes each note down to clear the previous one with a 16px gap, then pulls the stack back up under the section's bottom, so notes stay in order, never overlap and never spill past their section. A passage's first marker carries the full note; its first marker in a later section gets a compact pointer back.

Responsive behaviour:
- **Below 1340px** the outline rail leaves the side and moves under the sheet as an auto-fit row of blocks (min 220px) above a hairline; the sheet becomes the single column (max 1028px).
- **Below 1080px** the margin column disappears: notes become inline, opened by tapping their marker, and side notes follow their section. The column is max 680px.
- **Below 900px** the wordmark shortens to "WDB".
- **Below 640px** page padding drops to 20px, titles shrink, the status shows only its dot.

The start page is a new conversation: it reuses the row grid with a 64px gutter: title, a one-line standfirst, the large composer and a ruled list of example questions in the column; the "what an answer contains" key in the margin (with WDB's advice as its fifth entry), which moves under the column below 1080px.

### Conversation window (Ask)
The window is the same centred 1440px frame (padding 0 32px; 0 20px on phones): a 264px side list, a 48px gap, then the thread. The side list is sticky under the top bar and scrolls on its own, with a right hairline: **New conversation** (secondary), the person's conversations grouped Today / Previous 7 days / Older under 12px/600 muted labels, each a one-line 13px row (a document mark when it holds a draft; the open one on Ground, Ink, 600; "Answering…" while a reply is on its way), and at the foot, over a hairline, the lock and "Only you can see your conversations, WDB's admins included."

The thread opens with a sticky 52px bar under the top bar (the conversation's title 15px/650, "Started … · only you can see it" in caption, **Delete** right with an inline "Delete for good / Keep it"), then the sheet (680 / 48 / 300, max 1028px): the draft shelf when there is one, then the entries. There is no key above the entries (The Words in Place Rule). Each answer opens with one muted summary line in words ("Based on 5 quoted passages and 1 recorded link."), and its sections are headed by where they come from ("From the documents", "Computed from the data", "How it connects") without counts. Under the docked composer one 12px muted line says WDB answers only from the knowledge base and a draft is never added or cited; the side list's foot says conversations are private, not even WDB's admins see them. The composer is docked under the reading column, sticky at the bottom, over a 24px fade into Paper.

Responsive behaviour:
- **Below 1400px** the side list becomes a drawer from the left (min(320px, 88vw), Overlay shadow, ink scrim at 0.28), opened from **Conversations** in the thread bar and closed by Escape, the scrim or moving to a conversation; the sheet keeps its margin.
- **Below 1080px** the sheet and the composer narrow to the 680px column and notes go inline, as on any answer.
- **Below 760px** the bar's "Started …" line goes; **below 640px** the drawer button keeps only its icon and the draft chip drops "Put it in the message instead".

Spacing is a 4px base (4, 8, 12, 16, 20, 24, 32, 40, 48, 64, 80). The top bar is 56px tall (`--wf-header-h`) and sticky; everything pinned under it offsets by that token.

### Page template
Every page that is not a window (Add, Review, an item, and the pages to come) is `Page` from `read-ui/components/page/Page.tsx`: the top bar, then a centred column (820px, or 1200px with `width="wide"`; padding 48px 32px 80px, 32px 16px 64px on phones), the title and lead, 32px of air, then the page's sections. `Section` gives each part a 16px/600 heading, an optional 13px muted line on what it holds, and 48px between sections. Lists are in one of three states, each its own component: `Loading` (a quiet ring and "Loading…"), `Empty` (a Ground box, a 15px/600 line saying what is missing and a 13px muted line on what will appear, with an optional action; never a lone icon) and `Problem` (the same box in danger tints, the server's words under its title). Ask and the Map are windows, not pages, but take the same title and lead tokens. The values live in `tokens.scss` under PAGE.

### Write side (Contribute, Curate)
The page is the same centred 1440px frame (padding 48px 32px 80px; 32px 20px 64px on phones) with a head row: title and lead left, the page's one action right (stacked below 760px). Under it the stage board: four columns of equal width, 16px apart, one per stage, each a Ground column (10px, 16px padding, min 240px tall) headed by its title, a tabular count and a one-line hint, then an 8px-gapped stack of contribution cards (six shown, then "Show all N").

Responsive behaviour:
- **Below 1100px** the board runs two columns; **below 640px** one, with no minimum column height.
- **The viewer's own column comes first in the page order at every width** (Board.tsx), so reading and keyboard order start where their work is and nothing moves after loading. On phones the columns stack in that order; on wider screens grid placement (`--c4`, or `--c2`/`--r2` in the two-by-two grid) puts each column back in its stage slot.
- The drawer is min(760px, 100vw): a full-screen sheet on phones, its padding dropping from 24px 40px to 20px.

### Named Rules
**The Shared Row Rule.** Anything that sits beside the reading column uses the sheet's row grid (680 / 48 / 300), never its own columns, so margin content aligns across the whole answer.

**The Words in Place Rule.** Meaning is said in words where it appears, never decoded from a key: an answer's summary line names what it rests on, a section head names its source, advice carries its label, a missing part sits under "Not in the knowledge base". Evidence squares only accompany those words. The one place kinds of answer are explained is the start page's "What an answer contains", before anything is asked.

**The Notebook Rule.** A conversation is a notebook of entries on one sheet, not a chat of bubbles. Each entry is headed by the person's own words (24px/650; a long message 16px/1.6 regular, folded to six lines past 600 characters) under a caption "You · time · brought <draft>", and WDB's answer or reply follows on the row grid with its sources in the margin. Entries are 64px apart over a hairline. No avatars, no tinted bubbles, no right-aligned messages; a message just sent opens at its heading, because answers are read from the top.

## Elevation & Depth

The page itself is flat: structure comes from 1px hairlines, a 2px ink rule over computed figures, and the Ground shelf for code, table heads and hovered outline links. Shadows exist only for what floats above the page or invites input.

### Shadow Vocabulary
- **Control lift** (`box-shadow: 0 1px 2px rgba(16,24,40,0.06)`, `--wf-shadow-xs`): buttons, selects and fields at rest, dropped when disabled. The chosen segment of a segmented control takes its own small lift (`0 1px 2px rgba(16,24,40,0.08), 0 0 0 1px rgba(16,24,40,0.04)`). Controls only, never a block.
- **Soft** (`box-shadow: 0 1px 2px rgba(16,24,40,0.05), 0 2px 6px rgba(16,24,40,0.05)`): the composer, graph overlay panels, and a contribution card on hover only (state, not rest).
- **Card** (`box-shadow: 0 4px 14px rgba(16,24,40,0.08)`): dropdowns such as graph search results.
- **Overlay** (`box-shadow: 0 12px 40px rgba(16,24,40,0.16)`): the source drawer, the contribution drawer and the full-graph modal, over an ink scrim (rgba(29,33,37,0.28-0.36); 0.28 on the write side).
- **Focus ring** (`box-shadow: 0 0 0 3px rgba(43,76,140,0.22)`): fields on focus-within; elsewhere focus is a 2px Reference Blue outline offset 2px.

### Named Rules
**The Flat Paper Rule.** Nothing on the sheet casts a shadow. If a block needs separation, give it a hairline or the Ground tone; shadow is reserved for drawers, modals, dropdowns and the field that asks to be typed in, plus the hair-thin Control lift under controls. The top bar is Paper at 86% with a backdrop blur (saturate 180%, 12px), so a list scrolling under it stays legible.

## Shapes

Gentle, small corners and hairline borders. Markers, tags, segmented options and inline code use 5px; buttons, fields, SQL blocks, tables, segmented tracks, nav tabs and outline links 8px; the not-found box, the error box, the graph frame and framed lists 10px; the large question field and the graph modal 14px; status dots and scrollbar thumbs are round. Evidence-key squares are 9px with a 2px corner; the inferred key is a 14px dashed line; the not-found key is an ellipsis glyph. Notes and side notes have no box at all, only a 1px left rule in their evidence tint. On the write side, cards, buttons and fields are 8px; board columns, notices and the drop zone 10px; the "Your turn" pill and journey steps are full pills; the gap tag is 5px. Gaps and the drop zone are the only dashed borders (1px dashed ochre for gaps, 1.5px dashed Control Edge for the drop zone).

## Components

### Buttons
Quiet and inky. One set for every view (read-ui/styles/_controls.scss), in two sizes only.
- **Shape:** gently rounded (8px), 1px border, 500 weight, the Control lift.
- **Regular** (36px tall, 0 16px, 14px): a form's actions (Add, Save, Edit, Share, Consult about this) and Send on the start page.
- **Small** (32px tall, 0 12px, 13px): in a row, a toolbar, a margin or the docked composer (Confirm, Send, New conversation, Ask about this, Show all).
- **Primary:** Ink fill and border, Paper text; hover turns Ink 2 (0.15s ease).
- **Secondary:** Paper, Control Edge border, Ink text; hover fills Ground.
- **Danger:** the secondary shape with Error Red text; hover gives a red border on danger-bg.
- **Focus / Disabled:** the 2px blue outline; disabled at 45% opacity, without the lift. A link set as a button is never underlined.
- **Text buttons:** 13px/500 Reference Blue, underlined 1px in Reference Blue Rule at 0.25em offset; on hover the underline goes solid and the text deepens to Night Reference Blue ("Show full passage", "How this was computed" with a rotating chevron drawn in CSS, "Delete").

### Segmented control
A 3px-padded Track (8px corners, options 2px apart), as tall as a small button (32px). Options are 13px/500 Muted Ink, 0 12px, 5px corners; the chosen one is Paper with Ink text, lifted by its small shadow. The one switch between a few choices: list / graph on connections, map / list and a thing's depth on the Map, and what to add on Add.

### Pills
A state or a fact in a row, never a control: 12px/500 Ink 2 on Ground with a 1px Hairline, fully rounded, 1px 8px ("In the organisation", "drafted by WDB"). An inferred one takes the dashed inferred-line border.

### Inputs / Fields
- **Style:** Paper fill, 1px Control Edge border with the Control lift, no inner outline; hover darkens the border to Faint Ink.
- **Focus:** border turns Reference Blue and gains the 3px blue focus ring (0.15s).
- **Select:** the field's box with one drawn Muted Ink chevron, the same in every browser: 36px in a form, 32px at 13px inside a row of text (an item's type).

### Navigation
A sticky 56px bar, Paper at 86% under a backdrop blur, with a bottom hairline: wordmark left (the WDB mark in Ink, "WorldFish Digital Brain" 14px/600 Inter; DESIGN.md, Brand), then Ask / Map / Add / Review as soft tabs: 13px/500 Muted Ink, 30px tall, 0 10px, 8px corners, 2px apart; hover fills Ground and turns Ink, the active tab sits on Track in Ink, with no underline. A status dot sits right only when the service is not working normally (Replay ochre "Recorded answers", Down red "Service offline"); a working service shows nothing. Phones keep a shorter nav label set.

### Composer
A 14px-rounded Paper field with a 1px Control Edge border and the Soft shadow; focus turns the border Reference Blue and adds the focus ring. The message is set at the reading lead (15px docked, 19px over two lines on the start page) and grows to eight lines, then scrolls. Under it, **Attach a draft** (13px/600 Ink 3 with the paper-clip icon, Ground on hover) and **Send** (primary, right). Enter sends, Shift+Enter adds a line. Below the field one 12px muted line says who sees the conversation and that a draft is never added or cited. A draft waits above the message as a **draft chip**: Ground, 1px hairline, 8px; the document icon, its name (13px/600) and size or length (12px muted), a 28px remove button, and for a long paste the link "Put it in the message instead".

### Draft shelf
The draft a conversation holds sits above the first entry on the Ground shelf (10px, 12px 16px, no border, no shadow): the document icon, "Your draft · name · N characters" (13px, the label 600 Ink), the caption "Only in this conversation: never added to the knowledge base, never cited. What WDB says about it is advice." with a link to add it (or, for an idea, to open it), and **Show**, which opens the text at 16px/1.6 in a hairlined Paper box that scrolls past 24em.

### Passage marker and margin note (signature)
The raised `[n]` marker is an 11px/700 Reference Blue numeral on a doc-bg chip (5px). Hover or an active note inverts it to blue with white. Its margin note is 13px Ink 2 with a 1px doc-rule left rule: a blue number, the source filename (600, underlined in Strong Hairline), its location in caption size, then the quote in Inter italic 14px, clamped to three lines until opened (scrolls past 22em). The active note fills doc-bg and its rule turns Reference Blue. Notes take their position without moving, so they never trail a resize.

### Computed figure
A 2px Ink rule, the 48px Table Green figure, a 15px Ink 3 caption with numbers in 600, then a "How this was computed" reveal holding the SQL (Ground, 8px, mono 12.5px) and a result table (13px, Ground head, hairline rows). Bar charts use 14px Table Green bars on a data-bg track (2px corners). Its source sits beside it as a data-tinted side note.

### Connections
Facts are a list of hairline-separated rows at 15px: entity in Ink 500, the relation in Slate Violet, the source as a muted 12px link at the row's end. An inferred relation is ochre with a 1.5px dashed underline and carries an "inferred" tag (11px/600, dashed inferred-line border, inferred-bg). The graph view sits in a 10px-rounded Ground frame (540px, 420px on phones); its Cytoscape colours mirror these tokens in read-ui/components/graph/cyConfig.ts.

### Not found and refusal
What could not be answered sits in a 10px Not-found Grey box with a Strong Hairline border, its title led by the ellipsis key and each part at 16px with a muted 13px reason. A refusal is a 24px title and a 16px lead, not an error colour.

### Source drawer
A read-only panel (up to 720px) sliding in from the right over an ink scrim (0.22s, same easing), Paper, Overlay shadow.

### Outline rail
"In this answer" (section links with tabular counts) and "Where WDB looked", each a 12px/600 muted title over 13px items; links get a Ground fill on hover.

### Stage board and contribution card (signature)
Four Ground columns, one per stage, with no border. The column head is a 15px/650 Ink 2 title (Ink in the viewer's own column), a 13px/600 tabular Muted Ink count pushed right, and a 13px muted hint. A card is a full-width Paper button (8px, 1px Hairline, 12px 16px): the filename at 15px/600 Ink on one line with an ellipsis, a 12px muted meta line, then an 8px-spaced 13px/500 Ink 3 status line toned four ways: plain; gap (Lead Ochre, 600, "N gaps"); back (Error Red, 600); done (Live Green with a check icon). Hover sharpens the border to Control Edge and lifts the soft shadow; the card whose drawer is open has an Ink border.

### "Your turn" pill
The one ink element on the board: an 11px/600 Paper-on-Ink pill (1px 8px) beside the title of the viewer's own column. Nothing else on the board is filled ink.

### Contribution drawer
A right-hand panel (min(760px, 100vw)) of Paper with the Overlay shadow over a 0.28 ink scrim, sliding in 40px with `0.24s cubic-bezier(0.22, 1, 0.36, 1)` as the scrim fades in 0.18s. Header: the 26px/650 title (the filename) with a 13px muted meta line and the close control. A scrolling body (0 40px 40px). A sticky footer above a Hairline: the 13px muted footnote on the left ("Unsaved changes", "No gaps left", or the ochre "N gaps left"), the actions on the right.

### Journey pills
Four steps in a wrapping row, 6px apart: 12px/600 pills (3px 10px) with a Strong Hairline border in Muted Ink. Done is Live Green text on a data-rule border with a check; current is filled Ink with Paper text; a sent-back current step reads "Sent back to you" in Error Red on danger-bg with a red border. Under it, the one-sentence "to do" at 18px Ink 2.

### Note sections, gap tag and gap field
Each section opens on a Hairline with 16px of air, a 15px/650 Ink head and a 13px muted help line. A gap's head carries the gap tag: 11px/600 Lead Ochre on inferred-bg, 1px dashed inferred-line border, 5px, reading "To fill in" or "Check this". Fields are Paper, 1px Control Edge with the Control lift, 8px, 8px 12px, 15px/1.5; hover darkens the border to Faint Ink, focus turns the border Reference Blue with the 3px focus ring. A gap field keeps the shape but is dashed inferred-line on inferred-bg, and its placeholder prompt stays Faint Ink.

### Column table
On a table's note, a 13px sans table: Muted Ink 600 heads over a Strong Hairline, Hairline rows, 6px 8px cells. Columns are the column name (mono 12.5px, no wrap), a description field (sans 13px, 6px 8px, min 200px, about half the width) and "Values found" in Ink 3. Scrolls sideways on phones.

### "More about…" disclosure
A `details` block opened on a Hairline: its 15px/650 Ink 2 summary is led by a 6px CSS chevron that turns 90° (0.15s) when open, with an optional 12px muted hint pushed right. It holds the secondary facts (a 140px muted-term list), the history (time in tabular muted, then the event) and the raw note in a Ground, 8px, 12.5px pre block (max 420px tall).

### Notices
A block of 15px Ink 2 text, 16px 20px, 10px corners, with an Ink bold first line. Default: Ground on a Strong Hairline. Danger: danger-bg on an Error Rule border with an Error Red head (also the offline notice and Ask-side errors). Gap: inferred-bg on a dashed inferred-line border, for "the draft left gaps".

### Add-file drop zone
A centred Ground well (10px, 32px 20px) with a 1.5px dashed Control Edge border, a muted upload icon, a 16px/600 Ink title and a 13px muted hint; hover or drag-over turns the border Ink 3 and the fill Paper. It stays in place; the files chosen (and the links sent) list below it on hairline rows: name 600, its status in words at the end (muted while waiting, a spinner while adding, Success green once added or already in WDB, Error Red when not added, with the server's reason under the name and Retry and Remove). Above the form, "What happens next" is four 13px steps on 2px top rules, the first in Ink (two columns on phones).

### List rows (Library, Review)
One framed list (`.queue`): a 1px Hairline border, 10px corners, rows split by hairlines, 16px 20px (16px on phones). The row pointed at turns #fafafb; a selected row takes Reference Blue Tint. A row is the name (15px/600 Ink, -0.006em, Reference Blue on hover), a two-line 14px/1.55 Ink 3 preview (76ch), then its meta in 12px Muted Ink; the item's type sits top right as a pill. A Library row is wholly clickable (its name's link stretched over the row); a Review row leads with its checkbox. The toolbar above sits on a Hairline, 12px clear of the list.

### Maintainer's handoff panel
At the head of the "Being published" column on Curate: a Paper panel (8px, 1px Strong Hairline, 12px 16px) of 13px Ink 3 text, the command in a 12px mono Ground block (5px), and one small button.

## Do's and Don'ts

### Do:
- **Do** set everything in Inter: questions, answers, quotes and computed statements at reading sizes (quotes in its italic), every control, label and table at the 13-14px working sizes.
- **Do** pair every evidence colour with its words: a square, rule or number in Reference Blue, Table Green or Slate Violet always has its label beside it.
- **Do** draw anything inferred in ochre and dashed, and mark anything not found with the grey ellipsis.
- **Do** keep the reading column at 680px with 16px/1.7 type, and put side content in the 300px margin of the shared row grid.
- **Do** separate blocks with 1px hairlines (#ececee) or the Ground tone, not cards and shadows.
- **Do** keep ochre and dashed for exactly two meanings: an inferred link on the Ask page, and a gap a person still has to fill on the write side.
- **Do** set write-side titles, the "to do" sentence and note prose and fields at reading sizes, and the board, cards, pills, buttons and tables at working sizes.
- **Do** put the viewer's own column first in the page order, and let grid placement return each column to its stage slot on wider screens.
- **Do** honour reduced motion; transitions are 0.15-0.22s and deliberate motion uses --wf-ease-out, cubic-bezier(0.22, 1, 0.36, 1).

### Don't:
- **Don't** bring back the dark "AI brain" look the owner rejected: glowing accents, neon or a dashboard of panels. Dark is an opt-in theme of this same world (The Night Paper Rule), never a different one.
- **Don't** let colour alone carry an honesty signal (source type, inferred, not found).
- **Don't** put a legend or key above answers that teaches colour or font codes; say the source in words where it appears (The Words in Place Rule).
- **Don't** add uppercase eyebrows or kickers above headings; labels are sentence case.
- **Don't** put shadows on blocks that sit on the page; shadows are for drawers, modals, dropdowns and the composer.
- **Don't** set a person's message as a bubble or give the conversation avatars; each turn is an entry headed by their words (The Notebook Rule).
- **Don't** use an evidence colour decoratively or for a fourth meaning.
- **Don't** set an answer as chat bubbles or show sources as a carousel; quotes live in the margin beside their line.
- **Don't** colour an empty gap's prompt ochre; the dashed ochre box marks the gap and the prompt stays placeholder ink.
- **Don't** fill anything on the board with Ink except the "Your turn" pill.
- **Don't** show contributors system words ("enricher", "template", "pinned model", "git"); write sentence-case plain words.
