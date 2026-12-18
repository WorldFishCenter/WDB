---
version: 1
slug: "read-ui-app-map-page-tsx"
primary_target: "read-ui/app/map/page.tsx"
related_targets: ["read-ui/components/map/MapView.tsx"]
---

# Map page (read-ui) — surface brief

Scope: the Map (`/map`, T40): the whole knowledge base a reader may see, as a graph of things and
links, with a side panel and a list view of the same data. Visitor mode: **Operate**.

Audience and job: researchers and managers see how the knowledge base is structured (which
clusters, what is thin, what is unlinked, what bridges areas), open one thing's neighbourhood,
its items and quotes, and ask about it in the conversation window. Constraint: show only what
`GET /graph` returns for the reader; colour by category uses a Map-only palette, every hue beside
its name (owner, 2026-12-18); ideas are included and named as ideas.

Memorable moment: clicking a thing — its neighbourhood stays lit, everything else falls back to
the paper, and the panel turns into that thing's page.

Unresolved: whether to add sigma.js (only if Cytoscape is slow on a larger knowledge base).

## Direction contract

THESIS: The knowledge base drawn as a survey map on the paper ground: each cluster is a white sheet
on the Ground shelf labelled by its main topic, and the side panel is the map's gazetteer. Refuses
the dark neon "brain" hairball and a dashboard of metric tiles.

OWN-WORLD: Ground #f6f7f8 canvas; clusters as Paper sheets with a Strong Hairline border and 10px
corners, labelled in Public Sans 600 Ink 3; things as dots in the Map-only category palette with a
white ring, sized by items; links as grey hairlines, inferred ones dashed ochre; selection an ink
ring. Panel on Paper with a left hairline; the selected thing's name in the serif; quotes in the
serif Ink 3 under a 1px Slate Violet rule, like graph side-notes.

STORY: The reader takes in the shape at once (clusters, the unlinked shelf), reads counts by
category that double as the key and filter, scans clusters, bridges and thin areas, clicks a thing,
reads its links and items, and asks about it.

FIRST VIEWPORT: Under the 60px bar, full height: canvas left filling the width, 380px panel right.
Panel top: serif title "Map of the knowledge base", one sentence of counts, a search field and the
Map / List segmented control; then Categories (checkbox rows: swatch, name, count), Clusters,
Bridges, Thin clusters, Not linked. Zoom controls bottom-right of the canvas.

FORM: canvas + gazetteer panel, 1 of 1, pinned by the request's words "whole graph with Cytoscape",
"A side panel: counts by category, clusters, isolated things, bridges between clusters, thin
clusters" and "within the existing design (DESIGN.md, .impeccable/design-full.md)". Clusters under
three things share one "Small clusters" sheet; sheets dim to 50% (things and links to 12%) so the
map keeps its shape around a selection. seed: none (pinned)

SIGNATURE: select → neighbourhood (depth 1 or 2) lit, the rest at 12%, camera eases to fit it
(instant under reduced motion), panel becomes the thing's page with "Ask about this".
