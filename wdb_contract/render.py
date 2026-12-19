"""Rendering the contract for a terminal — the one per-mode citation switch.

A citation IS a different artifact per mode, so *something* has to switch on ``claim.mode``; it
happens here and nowhere else. The scorecard's judge reads :func:`render`'s output.
"""

from __future__ import annotations

import json
import re


def citation_lines(mode: str, cit, *, indent: str = "      ", quote_len: int = 200) -> list[str]:
    """One citation → terminal lines, keyed off the owning claim's mode.

    Mode A prints the edge triple and its confidence tag; Mode B the span, the verbatim quote
    and the graph nodes it joins to; Mode C the SQL and its result rows — because for Mode C
    the citation *is* the computation (§6 rule 3).
    """
    out = [f"{indent}source : {cit.source_file}"]
    if cit.item:
        out.append(f"{indent}item   : {cit.title} ({cit.item})")
    if mode == "A":
        out.append(f"{indent}edge   : {cit.subject} --{cit.relation}--> {cit.object}  [{cit.confidence}]")
        if cit.note:
            out.append(f"{indent}at     : {cit.note}")
    elif mode == "B":
        if cit.note:
            out.append(f"{indent}note   : {cit.note}")
        out.append(f"{indent}span   : {cit.location}")
        out.append(f"{indent}quote  : {cit.quote[:quote_len].replace(chr(10), ' ').strip()}…")
        out.append(f"{indent}nodes  : {', '.join(cit.nodes) or '—'}")
    elif mode == "C":
        out.append(f"{indent}note   : {cit.note}")
        out.append(f"{indent}sql    : " + cit.sql.replace("\n", f"\n{indent}         "))
        out.append(f"{indent}result : " + json.dumps(cit.result))
        if cit.grain:
            out.append(f"{indent}grain  : one row is {cit.grain}")
        out.extend(f"{indent}assumed: {a}" for a in cit.assumptions)
    return out


def source_line(cit) -> str:
    """A citation in one line a reader can check, for an answer copied or exported (T47): its item,
    then the link it states, where in it and the quote, or the query computed."""
    title = (cit.title or cit.source_file) + (f" (as of {cit.as_of})" if cit.as_of else "")
    mode = type(cit).__name__[-1]
    if mode == "A":
        note = f" (“{cit.note}”)" if cit.note else ""
        return f"{title}. Link: {cit.subject} {cit.relation.replace('_', ' ').strip()} {cit.object}{note}"
    if mode == "B":
        quote = " ".join(re.sub(r"^#{1,6}\s+|\*\*|__", "", cit.quote, flags=re.M).split())
        return f"{title}{', ' + cit.location if cit.location else ''}. “{quote}”"
    return f"{title}. Computed: {' '.join(cit.sql.split())}"


def claim_lines(claim, *, index: int | None = None, indent: str = "      ") -> list[str]:
    """One claim and every citation under it."""
    head = f"CLAIM {index} [{claim.mode}]: {claim.text}" if index is not None \
        else f"CLAIM [{claim.mode}]: {claim.text}"
    out = [head]
    for cit in claim.citations:
        # A citation's type is its mode: a consultation's claim may cite several modes (Reply).
        out.extend(citation_lines(type(cit).__name__[-1], cit, indent=indent))
    return out


def figure_lines(fig, *, indent: str = "  ") -> list[str]:
    """A Mode-C figure always prints with the SQL behind it — never a bare chart (§8)."""
    return [
        f"FIGURE {fig.spec}",
        f"{indent}query  : " + fig.query.replace("\n", f"\n{indent}         "),
        f"{indent}result : " + json.dumps(fig.result),
    ]


def association_lines(edges: list, *, limit: int = 8, indent: str = "  ") -> list[str]:
    """The merged graph edges, truncated — each with its EXTRACTED / INFERRED tag (§7)."""
    out = [f"ASSOCIATIONS ({len(edges)} edge(s)):"]
    for e in edges[:limit]:
        conf = e.get("confidence", "")
        out.append(f"{indent}{e.get('source')} --{e.get('relation', '?')}--> "
                   f"{e.get('target')}  [{conf}]")
    return out


def unanswered_lines(items, *, indent: str = "  ") -> list[str]:
    """§6 rule 4 — stated, never hidden. The code is printed alongside the prose."""
    out = ["UNANSWERED (no mode could ground — stated, not hidden):"]
    for u in items:
        out.append(f"{indent}• [{u.code.value}] {u.text}")
        if u.candidates:
            out.append(f"{indent}  candidates: {', '.join(u.candidates)}")
    return out


def render(ans) -> str:
    """A whole :class:`RouterAnswer` for a terminal (the scorecard's judge reads this)."""
    from .contract import Verdict

    out: list[str] = [f"Q: {ans.question}"]
    routed = ", ".join(f"{r.mode} ({r.reason})" for r in ans.routes)
    out.append(f"ROUTED → {routed}")
    out.append(f"GROUNDED BY → {', '.join(ans.modes_grounded) or '— (nothing)'}\n")

    for i, claim in enumerate(ans.claims, 1):
        out.extend(claim_lines(claim, index=i))

    if ans.associations:
        out.append("")
        out.extend(association_lines(ans.associations, limit=12))

    for fig in ans.figures:
        out.append("")
        out.extend(figure_lines(fig))

    if ans.verdict is Verdict.VERIFIED_NEGATIVE:
        # the graph was consulted and records no connection — a correct answer, not a
        # coverage failure. Before the shared contract this verdict died at the merge.
        out.append("\nVERDICT: verified negative (checked, and the answer is no)")

    if ans.unanswered:
        out.append("")
        out.extend(unanswered_lines(ans.unanswered))

    return "\n".join(out)
