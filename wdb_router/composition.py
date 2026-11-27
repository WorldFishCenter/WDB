"""The composition half of the router's seam — dispatch a decision, merge into one §6 answer.

:func:`compose` is given a :class:`~wdb_router.contract.RoutingDecision` (it does **not**
decide routing) and a :class:`~wdb_router.backends.Backends`, dispatches **exactly** the
modes the decision names by calling their real library entry points
(``mode_a.answer_question`` / ``mode_b.answer_question`` / ``mode_c.answer_question``), and
merges their §6 fragments into one :class:`~wdb_router.contract.RouterAnswer`. It
reimplements no mode.

:func:`answer` is the one-pass tie-point between :func:`~wdb_router.routing.route` and
:func:`compose`.
"""

from __future__ import annotations

from wdb_contract import merge

from .backends import Backends, replay_backends
from .contract import RouterAnswer, RoutingDecision
from .routing import route


def _run_mode_a(question: str, b: Backends):
    from mode_a import answer_question

    return answer_question(question, b.a_reasoner, b.a_graph)


def _run_mode_b(question: str, b: Backends):
    from mode_b.pipeline import answer_question

    return answer_question(
        question,
        b.b_retriever,
        b.b_synth,
        b.nodes,
        b.links,
        root=b.root,
        known_initiatives=b.known_initiatives,
    )


def _run_mode_c(question: str, b: Backends):
    from mode_c.pipeline import answer_question

    return answer_question(question, b.c_resolver, b.catalog)


def compose(question: str, decision: RoutingDecision, backends: Backends) -> RouterAnswer:
    """Dispatch the decision's modes and assemble their fragments into one §6 answer.

    Modes are dispatched in a fixed A→B→C order for deterministic output, regardless of the
    order signals fired in. Each mode already returns the §6 shape and enforces "no claim
    without a citation"; merging is :func:`wdb_contract.merge` — concatenate, de-dup
    associations by edge triple, and carry every field.
    """
    ra = RouterAnswer(question=question, routes=list(decision.routes))
    fired = set(decision.modes)

    if "A" in fired:
        merge(ra, _run_mode_a(question, backends))
    if "B" in fired:
        merge(ra, _run_mode_b(question, backends))
    if "C" in fired:
        merge(ra, _run_mode_c(question, backends))

    return ra


def answer(
    question: str,
    backends: Backends | None = None,
    decision: RoutingDecision | None = None,
) -> RouterAnswer:
    """Route, dispatch, and compose — one pass.

    ``decision`` is normally derived from the question; tests/callers may pass an explicit
    one to force a mode set. ``backends`` defaults to the deterministic Replay backends.
    """
    backends = backends or replay_backends()
    decision = decision if decision is not None else route(question)
    return compose(question, decision, backends)
