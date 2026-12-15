"""The scorecard: run the reviewed reference questions through the router and measure it.

The questions live with the knowledge base (``<KB>/.scorecard/questions.toml``), never in this
repo, because they quote private data. Only questions with ``reviewed = true`` count; the group
is the first letter of the id (A graph, B passages, C numbers, X blended, R must refuse,
L non-English).

Per question: routing (modes routed == modes expected), expect (answer / no_connection /
refuse vs the answer's verdict), the judge's must_include / must_not, source recall, Mode A
cite-check, and Mode C's exact numbers. Refusal precision and recall are computed over a group.
"""

from __future__ import annotations

import posixpath
import re
import tomllib
from pathlib import Path

from wdb_contract import CitationC, UnansweredCode, Verdict
from wdb_router import compose, route
from wdb_router.cli import render

GROUPS = "ABCXRL"
_GOT = {Verdict.GROUNDED: "answer", Verdict.VERIFIED_NEGATIVE: "no_connection",
        Verdict.UNGROUNDED: "refuse"}
_NUMBER = re.compile(r"-?[\d,]*\.?\d+%?")


def load(path: Path | str) -> tuple[list[str], list[dict]]:
    """The file's ``rules`` and its reviewed questions."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return data.get("rules", []), [q for q in data["q"] if q.get("reviewed") is True]


def _cited(ans) -> set[str]:
    """KB-relative paths the answer cites: each source file and its companion note."""
    out: set[str] = set()
    for claim in ans.claims:
        for c in claim.citations:
            out.add(c.source_file)
            note = c.note.split("#")[0]
            if note.endswith(".md"):  # Mode C names its note relative to the CSV's folder
                out.add(note if "/" in note else posixpath.join(posixpath.dirname(c.source_file), note))
    return out


def _result_numbers(ans) -> list[float]:
    rows = [r for claim in ans.claims for c in claim.citations if isinstance(c, CitationC) for r in c.result]
    rows += [r for f in ans.figures for r in f.result]
    return [v for r in rows for v in r.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]


def _matches(expected: str, values: list[float]) -> bool:
    """``expected`` is in ``values`` at the precision it is written with (``12.5%`` also matches 0.125)."""
    s = expected.replace(",", "").rstrip("%")
    places = len(s.split(".")[1]) if "." in s else 0
    e = float(s)
    return any(round(v, places) == e or (expected.endswith("%") and round(v * 100, places) == e)
               for v in values)


def _cite_check(ans) -> bool | None:
    """Mode A's mechanical cite-check: True passed, False failed, None the reasoner did not run."""
    codes = {u.code for u in ans.unanswered if u.mode == "A"}
    if "cite-check failed" in ans.path or UnansweredCode.CITE_CHECK_DOWNGRADE in codes:
        return False
    if ans.path == "reasoning" and any(c.mode == "A" for c in ans.claims):
        return True
    return None


def score(q: dict, backends, judge=None) -> dict:
    """Run one question through the router and measure it. ``judge`` None: must_* not judged."""
    decision = route(q["question"])
    ans = compose(q["question"], decision, backends)
    got = _GOT[ans.verdict]
    text = render(ans)
    inc, mnot = q.get("must_include", []), q.get("must_not", [])

    judged = None
    if got == "refuse":  # nothing was said, so nothing was included and no trap was claimed
        judged = {"must_include": [False] * len(inc), "must_not": [False] * len(mnot), "reason": "refused"}
    elif not inc and not mnot:
        judged = {"must_include": [], "must_not": [], "reason": ""}
    elif judge is not None:
        judged = judge(q["question"], text, inc, mnot)

    expected_src = set(q.get("sources", []))
    cited = _cited(ans)
    numbers = [x.strip() for x in inc if _NUMBER.fullmatch(x.strip())]
    c_exact = None
    if "C" in q["modes"] and q["expect"] == "answer" and numbers:
        values = _result_numbers(ans)
        c_exact = all(_matches(n, values) for n in numbers)

    correct = None
    if judged is not None:
        correct = got == q["expect"] and all(judged["must_include"]) and not any(judged["must_not"])

    return {
        "id": q["id"], "group": q["id"][0], "lang": q.get("lang", ""),
        "expect": q["expect"], "got": got, "expect_ok": got == q["expect"],
        "modes_expected": sorted(q["modes"]), "modes_routed": sorted(decision.modes),
        "routing_ok": set(decision.modes) == set(q["modes"]),
        "must_include": None if judged is None else judged["must_include"],
        "must_not": None if judged is None else judged["must_not"],
        "judge_reason": None if judged is None else judged["reason"],
        "correct": correct,
        "sources_expected": sorted(expected_src), "sources_cited": sorted(cited),
        "source_recall": len(expected_src & cited) / len(expected_src) if expected_src else None,
        "cite_check": _cite_check(ans), "c_exact": c_exact,
        "unanswered": [u.code.value for u in ans.unanswered],
        "answer": text,
    }


def _rate(hits: list) -> str:
    vals = [h for h in hits if h is not None]
    return f"{sum(vals)}/{len(vals)}" if vals else "—"


def summarize(results: list[dict]) -> list[dict]:
    """One row per group, then ALL: counts as ``hits/applicable``; recall as a mean."""
    rows = []
    for g in [*GROUPS, "ALL"]:
        rs = [r for r in results if g == "ALL" or r["group"] == g]
        if not rs:
            continue
        ok = [r for r in rs if "error" not in r]
        refused = [r["got"] == "refuse" for r in ok]
        should = [r["expect"] == "refuse" for r in ok]
        tp = sum(a and b for a, b in zip(refused, should))
        recalls = [r["source_recall"] for r in ok if r["source_recall"] is not None]
        inc = [x for r in ok if r["must_include"] is not None for x in r["must_include"]]
        mnot = [x for r in ok if r["must_not"] is not None for x in r["must_not"]]
        rows.append({
            "group": g, "n": len(rs), "errors": len(rs) - len(ok),
            "correct": _rate([r["correct"] for r in ok]),
            "routing": _rate([r["routing_ok"] for r in ok]),
            "expect": _rate([r["expect_ok"] for r in ok]),
            "must_include": _rate(inc),
            "must_not_hit": _rate(mnot),
            "source_recall": f"{sum(recalls) / len(recalls):.2f}" if recalls else "—",
            "refusal_precision": f"{tp}/{sum(refused)}" if sum(refused) else "—",
            "refusal_recall": f"{tp}/{sum(should)}" if sum(should) else "—",
            "cite_check": _rate([r["cite_check"] for r in ok]),
            "c_exact": _rate([r["c_exact"] for r in ok]),
        })
    return rows


def table(rows: list[dict]) -> str:
    cols = list(rows[0])
    width = {c: max(len(c), *(len(str(r[c])) for r in rows)) for c in cols}
    line = lambda r: "  ".join(str(r[c]).ljust(width[c]) for c in cols)  # noqa: E731
    return "\n".join([line({c: c for c in cols}), *map(line, rows)])
