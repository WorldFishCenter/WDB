"""Embedding and reranking (architecture §5 step 4, §7): API calls, no local models.

One :class:`Embedder` interface serves passages (T17) and things (T18); a :class:`Reranker` orders
search candidates. The live classes call Voyage's REST API (``VOYAGE_API_KEY``) with the standard
library, chosen by the bake-off in docs/platform-roadmap.md; the Replay classes return recorded
vectors and scores, for tests.
"""

from __future__ import annotations

import os
import threading
import time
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


class VoyageError(RuntimeError):
    """Voyage refused a call; ``status_code`` as on Anthropic's errors, so processing tells the two apart
    the same way (:func:`wdb_process.refused`)."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


_HTTP_LOCK = threading.Lock()
_HTTP_CLIENT = None


def _http():
    """Shared keep-alive HTTP client so Voyage calls reuse TLS connections across threads."""
    global _HTTP_CLIENT
    if _HTTP_CLIENT is None:
        with _HTTP_LOCK:
            if _HTTP_CLIENT is None:
                import httpx

                _HTTP_CLIENT = httpx.Client(timeout=120.0)
    return _HTTP_CLIENT


def _post(url: str, key_env: str, body: dict) -> dict:
    """POST JSON over a pooled connection; waits and retries on a rate limit or a server error."""
    headers = {"Authorization": f"Bearer {os.environ[key_env]}", "Content-Type": "application/json"}
    client = _http()
    for attempt in range(8):  # waits up to about two minutes in all: past a per-minute limit
        resp = client.post(url, json=body, headers=headers)
        if resp.is_success:
            return resp.json()
        if (resp.status_code != 429 and resp.status_code < 500) or attempt == 7:
            raise VoyageError(f"{url}: {resp.status_code} {resp.text}", resp.status_code)
        time.sleep(float(resp.headers.get("Retry-After") or 2 ** attempt))
    raise AssertionError("unreachable")


def _batches(texts: list[str], size: int):
    for i in range(0, len(texts), size):
        yield texts[i:i + size]


class VoyageEmbedder:
    def __init__(self, model: str = "voyage-4-large", dimensions: int = 1024, cost_log=None) -> None:
        self.model, self.dimensions, self.tokens, self._cost_log = model, dimensions, 0, cost_log

    def __call__(self, texts: list[str], *, query: bool) -> list[list[float]]:
        out: list[list[float]] = []
        for batch in _batches(texts, 64):
            r = _post("https://api.voyageai.com/v1/embeddings", "VOYAGE_API_KEY", {
                "model": self.model, "input": batch, "input_type": "query" if query else "document",
                "output_dimension": self.dimensions})
            out += [d["embedding"] for d in sorted(r["data"], key=lambda d: d["index"])]
            toks = r["usage"]["total_tokens"]
            self.tokens += toks
            if self._cost_log is not None:
                self._cost_log.record(slot="embed", model=self.model, in_tok=toks, out_tok=0)
        return out


class VoyageReranker:
    def __init__(self, model: str = "rerank-2.5", cost_log=None) -> None:
        self.model, self.tokens, self._cost_log = model, 0, cost_log

    def __call__(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        r = _post("https://api.voyageai.com/v1/rerank", "VOYAGE_API_KEY",
                  {"model": self.model, "query": query, "documents": texts})
        toks = r["usage"]["total_tokens"]
        self.tokens += toks
        if self._cost_log is not None:
            self._cost_log.record(slot="rerank", model=self.model, in_tok=toks, out_tok=0)
        scores = [0.0] * len(texts)
        for d in r["data"]:
            scores[d["index"]] = d["relevance_score"]
        return scores


class ReplayEmbedder:
    """Recorded vectors keyed by text; a text nobody recorded is an error."""

    def __init__(self, recorded: dict[str, list[float]], model: str = "replay") -> None:
        self.recorded, self.model = recorded, model
        self.dimensions = len(next(iter(recorded.values()), []))  # nothing recorded: no dimensions

    def __call__(self, texts: list[str], *, query: bool) -> list[list[float]]:
        return [self.recorded[t] for t in texts]


class ReplayReranker:
    """Recorded scores keyed by (query, text); unrecorded pairs score 0."""

    def __init__(self, recorded: dict[tuple[str, str], float], model: str = "replay") -> None:
        self.recorded, self.model = recorded, model

    def __call__(self, query: str, texts: list[str]) -> list[float]:
        return [self.recorded.get((query, t), 0.0) for t in texts]
