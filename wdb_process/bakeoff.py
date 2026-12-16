"""The embedder and reranker bake-off (task T17): which pair finds the expected sources of the
scorecard's B (passages) and L (non-English) questions most often. Local only:

    uv run --env-file .env python -m wdb_process.bakeoff

Runs the knowledge base's originals and overview notes through receive, read, describe and
passages into Atlas Local (``WDB_ATLAS_LOCAL_URI``), one set of collections per embedder, then
searches each question. Descriptions are recorded under ``<KB>/.bakeoff/`` so Claude describes each
file once. Prints aggregate numbers only; per-question results stay with the knowledge base.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from scorecard import load
from wdb_paths import KB_ROOT
from wdb_store import gate
from wdb_store.files import MemoryFiles
from wdb_store.scope import scope_filter
from wdb_store.store import MongoStore

from . import process
from .describe import LiveDescriber
from .embed import CohereEmbedder, CohereReranker, VoyageEmbedder, VoyageReranker
from .read import DOCUMENTS, TABLES
from .receive import content_hash, receive
from .search import CANDIDATES, search

OWNER = "bakeoff"
OUT = KB_ROOT / ".bakeoff"


def corpus() -> list[Path]:
    """The originals and the overview notes; the companion notes are imported by T19, not read."""
    return sorted(p for p in KB_ROOT.rglob("*") if p.is_file()
                  and not any(part.startswith(".") or part == "graphify-out"
                              for part in p.relative_to(KB_ROOT).parts)
                  and (p.suffix.lower() in DOCUMENTS + TABLES and p.suffix.lower() != ".md"
                       or p.name.endswith("_about.md")))


class RecordedDescriber:
    """Live descriptions, recorded by content hash so each file is described once."""

    def __init__(self, path: Path) -> None:
        self.path, self.live = path, LiveDescriber()
        self.recorded = json.loads(path.read_text()) if path.exists() else {}

    def __call__(self, model: str, h: str, prompt: str) -> tuple[dict, str]:
        if h not in self.recorded:
            self.recorded[h], _ = self.live(model, h, prompt)
            self.path.write_text(json.dumps(self.recorded, ensure_ascii=False, indent=1))
        return self.recorded[h], model


def load_corpus(store: MongoStore, describer, embedder) -> dict[str, str]:
    """Process every file; returns KB-relative path → item id."""
    files, ids = MemoryFiles(), {}
    for path in corpus():
        data = path.read_bytes()
        item, _ = receive(store, OWNER, name=path.name, file_hash=content_hash(data))
        files.put(files.upload_url(item.id, path.name, content_type="", size=len(data)), data)
        done = process(store, files, item.id, describer, embedder)
        if done.state.value == "failed":
            print(f"  failed: {path.relative_to(KB_ROOT)}: {done.history[-1].note}")
            continue
        gate.apply(store, item.id, "ready", by=None)
        ids[str(path.relative_to(KB_ROOT))] = item.id
    return ids


def scores(ranked_items: list[str], expected: set[str]) -> dict:
    first = next((i for i, it in enumerate(ranked_items[:10], 1) if it in expected), None)
    return {f"recall@{k}": len(expected & set(ranked_items[:k])) / len(expected) for k in (5, 10)} | {
        "mrr": 1 / first if first else 0.0}


def main() -> None:
    OUT.mkdir(exist_ok=True)
    describer = RecordedDescriber(OUT / "descriptions.json")
    embedders, rerankers = [VoyageEmbedder(), CohereEmbedder()], [VoyageReranker(), CohereReranker()]
    _, questions = load(KB_ROOT / ".scorecard" / "questions.toml")
    questions = [q for q in questions if q["id"][0] in "BL" and q.get("sources")]
    results = []

    for embedder in embedders:
        print(f"{embedder.model}: processing {len(corpus())} files")
        store = MongoStore(os.environ["WDB_ATLAS_LOCAL_URI"], prefix=f"bakeoff_{embedder.model}_")
        for c in store.collections.values():
            c.drop()
        store.ensure_indexes()
        ids = load_corpus(store, describer, embedder)
        store.ensure_search_indexes(embedder.dimensions)
        store.wait_for_search()
        query = {"$and": [scope_filter(OWNER, "mine"), {"rule_version": store.rule_version()}]}

        for q in questions:
            expected = {ids[s] for s in q["sources"] if s in ids}
            if not expected:
                continue
            vector = embedder([q["question"]], query=True)[0]
            rankings = {
                "vector only": store._vector_search("passages", vector, query, CANDIDATES),
                "keyword only": store._text_search("passages", q["question"], query, CANDIDATES),
                "hybrid": [{"item": p.item} for p in
                           store.search_passages(OWNER, "mine", q["question"], vector, CANDIDATES)],
            }
            for r in rerankers:
                found = search(store, OWNER, "mine", q["question"], embedder, r, k=10)
                rankings[f"hybrid + {r.model}"] = [{"item": p.item} for p, _ in found]
            for method, hits in rankings.items():
                results.append({"embedder": embedder.model, "method": method, "id": q["id"],
                                **scores([h["item"] for h in hits], expected)})

    (OUT / f"results-{date.today()}.json").write_text(json.dumps(results, indent=1))
    print("\n| Embedder | Search | Group | n | recall@5 | recall@10 | MRR |\n|---|---|---|---|---|---|---|")
    keys = sorted({(r["embedder"], r["method"], r["id"][0]) for r in results})
    for emb, method, group in keys:
        rows = [r for r in results if (r["embedder"], r["method"], r["id"][0]) == (emb, method, group)]
        mean = {m: sum(r[m] for r in rows) / len(rows) for m in ("recall@5", "recall@10", "mrr")}
        print(f"| {emb} | {method} | {group} | {len(rows)} | {mean['recall@5']:.2f} | "
              f"{mean['recall@10']:.2f} | {mean['mrr']:.2f} |")
    print("\nUsage:", {e.model: e.tokens for e in embedders},
          {r.model: getattr(r, "tokens", None) or r.searches for r in rerankers})


if __name__ == "__main__":
    main()
