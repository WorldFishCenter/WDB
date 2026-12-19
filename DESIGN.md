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

<!-- impeccable:design-map -->
Name: WorldFish Digital Brain
Colors: primary: doc #2b4c8c; secondary: data #2e6b4f; tertiary: inferred #81631a; neutral: paper #ffffff; state: success #2e7d4f; primary: doc-bg #eef2f9; primary: doc-rule #c5d1e8 (+22 more in the sidecar)
Fonts: Inter, normal and italic, cv11 + ss01 (display, headline, figure, statement, reading, title, body, label, caption, marker); ui-monospace (mono)
Spacing: 1 4px, 2 8px, 3 12px, 4 16px, 5 20px, 6 24px, 7 32px, 8 40px, 9 48px, 10 64px, 11 80px
Radius: sm 5px, md 8px, lg 10px, xl 14px, pill 999px
North Star: "The Annotated Paper"
Rules:
- The Three Jobs Rule. Colour does three jobs only (document blue, data green, graph violet), and never alone: every evidence colour sits next to the words that name it.
- The Dashed Lead Rule. Ochre and dashed means "not yet a stated fact", and carries exactly two meanings: on the Ask page, an inferred link (a lead, not a stated fact); on the write side, a gap the draft left that a person still has to fill.
- (+9 more)
Elevation:
- Control lift: 0 1px 2px rgba(16,24,40,0.06)
- Soft: 0 1px 2px rgba(16,24,40,0.05), 0 2px 6px rgba(16,24,40,0.05)
- Card: 0 4px 14px rgba(16,24,40,0.08)
- Overlay: 0 12px 40px rgba(16,24,40,0.16)
- Focus ring: 0 0 0 3px rgba(43,76,140,0.22)
Don't:
- Don't bring back the dark "AI brain" look the owner rejected: glowing accents, neon or a dashboard of panels. Dark is an opt-in theme of this same world (The Night Paper Rule), never a different one.
- Don't let colour alone carry an honesty signal (source type, inferred, not found).
- Don't put a legend or key above answers that teaches colour or font codes; say the source in words where it appears (The Words in Place Rule).
- Don't add uppercase eyebrows or kickers above headings; labels are sentence case.
- Don't put shadows on blocks that sit on the page; shadows are for drawers, modals, dropdowns and the composer.
- Don't set a person's message as a bubble or give the conversation avatars; each turn is an entry headed by their words (The Notebook Rule).
- Don't use an evidence colour decoratively or for a fourth meaning.
- Don't set an answer as chat bubbles or show sources as a carousel; quotes live in the margin beside their line.
- Don't colour an empty gap's prompt ochre; the dashed ochre box marks the gap and the prompt stays placeholder ink.
- Don't fill anything on the board with Ink except the "Your turn" pill.
- Don't show contributors system words ("enricher", "template", "pinned model", "git"); write sentence-case plain words.
Full: .impeccable/design-full.md (read a section when you need its detail)

## Brand

**The mark** is a document (a square) joined by one line to a dataset (a circle): a link between two
different kinds of item, which is what WDB finds and stores. It is drawn, never typed, in one
1.8-unit stroke on a 24-unit grid, in Ink on paper or Paper on ink. It takes no evidence colour,
though its shapes echo two of them: the brand is not a fourth job for colour (The Three Jobs Rule).

**The wordmark** is "WorldFish Digital Brain" in Public Sans 650, tracking -0.01em, set to the
right of the mark with a gap of a third of the mark's height; "WDB" stands in on narrow screens.
WorldFish's own logo is never redrawn or set beside it as part of the lockup.

**Files** (in `brand/`; the wordmark is outlined, so they need no font):

| File | Use |
|---|---|
| `wdb-logo.svg`, `wdb-logo-dark.svg`, `wdb-logo-mono.svg` | Mark and wordmark: on light, on dark, one-colour print |
| `wdb-mark.svg`, `wdb-mark-dark.svg`, `wdb-mark-mono.svg` | The mark alone, same three |
| `wdb-app-icon.svg`, `wdb-app-icon-512.png` | Ink tile with the mark at 70% and a heavier stroke, for app and service icons |

The web app serves its own copies from `read-ui/app/` (`favicon.ico` 16/32/48, `icon.svg`,
`apple-icon.png`, `opengraph-image.png`), and draws the mark inline with `BrandMark` so it takes the
text colour: Ink in the top bar. An empty list says what will appear there in words, with no mark.

**The finish bar** is Linear and Notion, the reference products the owner chose: new surfaces are held to
their quiet type, soft neutral greys and framed, hairline-split lists.

**Don't** put the mark in a coloured tile other than Ink, add a gradient, shadow or glow, stretch it,
or use it as a bullet or decoration inside answers.
