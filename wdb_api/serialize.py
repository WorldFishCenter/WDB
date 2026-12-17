"""Serialize a :class:`~wdb_contract.RouterAnswer` (§6 contract) to JSON-native dicts.

The read UI's whole job is to render the router's **honesty** — what each mode grounded, in
what artifact, and what no mode could ground — so this serializer **drops nothing the contract
carries** and **adds no interpretation of its own**. It is a faithful pass-through, not a view.

It is mode-aware only where the contract itself is: every ``Claim`` names its ``mode``, and a
claim's citation IS a *different artifact* per mode — Mode A's is a link triple, Mode B's
is a passage span + verbatim quote, Mode C's is the SQL + its result rows
(:mod:`wdb_contract.contract`). We key the citation shape off ``claim.mode`` for the UI, and capture **every** field
via :func:`dataclasses.asdict`, so a future contract change can never silently drop a field
here — the round-trip test pins exactly that.

The figures (Mode C), the merged ``associations`` (plain link dicts), and the ``unanswered`` list pass through unflattened. ``answered`` / ``verdict`` /
``modes_fired`` / ``modes_grounded`` are the contract's own computed views (not synthesis) —
included so the UI can show the routing/grounding posture without re-deriving it.

``verdict`` and ``unanswered_detail`` are additive: ``answered`` keeps its exact meaning and
``unanswered`` still serializes as rendered strings, so nothing that reads the old keys
changes. ``verdict`` is what lets the UI tell a **verified negative** ("we checked the graph
and it records no connection" — a correct answer) apart from an ungrounded refusal ("the
knowledge base doesn't cover this"). It could not, before: the router discarded the
distinction, so the UI inferred refusal from three empty lists and mislabelled Mode A's
honest negative.
"""

from __future__ import annotations

from dataclasses import asdict


def serialize_citation(citation) -> dict:
    """One citation → dict, with **every** field of whichever mode's ``Citation`` this is.

    ``asdict`` captures the full native shape (A: ``locator``/``confidence``; B:
    ``quote``/``location``/``nodes``; C: ``sql``/``result``) — so no mode's citation richness
    is collapsed. The owning claim's ``mode`` tells the UI which shape to expect.
    """
    return asdict(citation)


def serialize_claim(claim) -> dict:
    """One native A/B/C ``Claim`` → dict: its mode tag, prose, and ≥1 native citation.

    The §6 invariant "no claim without a citation" is enforced inside each mode (the contract
    cannot represent a citation-less claim), so faithful serialization preserves it for free.
    """
    return {
        "mode": claim.mode,
        "text": claim.text,
        "citations": [serialize_citation(c) for c in claim.citations],
    }


def serialize_figure(figure) -> dict:
    """One Mode-C ``Figure`` → ``{spec, query, result}`` — the chart ships with its own SQL."""
    return asdict(figure)


def serialize_unanswered(item) -> dict:
    """One ``Unanswered`` → dict: the stable ``code``, the rendered prose, and any candidates.

    ``code`` is the field to branch on; ``text`` is for display. Mode C's disambiguation
    candidates ride here now — they used to be flattened into the prose and lost.
    """
    return {
        "part": item.part,
        "mode": item.mode,
        "code": item.code.value,
        "detail": item.detail,
        "text": item.text,
        "candidates": list(item.candidates),
    }


def serialize_route(route) -> dict:
    """One ``Route`` → ``{mode, reason}`` — the signal that selected the mode (transparency)."""
    return {"mode": route.mode, "reason": route.reason}


def serialize_answer(answer) -> dict:
    """A whole :class:`RouterAnswer` → a JSON-native dict, nothing flattened or dropped.

    Every part the contract carries is here: the per-mode ``claims`` with their native
    citations, the merged graph ``associations``, Mode-C ``figures``, and the ``unanswered``
    list (stated, never hidden — §6 r4). The values are all JSON-native already (Mode C
    coerces DuckDB Decimals to float at the executor; associations are str/num dicts),
    so the result serializes with ``json.dumps`` as-is.
    """
    return {
        "question": answer.question,
        "answered": answer.answered,
        "verdict": answer.verdict.value,            # GROUNDED | VERIFIED_NEGATIVE | UNGROUNDED
        "modes_fired": answer.modes_fired,          # modes routed-to
        "modes_grounded": answer.modes_grounded,    # modes that actually contributed
        "routes": [serialize_route(r) for r in answer.routes],
        "claims": [serialize_claim(c) for c in answer.claims],
        "associations": [dict(e) for e in answer.associations],
        "figures": [serialize_figure(f) for f in answer.figures],
        "unanswered": [u.text for u in answer.unanswered],           # unchanged wire shape
        "unanswered_detail": [serialize_unanswered(u) for u in answer.unanswered],
    }


def serialize_reply(reply) -> dict:
    """One consultation :class:`~wdb_contract.Reply` → dict: its parts in order, each a claim with its
    native citations or ``{"type": "advice", "text"}``, and its gaps. The answers it asked are
    serialized on their own, with :func:`serialize_answer`."""
    from wdb_contract import Advice

    return {
        "parts": [{"type": "advice", "text": p.text} if isinstance(p, Advice)
                  else {"type": "claim", **serialize_claim(p)} for p in reply.parts],
        "unanswered": [u.text for u in reply.unanswered],
        "unanswered_detail": [serialize_unanswered(u) for u in reply.unanswered],
    }
