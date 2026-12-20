"""Per-token rates for every model in FINDINGS.md, keyed by the exact model ID
that appears in the provider API call.

Sources (verified at model_eval time, 2026-06-18 / 2026-06-23):
  Anthropic direct (no fee): platform.claude.com
  Gemini native (no fee):    ai.google.dev/gemini-api/docs/pricing, paid tier
  OpenRouter (+5.5% fee):    openrouter.ai/api/v1/models — list price × 1.055
"""
from __future__ import annotations

OPENROUTER_FEE = 1.055  # folded into the OR rates so cost is never understated

# ($ per 1M input tokens, $ per 1M output tokens) — fee-inclusive where applicable
RATES: dict[str, tuple[float, float]] = {
    # ── Anthropic, billed direct ─────────────────────────────────────────── #
    "claude-opus-5-5":             (4.00,  20.00),
    "claude-opus-4-8":             (5.00,  25.00),
    "claude-sonnet-5-5":           (2.00,  10.00),
    "claude-haiku-5-5":            (0.10,   0.50),  # prompts over 100K tokens: LONG_PROMPT
    "claude-sonnet-4-6":           (3.00,  15.00),
    "claude-haiku-4-5":            (1.00,   5.00),
    "claude-haiku-4-5-20251001":   (1.00,   5.00),  # dated alias same tier
    # ── Gemini via native AI-Studio key, billed direct (thinking = output) ─ #
    "gemini-2.5-flash":            (0.30,   2.50),
    # ── OpenRouter gateway (list price × 1.055) ──────────────────────────── #
    # Slug confirmed live via GET /api/v1/models on 2026-06-23.
    "google/gemini-2.5-flash":     (0.30 * OPENROUTER_FEE, 2.50 * OPENROUTER_FEE),
    "deepseek/deepseek-v4-flash":  (0.09 * OPENROUTER_FEE, 0.18 * OPENROUTER_FEE),
    # ── Voyage AI (embeddings and reranking, billed per input token) ─────── #
    "voyage-4-large":              (0.12,   0.00),
    "rerank-2.5":                  (0.05,   0.00),
}

# Models priced higher once a prompt passes 100K input tokens: the rates above that.
LONG_PROMPT: dict[str, tuple[float, float]] = {"claude-haiku-5-5": (0.50, 2.50)}

# A cache read costs this share of the input rate (0.1 on other models); a 5-minute cache write 1.25x.
CACHE_READ: dict[str, float] = {"claude-opus-5-5": 0.05, "claude-sonnet-5-5": 0.05}
CACHE_WRITE = 1.25
BATCH = 0.5  # Message Batches: half price on every token

# Human-readable short labels for the report table.
LABELS: dict[str, str] = {
    "claude-opus-5-5":            "Opus 5.5",
    "claude-opus-4-8":            "Opus 4.8",
    "claude-sonnet-5-5":          "Sonnet 5.5",
    "claude-haiku-5-5":           "Haiku 5.5",
    "claude-sonnet-4-6":          "Sonnet 4.6",
    "claude-haiku-4-5":           "Haiku 4.5",
    "claude-haiku-4-5-20251001":  "Haiku 4.5",
    "gemini-2.5-flash":           "Gemini 2.5 Flash (native)",
    "google/gemini-2.5-flash":    "Gemini 2.5 Flash (OR)",
    "deepseek/deepseek-v4-flash": "DeepSeek v4-flash (OR)",
    "voyage-4-large":             "Voyage 4 Large",
    "rerank-2.5":                 "Voyage Rerank 2.5",
}

# Which provider each model needs — used by run.py to warn if a backend can't call it.
PROVIDER: dict[str, str] = {
    "claude-opus-5-5":            "anthropic",
    "claude-opus-4-8":            "anthropic",
    "claude-sonnet-5-5":          "anthropic",
    "claude-haiku-5-5":           "anthropic",
    "claude-sonnet-4-6":          "anthropic",
    "claude-haiku-4-5":           "anthropic",
    "claude-haiku-4-5-20251001":  "anthropic",
    "gemini-2.5-flash":           "gemini",
    "google/gemini-2.5-flash":    "openrouter",
    "deepseek/deepseek-v4-flash": "openrouter",
    "voyage-4-large":             "voyage",
    "rerank-2.5":                 "voyage",
}


def cost_usd(model_id: str, in_tok: int, out_tok: int, cache_write: int = 0, cache_read: int = 0,
             batch: bool = False) -> float:
    """Cost in USD for one call; ``in_tok`` is the input read neither from nor into the cache.
    Raises KeyError for unrecognised model IDs."""
    if model_id not in RATES:
        raise KeyError(
            f"Unknown model ID {model_id!r}. Known: {sorted(RATES)}"
        )
    prompt = in_tok + cache_write + cache_read
    cin, cout = LONG_PROMPT[model_id] if prompt > 100_000 and model_id in LONG_PROMPT else RATES[model_id]
    usd = (in_tok + cache_write * CACHE_WRITE + cache_read * CACHE_READ.get(model_id, 0.1)) / 1e6 * cin \
        + out_tok / 1e6 * cout
    return usd * BATCH if batch else usd


def label(model_id: str) -> str:
    return LABELS.get(model_id, model_id)
