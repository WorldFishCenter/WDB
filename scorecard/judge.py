"""The judge: does an answer state each expected fact, and does it make any trap claim?

One structured-output call per answered question (a live scorecard sends them all in one Message
Batch, at half price), pinned to an exact model id so a newer model
changes the scorecard only when the pin is bumped. The scorecard file's top-level ``rules`` go
into the instructions, so they apply to every question.
"""

from __future__ import annotations

import json
import time

JUDGE_MODEL = "claude-opus-5-5"

_SYSTEM = """You grade one answer from WDB, a knowledge base that answers only from its own sources.

You get the question, the answer as WDB rendered it (claims with their citations), and two numbered lists:
- MUST_INCLUDE: facts a correct answer states. An item is present when the answer states it, in any wording or language, or with the same number at the same precision or rounded consistently. A fact that appears only inside a citation's quoted passage or result rows, and not in a claim, still counts as present.
- MUST_NOT: wrong claims a weak answer would make. An item is present when the answer asserts it. Mentioning it in order to deny it is not asserting it.

Judge only what the answer says; do not use outside knowledge to fill gaps.

Rules that apply to every question:
{rules}"""



def _flags(n: int) -> dict:
    # one required key per numbered item: an array's length cannot be pinned by the schema
    keys = [str(i) for i in range(1, n + 1)]
    return {"type": "object", "properties": {k: {"type": "boolean"} for k in keys},
            "required": keys, "additionalProperties": False}


def _schema(n_include: int, n_not: int) -> dict:
    return {
        "type": "object",
        "properties": {"must_include": _flags(n_include), "must_not": _flags(n_not),
                       "reason": {"type": "string"}},
        "required": ["must_include", "must_not", "reason"],
        "additionalProperties": False,
    }


def _numbered(items: list[str]) -> str:
    return "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1)) or "(none)"


class LiveJudge:
    """``judge(question, answer_text, must_include, must_not)`` → ``{must_include, must_not, reason}``.

    The two lists come back as booleans in the order given (the model answers per item number).
    No server-side fallback model: a fallback would grade with an unpinned model, so a refusal is
    an error on that question.
    """

    def __init__(self, rules: list[str], client=None, model: str = JUDGE_MODEL):
        if client is None:
            import anthropic  # lazily, so the offline path needs no SDK

            client = anthropic.Anthropic()
        self.client = client
        self.model = model
        self.system = _SYSTEM.format(rules="\n".join(f"- {r}" for r in rules) or "(none)")

    def _params(self, question: str, answer_text: str, must_include: list[str], must_not: list[str]) -> dict:
        prompt = (f"QUESTION:\n{question}\n\nANSWER:\n{answer_text}\n\n"
                  f"MUST_INCLUDE:\n{_numbered(must_include)}\n\nMUST_NOT:\n{_numbered(must_not)}")
        return dict(
            model=self.model,
            max_tokens=16000,
            system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": "medium",
                           "format": {"type": "json_schema", "schema": _schema(len(must_include), len(must_not))}},
        )

    @staticmethod
    def _read(resp, must_include: list[str], must_not: list[str]) -> dict:
        if resp.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"judge stopped: {resp.stop_reason}")
        out = json.loads(next(b.text for b in resp.content if b.type == "text"))
        return {"must_include": [out["must_include"][str(i)] for i in range(1, len(must_include) + 1)],
                "must_not": [out["must_not"][str(i)] for i in range(1, len(must_not) + 1)],
                "reason": out["reason"]}

    def __call__(self, question: str, answer_text: str, must_include: list[str], must_not: list[str]) -> dict:
        resp = self.client.messages.create(**self._params(question, answer_text, must_include, must_not))
        return self._read(resp, must_include, must_not)

    def batch(self, asks: list[tuple[str, str, list[str], list[str]]], poll: float = 20) -> list[dict | Exception]:
        """Each ``(question, answer_text, must_include, must_not)`` judged in one Message Batch;
        an ask the batch could not judge comes back as its error."""
        if not asks:
            return []
        b = self.client.messages.batches.create(
            requests=[{"custom_id": str(i), "params": self._params(*a)} for i, a in enumerate(asks)])
        while b.processing_status != "ended":
            time.sleep(poll)
            b = self.client.messages.batches.retrieve(b.id)
        out: list = [RuntimeError("judge: no result in the batch")] * len(asks)
        for r in self.client.messages.batches.results(b.id):
            i = int(r.custom_id)  # results come in any order
            try:
                if r.result.type != "succeeded":
                    raise RuntimeError(f"judge: {r.result.type} in the batch")
                out[i] = self._read(r.result.message, asks[i][2], asks[i][3])
            except Exception as e:
                out[i] = e
        return out
