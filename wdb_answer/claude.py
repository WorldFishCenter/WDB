"""One seam for Claude in answering (architecture §7): a call that returns JSON, or text blocks with
their citations.

Each job names itself: ``route``, ``connections``, ``passages``, ``numbers``, ``consult_kind``,
``consult_plan`` and ``consult_compose``. The name is its model's key in the store's settings, its line in the cost log and
its replay recordings. :class:`LiveClaude` reads the model on every call, so a changed setting takes
effect at the next question. The modes keep their prompts and read the result; nothing else.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, Protocol

from wdb_store.store import Store

DEFAULT_MODEL = "claude-opus-5-5"
# A cheaper model only where the scorecard showed no loss (T39).
DEFAULTS = {"connections": "claude-sonnet-5-5"}


def norm(key: str) -> str:
    return " ".join(key.lower().split())


def model(store: Store, job: str) -> str:
    return store.get_setting("models", {}).get(job, DEFAULTS.get(job, DEFAULT_MODEL))


class NoRecording(KeyError):
    """Replay holds nothing for this call: the mode takes its offline path."""


class Claude(Protocol):
    def json(self, job: str, key: str, *, system: Any, messages: list[dict], schema: dict,
             max_tokens: int, effort: str | None = None) -> dict:
        """The answer as ``schema``. ``key`` names the call for replay (the question, or the message)."""

    def cited(self, job: str, key: str, *, system: Any, messages: list[dict], max_tokens: int,
              effort: str | None = None) -> list[dict]:
        """The answer's text blocks, from search results in ``messages``:
        ``[{"text", "citations": [{"index": search result index, "cited_text"}]}]``."""


class LiveClaude:
    """``client(job)`` gives the Anthropic client for a job (the API wraps it to count its cost)."""

    def __init__(self, store: Store, client: Callable[[str], Any] | None = None) -> None:
        self.store, self._client, self._default = store, client, None

    def _create(self, job: str, **kw) -> Any:
        if self._client:
            client = self._client(job)
        else:
            if self._default is None:
                import anthropic  # lazily, so the offline path needs no credentials

                self._default = anthropic.Anthropic()
            client = self._default
        if isinstance(kw["system"], str):  # the job's fixed instructions: read from the cache when repeated
            kw["system"] = [{"type": "text", "text": kw["system"], "cache_control": {"type": "ephemeral"}}]
        resp = client.messages.create(model=model(self.store, job), **kw)
        if resp.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"{job} stopped early ({resp.stop_reason})")
        return resp

    def json(self, job, key, *, system, messages, schema, max_tokens, effort=None) -> dict:
        config = {"format": {"type": "json_schema", "schema": schema}} | ({"effort": effort} if effort else {})
        resp = self._create(job, max_tokens=max_tokens, system=system, messages=messages, output_config=config)
        return json.loads(next(b.text for b in resp.content if b.type == "text"))

    def cited(self, job, key, *, system, messages, max_tokens, effort=None) -> list[dict]:
        resp = self._create(job, max_tokens=max_tokens, system=system, messages=messages,
                            **({"output_config": {"effort": effort}} if effort else {}))
        return [{"text": b.text,
                 "citations": [{"index": c.search_result_index, "cited_text": c.cited_text}
                               for c in (b.citations or []) if c.type == "search_result_location"]}
                for b in resp.content if b.type == "text"]


class ReplayClaude:
    """Recorded answers, ``{job: {key: answer}}``; every call is kept in :attr:`calls` as
    ``(job, key, what was sent)`` so a test can read what crossed the seam."""

    def __init__(self, recorded: dict[str, dict[str, Any]] | None = None) -> None:
        self.recorded = {job: {norm(k): v for k, v in r.items()} for job, r in (recorded or {}).items()}
        self.calls: list[tuple[str, str, dict]] = []

    def json(self, job, key, **sent) -> Any:
        self.calls.append((job, key, sent))
        try:
            return self.recorded[job][norm(key)]
        except KeyError:
            raise NoRecording(f"{job}: nothing recorded for {key!r}") from None

    cited = json
