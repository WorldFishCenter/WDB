"""Thin Anthropic client wrapper that intercepts messages.create() and records
real token usage for cost accounting.

Inject a TrackingClient wherever a Live backend accepts client=:

    log = CostLog()
    backends = live_backends(store, files, lambda slot: TrackingClient(anthropic.Anthropic(), log, slot))

The wrapper is transparent: it passes every argument through unchanged and returns
the original response object, so the Live backends never need to know it is there.
"""
from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

from .rates import cost_usd

_TURN_RECORDS: ContextVar[list[CallRecord] | None] = ContextVar("wdb_turn_records", default=None)


@contextmanager
def capture_calls() -> Iterator[list[CallRecord]]:
    """Capture every CallRecord emitted inside this context (including worker threads that copy it)."""
    bucket: list[CallRecord] = []
    token = _TURN_RECORDS.set(bucket)
    try:
        yield bucket
    finally:
        _TURN_RECORDS.reset(token)


@dataclass
class CallRecord:
    slot: str       # the job: "route", "connections", "passages", "numbers", "consult_plan", …
    model: str      # exact model ID passed to messages.create()
    in_tok: int     # input read neither from nor into the cache
    out_tok: int
    cost_usd: float
    cache_write: int = 0
    cache_read: int = 0
    ts: float = field(default_factory=time.time)


class CostLog:
    """Accumulates CallRecord entries across an entire simulation run."""

    def __init__(self) -> None:
        self.records: list[CallRecord] = []

    def record(self, *, slot: str, model: str, in_tok: int, out_tok: int, cache_write: int = 0,
               cache_read: int = 0, batch: bool = False) -> None:
        c = cost_usd(model, in_tok, out_tok, cache_write, cache_read, batch)
        rec = CallRecord(slot=slot, model=model, in_tok=in_tok, out_tok=out_tok, cost_usd=c,
                         cache_write=cache_write, cache_read=cache_read)
        self.records.append(rec)
        if (bucket := _TURN_RECORDS.get()) is not None:
            bucket.append(rec)

    def usage(self, slot: str, model: str, usage: Any, batch: bool = False) -> None:
        """One response's ``usage``, cache writes and reads included."""
        self.record(slot=slot, model=model, in_tok=usage.input_tokens, out_tok=usage.output_tokens,
                    cache_write=getattr(usage, "cache_creation_input_tokens", None) or 0,
                    cache_read=getattr(usage, "cache_read_input_tokens", None) or 0, batch=batch)

    def total_usd(self) -> float:
        return sum(r.cost_usd for r in self.records)

    def since(self, ts: float) -> list[CallRecord]:
        """Records added after timestamp ts — used to isolate one question's cost."""
        return [r for r in self.records if r.ts >= ts]

    def by_slot(self) -> dict[str, list[CallRecord]]:
        result: dict[str, list[CallRecord]] = {}
        for r in self.records:
            result.setdefault(r.slot, []).append(r)
        return result


class _TrackingMessages:
    """Proxies .messages.create() (and its batches) and records usage on every response."""

    def __init__(self, real_messages: Any, log: CostLog, slot: str) -> None:
        self._real = real_messages
        self._log = log
        self._slot = slot

    def create(self, *args: Any, **kwargs: Any) -> Any:
        resp = self._real.create(*args, **kwargs)
        resp_model = getattr(resp, "model", None)
        served = (resp_model if isinstance(resp_model, str) and resp_model
                  else kwargs.get("model", args[0] if args else "unknown"))
        self._log.usage(self._slot, served, resp.usage)
        return resp

    @property
    def batches(self) -> "_TrackingBatches":
        return _TrackingBatches(self._real.batches, self._log, self._slot)


class _TrackingBatches:
    """Proxies .messages.batches; each succeeded result is recorded at the batch rate as it is read."""

    def __init__(self, real_batches: Any, log: CostLog, slot: str) -> None:
        self._real, self._log, self._slot = real_batches, log, slot

    def results(self, *args: Any, **kwargs: Any):
        for r in self._real.results(*args, **kwargs):
            if r.result.type == "succeeded":
                self._log.usage(self._slot, r.result.message.model, r.result.message.usage, batch=True)
            yield r

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)


class TrackingClient:
    """Wraps anthropic.Anthropic() transparently, intercepting messages.create() and
    beta.messages.create() (processing calls the beta for its fallback model)."""

    def __init__(self, real_client: Any, log: CostLog, slot: str) -> None:
        self._real = real_client
        self.messages = _TrackingMessages(real_client.messages, log, slot)
        self._log, self._slot = log, slot

    @property
    def beta(self) -> Any:
        return SimpleNamespace(messages=_TrackingMessages(self._real.beta.messages, self._log, self._slot))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)
