# WDB — review of the analysis and answering stack

> **Being replaced (2026-12-15).** This describes the prototype. The target design is
> [architecture.md](architecture.md); this file is removed at the switch-over (task T21).

**Date:** 2026-12-14 · **Status:** REVIEW + recommendations · **Feeds:**
[platform-roadmap.md](platform-roadmap.md) (the "Quality track") · **Measured on:** the live
`knowledge_base/` (172 nodes, 324 edges, 459 indexed passages) and the code on `main`.

**The question.** Is the way WDB reads documents, builds connections and answers the right one,
and is its quality high? How does it compare with similar tools, and what should we borrow?

---

## 1. Verdict

**The architecture is right; several components inside it are dated, and nothing measures
quality end to end.**

- **Right, and ahead of most tools:** WDB sends each kind of question to the method that can
  answer it honestly: connections to the graph, explanations to document passages, numbers to
  SQL over the tables. It treats "I can't answer" as a proper output. Mode A's mechanical
  citation check (every cited link must exist in the graph; measured 0/10 fabrication attempts)
  and Mode C's grain guard (moved the resolver proof from 1/3 to 5/5) are stronger than what
  common RAG products ship. Snowflake and Databricks also compute numbers with SQL instead of
  retrieving them.
- **Weak:** document-passage search (Mode B) uses a small 2019-era model that **cuts off 42% of
  chunks**. The graph's links are mostly a generic `references`. Routing is English keyword
  matching. And there is **no standing test set**, so nobody can say whether a change makes
  answers better or worse.

None of this needs a different architecture. It needs better parts inside the same one, and a
scorecard.

---

## 2. Layer by layer

### 2.1 Reading documents (ingestion)

| Aspect | Today | Assessment |
|---|---|---|
| PDF/DOCX/PPTX text | PyMuPDF / python-docx / python-pptx plain text, split per page or heading, then 400-word chunks | Tables and multi-column pages flatten into one stream. Docling (IBM, open source) keeps tables, reading order and page location. |
| Companion notes | Human-reviewed summaries, key concepts, related files, grain, column value domains | **A real strength.** Most tools have nothing like it, and it is the main reason WDB's links are clean. |
| Structured facts from papers | None | Elicit and NotebookLM turn a set of papers into a table (study site, species, method, sample size, outcome), with a source quote behind each cell. |

### 2.2 Building connections (the graph, Mode A's data)

Measured on the current `graph.json`:

| Measure | Value | Why it matters |
|---|---|---|
| Relation types | 7 | Too few to say *how* things relate. |
| Edges typed `references` | **192 / 324 (59%)** | "Peskas references Kenya" can't distinguish *operates in*, *funded by* or *studies*, which is what "what projects operate in Kenya?" needs. |
| Nodes typed `concept` | **135 / 172 (79%)** | No Organisation / Place / Species / Dataset / Person classes, so "which partners…" or "which species…" can't be filtered. |
| Duplicate entities left | 3 (KoboToolbox, FishBase, FADs) | The canonical-entity guard is good but not airtight. |
| External identifiers | none | Places, species, organisations and papers have standard IDs (GAUL/ISO3, ASFIS/FishBase, ROR, DOI). Peskas already uses GAUL and ASFIS. Matching on IDs removes duplicates by construction and links to outside data. |
| Stated vs inferred | 288 EXTRACTED / 36 INFERRED | Good discipline, kept. |

graphify was designed mainly for code repositories and extracts open-ended entities. Current
research on building graphs from documents points the same way: a **small, described schema** of
entity and relation types in the extraction prompt, validated afterwards, plus careful entity
resolution. WDB can do this once it owns the extraction step ([roadmap D10](platform-roadmap.md), which since 2026-12-15 replaces graphify).

### 2.3 Finding passages (Mode B)

| Aspect | Today | Assessment |
|---|---|---|
| Embedding model | `paraphrase-multilingual-MiniLM-L12-v2`, **max input 128 tokens** | **Bug, measured:** 191 of 459 chunks are longer than ~100 words, so their endings are never embedded. Modern open multilingual models (BGE-M3, Qwen3-Embedding) read thousands of tokens and score much higher on retrieval benchmarks. |
| Keyword matching | none (vector only) | Acronyms, codes and species names (FICD, ASNS, CPUE, GAUL, *Lethrinus*) are where small vector models fail. Hybrid search (keyword + vector) is the standard fix. |
| Chunk context | chunk text only | Anthropic measured that prefixing each chunk with a short line about its document cuts failed retrievals by 35%; with keyword search, by 49%; with reranking, by 67%. WDB already has that line for free: the reviewed note summary. |
| Reranker | `mmarco-mMiniLMv2-L12` cross-encoder, top 40 → 6 | Sound design. A newer multilingual reranker would help; test on the scorecard. |
| Refusal threshold | `RERANK_FLOOR = 0.0`, which the code itself calls "provisional, uncalibrated" | Refusals are honest in spirit but untuned: the threshold could refuse answerable questions or let thin ones through. Calibrate it on a test set. |
| Citations | `[n]` per claim, pointing to the whole chunk; nothing checks the claim is in it | Mode A verifies every citation mechanically, but Mode B doesn't. Claude's Citations API returns the **exact quoted span** for every claim, so the same mechanical check can run. |
| Synthesis length | `max_tokens=1024` | Long answers can be cut off mid-sentence. |

### 2.4 Numbers (Mode C)

The strongest mode. The resolver reads the tables' notes, writes SQL, runs it in DuckDB and shows
the query. Two things worth borrowing from Snowflake Cortex Analyst and Databricks Genie:
**verified queries** (admin-approved question → SQL pairs, used as examples and as regression
tests) and **metric definitions** written once (as Peskas does in its own `metrics.json`).

### 2.5 Routing

Keyword regexes in English, with entity detection by exact label text
([wdb_router/routing.py](../wdb_router/routing.py), [mode_a/route.py](../mode_a/route.py)).
Paraphrases, typos and other languages fall through to "ask every mode". Portuguese
(Mozambique), Swahili and Tetum questions are especially affected. The code was built for an LLM
classifier to slot in behind the same `question → RoutingDecision` signature. A small model
(Claude Haiku 5.5, $0.10 per million input tokens) costs well under a cent per question.

### 2.6 Big-picture questions

"What does WorldFish know about nutrition-sensitive fisheries across all its work?" needs a view
of the whole corpus, but Mode B reads 6 passages. Microsoft GraphRAG was built for exactly this
(pre-written summaries of each cluster of the graph). Recent benchmarks find GraphRAG weaker than
HippoRAG 2 for multi-step fact questions but suited to corpus-wide summaries. WDB's initiative
overview notes partly cover it; cluster summaries generated and reviewed at build time would
complete it.

### 2.7 Measuring quality

The proofs used 3–10 questions per mode, and an 18-question cost set exists. There is **no fixed
set of questions with expected sources and answers, run after every change**. This is the gap
that makes all the others hard to fix safely. Common practice is a golden set scored on
retrieval recall, faithfulness (claims supported by sources), citation accuracy and correct
refusals, with a pinned judge model.

---

## 3. What to borrow, and from whom

| From | Idea | Where in WDB |
|---|---|---|
| Anthropic (Contextual Retrieval) | Prefix chunks with document context; hybrid keyword + vector; rerank | Mode B index |
| Anthropic (Citations API) | Exact quoted span per claim, checkable mechanically | Mode B synthesis |
| BGE-M3 / Qwen3-Embedding | Long-input multilingual embeddings | Mode B index |
| Docling | Layout-aware parsing with tables and page provenance | Ingestion |
| Neo4j KG builder, schema-guided extraction research | Small described schema + post-validation + careful entity resolution | Cloud extraction (roadmap D5) |
| Wikidata / domain registries | Authority IDs (GAUL/ISO3, ASFIS, ROR, DOI) as canonical keys | Graph entities |
| Snowflake Cortex Analyst / Databricks Genie | Verified question → SQL library; evaluate against it | Mode C |
| Elicit / NotebookLM | Per-paper fact tables with a quote behind each cell | Ingestion → Mode C over papers |
| Microsoft GraphRAG | Cluster summaries for corpus-wide questions | Build step + new answer path |
| RAGAS / DeepEval practice | Golden set; faithfulness, recall, refusal metrics; pinned judge | Scorecard on every build |

**Not worth adopting now:** replacing graphify with LightRAG or GraphRAG wholesale (at ~50 files,
quality comes from curation and schema, not the retrieval algorithm), a graph database (172 nodes
fit in memory many times over), or a managed RAG service (it would drop the refusal and
citation checks).

---

## 4. Recommendations, in order

| # | Change | Size | Done when |
|---|---|---|---|
| Q1 | **Scorecard first:** ~60–100 questions across the three modes, each with expected sources and answer; ~15 must-refuse questions; ~10 in Portuguese/Swahili. Metrics: retrieval recall@6, faithfulness, citation accuracy, refusal precision/recall, Mode A cite-check pass, Mode C exact result. Pinned judge model. | days | One command prints the scorecard; baseline recorded. Draft (78 questions) at `knowledge_base/.scorecard/questions.toml` — kept with the KB because it quotes private data. |
| Q2 | **Fix passage search:** long-input multilingual embedder; keyword + vector hybrid; prefix each chunk with its note summary and location; calibrate the refusal floor on Q1; try a newer reranker. | ~1 week | Recall@6 and refusal accuracy up on Q1; no chunk truncated. |
| Q3 | **Checkable passage citations:** Claude Citations API in Mode B synthesis + a mechanical check that every quoted span is in its passage; raise `max_tokens`. | days | Q1 citation accuracy = 100%; a negative control (a planted false claim) is caught. |
| Q4 | **LLM router + fuzzy multilingual entity matching** behind the existing signature. | days | Q1 routing accuracy, including non-English questions. |
| Q5 | **WDB extraction schema:** ~10 entity types, ~15 described relation types, authority IDs; validated after extraction; ships with the cloud build. **Now roadmap D10 / task T12** (eight categories, matching on arrival, graphify retired). | 1–2 weeks | `references` share falls sharply; 0 duplicate canonical entities; Q1 Mode A questions improve. |
| Q6 | **Docling parsing** for PDFs/DOCX. | days | Q1 recall on table-heavy documents improves. |
| Q7 | **Verified queries for Mode C**, admin-approved from the UI. | days | Verified set passes on every build. |
| Q8 | **Cluster/initiative summaries** for big-picture questions, reviewed at build. | ~1 week | Q1 overview questions answered with citations. |
| Q9 | **Per-paper fact tables** (site, species, method, period, outcome, with quotes). | 1–2 weeks | "Which studies in Kenya measured X" answered through Mode C. |

Q1–Q4 can start now on the local stack; they don't depend on the platform work. Q5–Q7 belong
with the cloud build (roadmap Phase 2). Q8–Q9 come with workspaces (Phases 4–5).

---

## Sources

- Retrieval: [Anthropic — Contextual Retrieval](https://www.anthropic.com/engineering/contextual-retrieval),
  [Contextual embeddings cookbook](https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide),
  [Qwen3 Embedding](https://arxiv.org/pdf/2506.05176), [MMTEB](https://arxiv.org/pdf/2502.13595),
  [Granite Embedding Multilingual R2](https://arxiv.org/pdf/2605.13521)
- Graph RAG: [BM25 wins at scale (RAG paradigms scaling study)](https://arxiv.org/html/2607.26497v2),
  [RAGU / GraphRAG-Bench results](https://arxiv.org/html/2607.11683),
  [ICLR 2026 graph-RAG comparison](https://openreview.net/pdf?id=i9q9xDMjG7),
  [When to use graphs in RAG](https://arxiv.org/pdf/2506.05690)
- Graph construction: [Neo4j KG Builder guide](https://neo4j.com/docs/neo4j-graphrag-python/current/user_guide_kg_builder.html),
  [Going Meta: building and grading ontologies](https://neo4j.com/blog/knowledge-graph/going-meta-a-season-of-building-and-grading-ontologies/),
  [LLM-empowered KG construction survey](https://arxiv.org/pdf/2510.20345),
  [Ontology-guided, deduplication-aware extraction](https://www.alphaxiv.org/abs/2607.28662v1)
- Parsing: [Docling](https://arxiv.org/html/2501.17887v1),
  [Docling vs Unstructured](https://aicoolies.com/comparisons/docling-vs-unstructured)
- Numbers: [Cortex Analyst verified queries](https://docs.snowflake.com/user-guide/snowflake-cortex/cortex-analyst/verified-query-repository),
  [Cortex Analyst evaluations](https://docs.snowflake.com/user-guide/snowflake-cortex/cortex-analyst-evaluations),
  [Cortex Analyst vs Genie](https://colrows.com/blogs/cortex-analyst-vs-genie/)
- Research assistants: [Elicit vs NotebookLM](https://paperguide.ai/blog/elicit-vs-notebooklm/),
  [NotebookLM data tables](https://blog.google/technology/google-labs/notebooklm-data-tables/)
- Evaluation: [Continuous RAG evaluation](https://towardsdatascience.com/building-trustworthy-production-rag-systems-through-continuous-evaluation/),
  [LLM judges for RAG — survey](https://arxiv.org/html/2504.20119v2)
- Sector: [Ask CGIAR](https://www.cgiar.org/ask-cgiar),
  [AgriLLM](https://www.cgiar.org/news-events/news/agrillm-how-cgiar-is-developing-an-ai-powered-agricultural-advisory-service-for-global-south),
  [GARDIAN](https://bigdata.cgiar.org/resources/gardian/)
