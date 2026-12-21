"""One seam for Claude across processing and answering (architecture §5, §7, §11): a call that
returns structured JSON with the serving model id, or text blocks with their search-result
citations.

Each job names itself: ``describe``, ``extract``, ``match`` for processing; ``route``,
``connections``, ``passages``, ``numbers``, ``consult_kind``, ``consult_plan`` and
``consult_compose`` for answering. The name is its model's key in the store's settings, its line in
the cost log and its replay recordings. :class:`LiveClaude` reads the model on every call, so a
changed setting takes effect at the next call.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from wdb_store.store import Store

DEFAULT_MODEL = "claude-opus-5-5"
# A cheaper model only where the scorecard showed no loss (T39), or for admin duplicate review.
DEFAULTS = {"connections": "claude-sonnet-5-5", "duplicates": "claude-sonnet-5-5"}


def norm(key: str) -> str:
    return " ".join(key.lower().split())


def model(store: Store, job: str) -> str:
    return store.get_setting("models", {}).get(job, DEFAULTS.get(job, DEFAULT_MODEL))


class NoRecording(KeyError):
    """Replay holds nothing for this call: answering takes its offline path, processing fails."""


class ClaudeStopped(RuntimeError):
    """Claude stopped early (refusal or max_tokens), never returned as a partial answer."""


@dataclass(frozen=True)
class JsonReply:
    """Structured JSON output together with the exact model id that served it (which can differ
    from the requested model when server-side fallback runs)."""
    data: dict[str, Any]
    model: str


class Claude(Protocol):
    def json(self, job: str, key: str, *, system: Any, messages: list[dict], schema: dict,
             max_tokens: int, effort: str | None = None, fallback: bool = False) -> JsonReply:
        """The answer as ``schema``, plus the serving model id. ``key`` names the call for replay
        (content hash for processing; question or message for answering)."""

    def cited(self, job: str, key: str, *, system: Any, messages: list[dict], max_tokens: int,
              effort: str | None = None) -> list[dict]:
        """The answer's text blocks, from search results in ``messages``:
        ``[{"text", "citations": [{"index": search result index, "cited_text"}]}]``."""


class LiveClaude:
    """``client(job)`` gives the Anthropic client for a job (the API wraps it to count its cost)."""

    def __init__(self, store: Store, client: Callable[[str], Any] | None = None) -> None:
        self.store, self._client, self._default = store, client, None

    def _create(self, job: str, *, fallback: bool = False, **kw) -> tuple[Any, str]:
        if self._client:
            client = self._client(job)
        else:
            if self._default is None:
                import anthropic  # lazily, so the offline path needs no credentials

                self._default = anthropic.Anthropic()
            client = self._default
        if isinstance(kw["system"], str):  # fixed instructions: read from the cache when repeated
            kw["system"] = [{"type": "text", "text": kw["system"], "cache_control": {"type": "ephemeral"}}]
        requested = model(self.store, job)
        if fallback:
            # On a refusal the API reruns the request on a fallback model; resp.model says which.
            resp = client.beta.messages.create(
                model=requested,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                **kw,
            )
        else:
            resp = client.messages.create(model=requested, **kw)
        if resp.stop_reason in ("refusal", "max_tokens"):
            raise ClaudeStopped(f"{job} stopped early ({resp.stop_reason})")
        resp_model = getattr(resp, "model", None)
        served = resp_model if isinstance(resp_model, str) and resp_model else requested
        return resp, served

    def json(self, job, key, *, system, messages, schema, max_tokens, effort=None,
             fallback=False) -> JsonReply:
        config = {"format": {"type": "json_schema", "schema": schema}} | ({"effort": effort} if effort else {})
        resp, served = self._create(job, fallback=fallback, max_tokens=max_tokens, system=system,
                                    messages=messages, output_config=config)
        text = next(b.text for b in resp.content if b.type == "text")
        return JsonReply(data=json.loads(text), model=served)

    def cited(self, job, key, *, system, messages, max_tokens, effort=None) -> list[dict]:
        resp, _ = self._create(job, max_tokens=max_tokens, system=system, messages=messages,
                               **({"output_config": {"effort": effort}} if effort else {}))
        return [{"text": b.text,
                 "citations": [{"index": c.search_result_index, "cited_text": c.cited_text}
                               for c in (b.citations or []) if c.type == "search_result_location"]}
                for b in resp.content if b.type == "text"]


class ReplayClaude:
    """Recorded answers, ``{job: {key: answer}}``; every call is kept in :attr:`calls` as
    ``(job, key, what was sent)`` so a test can read what crossed the seam."""

    def __init__(self, recorded: dict[str, dict[str, Any]] | None = None,
                 store: Store | None = None) -> None:
        self.recorded = {job: {norm(k): v for k, v in r.items()} for job, r in (recorded or {}).items()}
        self._store = store
        self.calls: list[tuple[str, str, dict]] = []

    def _lookup(self, job: str, key: str, sent: dict[str, Any]) -> Any:
        self.calls.append((job, key, sent))
        try:
            return self.recorded[job][norm(key)]
        except KeyError:
            raise NoRecording(f"{job}: nothing recorded for {key!r}") from None

    def json(self, job, key, **sent) -> JsonReply:
        data = self._lookup(job, key, sent)
        served = model(self._store, job) if self._store is not None else DEFAULTS.get(job, DEFAULT_MODEL)
        return JsonReply(data=data, model=served)

    def cited(self, job, key, **sent) -> Any:
        return self._lookup(job, key, sent)
