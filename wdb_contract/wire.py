"""The wire form: an answer or a consultation reply as the API sends it and a conversation keeps it.

Encoded and decoded here and nowhere else, so the API, consulting and the read UI's fixtures share
one shape. Each citation carries its ``type`` ("A", "B" or "C"); nothing is written into a claim's
text to be parsed back. :func:`from_wire` also reads turns kept before the ``type`` tag existed.
"""

from __future__ import annotations

import re
from dataclasses import asdict

from .contract import (Advice, Citation, CitationA, CitationB, CitationC, Claim, Figure, Idea, Proposed, Reply,
                       Route, RouterAnswer, Unanswered, UnansweredCode, Verdict)

_TYPES = {"A": CitationA, "B": CitationB, "C": CitationC}
_LETTER = {cls: letter for letter, cls in _TYPES.items()}


def to_wire(x: RouterAnswer | Reply) -> dict:
    """A whole answer or reply → JSON-native dict, nothing flattened or dropped."""
    if isinstance(x, Reply):
        return {"parts": [{"type": "advice", "text": p.text} if isinstance(p, Advice)
                          else {"type": "claim", **_claim(p)} for p in x.parts],
                "unanswered": [u.text for u in x.unanswered],
                "unanswered_detail": [_unanswered(u) for u in x.unanswered],
                "notice": x.notice,
                "ideas": [asdict(i) | {"shares": list(i.shares)} for i in x.ideas],
                "proposals": [_proposed(p) for p in x.proposals]}
    return {
        "question": x.question,
        "answered": x.answered,
        "verdict": x.verdict.value,
        "modes_fired": x.modes_fired,
        "modes_grounded": x.modes_grounded,
        "routes": [{"mode": r.mode, "reason": r.reason} for r in x.routes],
        "claims": [_claim(c) for c in x.claims],
        "associations": [dict(e) for e in x.associations],
        "figures": [asdict(f) for f in x.figures],
        "unanswered": [u.text for u in x.unanswered],
        "unanswered_detail": [_unanswered(u) for u in x.unanswered],
        "proposals": [_proposed(p) for p in x.proposals],
    }


def from_wire(d: dict) -> RouterAnswer | Reply:
    """A dict :func:`to_wire` wrote, now or before the ``type`` tag → the contract's types."""
    unanswered = [Unanswered(part=u["part"], mode=u["mode"], code=UnansweredCode(u["code"]),
                             detail=u["detail"], candidates=tuple(u.get("candidates", ())))
                  for u in d.get("unanswered_detail", [])]
    proposals = [Proposed(**p | {"authors": tuple(p["authors"])}) for p in d.get("proposals", [])]
    if "parts" in d:
        return Reply(parts=[Advice(p["text"]) if p["type"] == "advice" else _claim_from(p) for p in d["parts"]],
                     unanswered=unanswered, notice=d.get("notice", ""),
                     ideas=[Idea(**i | {"shares": tuple(i["shares"])}) for i in d.get("ideas", [])],
                     proposals=proposals)
    return RouterAnswer(question=d.get("question", ""),
                        routes=[Route(**r) for r in d.get("routes", [])],
                        claims=[_claim_from(c) for c in d.get("claims", [])],
                        associations=[dict(e) for e in d.get("associations", [])],
                        figures=[Figure(**f) for f in d.get("figures", [])],
                        unanswered=unanswered,
                        negative=d.get("verdict") == Verdict.VERIFIED_NEGATIVE.value,
                        proposals=proposals)


def _claim(c: Claim) -> dict:
    return {"mode": c.mode, "text": c.text, "citations": [_citation(ct) for ct in c.citations]}


def _citation(c: Citation) -> dict:
    return {"type": _LETTER[type(c)], **{k: list(v) if isinstance(v, tuple) else v for k, v in asdict(c).items()}}


def _proposed(p: Proposed) -> dict:
    return asdict(p) | {"authors": list(p.authors)}


def _unanswered(u: Unanswered) -> dict:
    return {"part": u.part, "mode": u.mode, "code": u.code.value, "detail": u.detail, "text": u.text,
            "candidates": list(u.candidates)}


def _claim_from(d: dict) -> Claim:
    return Claim(text=d["text"], mode=d["mode"], citations=tuple(_citation_from(c) for c in d["citations"]))


# ponytail: legacy, for turns kept before the type tag; delete once no conversation holds one.
_LOCATOR = re.compile(r"^(.*?) --(.+?)--> (.*)$")


def _citation_from(d: dict) -> Citation:
    d = dict(d)
    letter = d.pop("type", None) or ("A" if "locator" in d else "C" if "sql" in d else "B")
    if "locator" in d:
        m = _LOCATOR.match(d.pop("locator"))
        d |= dict(zip(("subject", "relation", "object"), m.groups() if m else ("", "", "")))
    for k in ("nodes", "assumptions"):
        if k in d:
            d[k] = tuple(d[k])
    return _TYPES[letter](**d)
