"""Embedding and reranking (architecture §5 step 4, §7): API calls, no local models.

One :class:`Embedder` interface serves passages (T17) and things (T18); a :class:`Reranker` orders
search candidates. The live classes call the provider's REST API with the standard library; the
Replay classes return recorded vectors and scores, for tests.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Protocol


class Embedder(Protocol):
    model: str
    dimensions: int

    def __call__(self, texts: list[str], *, query: bool) -> list[list[float]]:
        """One vector per text; ``query`` for a question, else a passage to be found."""


class Reranker(Protocol):
    model: str

    def __call__(self, query: str, texts: list[str]) -> list[float]:
        """A relevance score per text, in the texts' order; higher is more relevant."""


def _post(url: str, key_env: str, body: dict) -> dict:
    """POST JSON; waits and retries on a rate limit or a server error."""
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Authorization": f"Bearer {os.environ[key_env]}", "Content-Type": "application/json"})
    for attempt in range(8):  # waits up to about two minutes in all: past a per-minute limit
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500 or attempt == 7:
                raise RuntimeError(f"{url}: {e.code} {e.read().decode(errors='replace')}") from e
            time.sleep(float(e.headers.get("Retry-After") or 2 ** attempt))
    raise AssertionError("unreachable")


def _batches(texts: list[str], size: int):
    for i in range(0, len(texts), size):
        yield texts[i:i + size]


class VoyageEmbedder:
    def __init__(self, model: str = "voyage-4-large", dimensions: int = 1024) -> None:
        self.model, self.dimensions, self.tokens = model, dimensions, 0

    def __call__(self, texts: list[str], *, query: bool) -> list[list[float]]:
        out: list[list[float]] = []
        for batch in _batches(texts, 64):
            r = _post("https://api.voyageai.com/v1/embeddings", "VOYAGE_API_KEY", {
                "model": self.model, "input": batch, "input_type": "query" if query else "document",
                "output_dimension": self.dimensions})
            out += [d["embedding"] for d in sorted(r["data"], key=lambda d: d["index"])]
            self.tokens += r["usage"]["total_tokens"]
        return out


class VoyageReranker:
    def __init__(self, model: str = "rerank-2.5") -> None:
        self.model, self.tokens = model, 0

    def __call__(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        r = _post("https://api.voyageai.com/v1/rerank", "VOYAGE_API_KEY",
                  {"model": self.model, "query": query, "documents": texts})
        self.tokens += r["usage"]["total_tokens"]
        scores = [0.0] * len(texts)
        for d in r["data"]:
            scores[d["index"]] = d["relevance_score"]
        return scores


class CohereEmbedder:
    def __init__(self, model: str = "embed-v4.0", dimensions: int = 1536) -> None:
        self.model, self.dimensions, self.tokens = model, dimensions, 0

    def __call__(self, texts: list[str], *, query: bool) -> list[list[float]]:
        out: list[list[float]] = []
        for batch in _batches(texts, 96):
            r = _post("https://api.cohere.com/v2/embed", "COHERE_API_KEY", {
                "model": self.model, "texts": batch, "embedding_types": ["float"],
                "input_type": "search_query" if query else "search_document",
                "output_dimension": self.dimensions})
            out += r["embeddings"]["float"]
            self.tokens += r["meta"]["billed_units"]["input_tokens"]
        return out


class CohereReranker:
    def __init__(self, model: str = "rerank-v4.0-pro") -> None:
        self.model, self.searches = model, 0

    def __call__(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        r = _post("https://api.cohere.com/v2/rerank", "COHERE_API_KEY",
                  {"model": self.model, "query": query, "documents": texts})
        self.searches += r["meta"]["billed_units"].get("search_units", 1)
        scores = [0.0] * len(texts)
        for d in r["results"]:
            scores[d["index"]] = d["relevance_score"]
        return scores


class ReplayEmbedder:
    """Recorded vectors keyed by text; a text nobody recorded is an error."""

    def __init__(self, recorded: dict[str, list[float]], model: str = "replay") -> None:
        self.recorded, self.model = recorded, model
        self.dimensions = len(next(iter(recorded.values())))

    def __call__(self, texts: list[str], *, query: bool) -> list[list[float]]:
        return [self.recorded[t] for t in texts]


class ReplayReranker:
    """Recorded scores keyed by (query, text); unrecorded pairs score 0."""

    def __init__(self, recorded: dict[tuple[str, str], float], model: str = "replay") -> None:
        self.recorded, self.model = recorded, model

    def __call__(self, query: str, texts: list[str]) -> list[float]:
        return [self.recorded.get((query, t), 0.0) for t in texts]
