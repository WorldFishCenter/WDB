"""The scorecard: run the reviewed reference questions through answering and measure it.

The questions live with the knowledge base (``<KB>/.scorecard/questions.toml``), never in this
repo, because they quote private data. Only questions with ``reviewed = true`` count; the group
is the first letter of the id (A graph, B passages, C numbers, X blended, R must refuse,
L non-English).

Per question: routing (modes routed == modes expected), expect (answer / no_connection /
refuse vs the answer's verdict), the judge's must_include / must_not, source recall, Mode A
cite-check, and Mode C's exact numbers. Refusal precision and recall are computed over a group.

Questions run on the new store (``wdb_answer``) as the user :data:`USER`, over the organisation's
items. Their ``sources`` are still folder paths of the old knowledge base; :func:`source_items` maps
each to the item it was loaded as (T19), so source recall compares items with the items cited.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path, PurePosixPath

from wdb_answer import answer
from wdb_contract import CitationC, UnansweredCode, Verdict
from wdb_contract import render

GROUPS = "ABCXRL"
USER = "scorecard"  # reads only organisation items
_NOTE = re.compile(r"_(dict|context)\.md$")
_GOT = {Verdict.GROUNDED: "answer", Verdict.VERIFIED_NEGATIVE: "no_connection",
        Verdict.UNGROUNDED: "refuse"}
_NUMBER = re.compile(r"-?[\d,]*\.?\d+%?")


def load(path: Path | str) -> tuple[list[str], list[dict]]:
    """The file's ``rules`` and its reviewed questions."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return data.get("rules", []), [q for q in data["q"] if q.get("reviewed") is True]


def source_items(sources: list[str], items) -> set[str]:
    """Each source's item id: a file by its name; a companion note (``_dict.md``, ``_context.md``)
    by its original's, which it was imported into. A source no item matches stays as its path, so
    it counts as missed."""
    by_name = {PurePosixPath(i.file).name: i.id for i in items if i.file}
    by_stem = {PurePosixPath(n).stem: i for n, i in by_name.items()}
    out = set()
    for s in sources:
        name = PurePosixPath(s).name
        note = _NOTE.search(name)
        out.add((by_stem.get(name[:note.start()]) if note else by_name.get(name)) or s)
    return out


def _cited(ans) -> set[str]:
    """The items the answer cites."""
    return {c.item for claim in ans.claims for c in claim.citations if c.item}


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
    ans = answer(q["question"], USER, "org", backends)
    routed = sorted({r.mode for r in ans.routes})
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

    expected_src = source_items(q.get("sources", []), backends.store.items(USER, "org"))
    cited = _cited(ans)
    numbers = [x.strip() for x in inc if _NUMBER.fullmatch(x.strip())]
    c_exact = None
    if "C" in q["modes"] and q["expect"] == "answer" and numbers:
        values = _result_numbers(ans)
        c_exact = all(_matches(n, values) for n in numbers)

    r = {
        "id": q["id"], "group": q["id"][0], "lang": q.get("lang", ""),
        "expect": q["expect"], "got": got, "expect_ok": got == q["expect"],
        "modes_expected": sorted(q["modes"]), "modes_routed": routed,
        "routing_ok": set(routed) == set(q["modes"]),
        "must_include": None, "must_not": None, "judge_reason": None, "correct": None,
        "sources_expected": sorted(expected_src), "sources_cited": sorted(cited),
        "source_recall": len(expected_src & cited) / len(expected_src) if expected_src else None,
        "cite_check": _cite_check(ans), "c_exact": c_exact,
        "unanswered": [u.code.value for u in ans.unanswered],
        "answer": text,
    }
    return r if judged is None else with_verdict(r, judged)


def with_verdict(r: dict, judged: dict) -> dict:
    """A scored question with the judge's verdict on its checks (``score`` without a judge leaves it out)."""
    return r | {"must_include": judged["must_include"], "must_not": judged["must_not"],
                "judge_reason": judged["reason"],
                "correct": r["expect_ok"] and all(judged["must_include"]) and not any(judged["must_not"])}


def _rate(hits: list) -> str:
    vals = [h for h in hits if h is not None]
    return f"{sum(vals)}/{len(vals)}" if vals else "—"


def summarize(results: list[dict]) -> list[dict]:
    """One row per group, then ALL, then one per expected mode (``mode A`` holds every question
    that expects A, blended ones too): counts as ``hits/applicable``; recall as a mean."""
    rows = []
    slices = [(g, lambda r, g=g: g == "ALL" or r["group"] == g) for g in [*GROUPS, "ALL"]]
    slices += [(f"mode {m}", lambda r, m=m: m in r.get("modes_expected", [])) for m in "ABC"]
    for g, keep in slices:
        rs = [r for r in results if keep(r)]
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
