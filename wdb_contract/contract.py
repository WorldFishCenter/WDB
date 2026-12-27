"""The §6 answer contract — declared once, for answering, the API and the scorecard.

Declared in one place because copies drift: when each mode declared its own ``Answer``, a
verified "not connected" and Mode C's disambiguation candidates were dropped at the merge and
reached the UI as a coverage refusal ("the knowledge base doesn't cover this").

What lives here (architecture §7):

* :class:`CitationA` / :class:`CitationB` / :class:`CitationC` — a citation IS a different
  artifact per mode: a graph edge triple, a passage span + verbatim quote + nodes, or the SQL
  plus its result rows. The three shapes stay distinct on purpose; what is shared is that they
  are declared in one place and rendered by one function (:mod:`wdb_contract.render`).
* :class:`Claim` — prose + ``mode`` + ≥1 citation. Rule 1 ("a claim with zero citations is NOT
  emitted") is enforced in :meth:`Claim.__post_init__`, so the contract cannot represent a
  violation.
* :class:`Verdict` — the piece that was missing. A fragment is ``GROUNDED``,
  ``VERIFIED_NEGATIVE`` (we checked and the answer is *no* — Mode A's honesty mechanism), or
  ``UNGROUNDED`` (we could not ground it). ``answered`` is derived from it rather than
  re-inferred from empty lists at each layer.
* :class:`Unanswered` — rule 4's entries, typed. ``code`` is what tests assert on;
  ``detail`` is the prose, free to reword.
* :class:`Answer` — one shape, with the per-mode payloads (``associations``, ``figures``) as
  declared fields rather than placeholder lists each mode carried for another mode's benefit.

The wire form (what the API sends and conversations keep) is :mod:`wdb_contract.wire`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


# --------------------------------------------------------------------------- #
# citations — one per mode, declared once
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class CitationA:
    """Mode A: the graph edge that grounds the relationship (§6)."""

    source_file: str       # the original file name of the item that states the link
    note: str              # the link's supporting quote ("" if none)
    subject: str           # the edge triple, as the things' names
    relation: str
    object: str
    confidence: str        # EXTRACTED | INFERRED (§7: prefer EXTRACTED, flag INFERRED)
    item: str = ""         # the item that states it
    title: str = ""        # that item's title
    as_of: str = ""        # when that item's content is from (Item.as_of)


@dataclass(frozen=True)
class CitationB:
    """Mode B: the passage span + verbatim quote."""

    source_file: str          # the original file name of the item
    note: str                 # unused ("")
    location: str             # where in the item, e.g. "page 2"
    quote: str                # the verbatim passage text (the span)
    nodes: tuple[str, ...]    # unused (empty)
    item: str = ""            # the item the passage is from
    title: str = ""           # that item's title
    as_of: str = ""           # when that item's content is from (Item.as_of)


@dataclass(frozen=True)
class CitationC:
    """Mode C: the SQL plus its result rows — the citation IS the computation (§6 rule 3)."""

    source_file: str        # the dataset's original file name
    note: str               # unused ("")
    sql: str                # the exact query
    result: list[dict]      # the result row(s)
    item: str = ""          # the dataset item queried
    title: str = ""         # that item's title
    as_of: str = ""         # when that item's content is from (Item.as_of)
    grain: str = ""         # what one row of the dataset records (T25)
    assumptions: tuple[str, ...] = ()  # what the query assumed to answer the question


Citation = CitationA | CitationB | CitationC


# --------------------------------------------------------------------------- #
# claims & figures
# --------------------------------------------------------------------------- #

class ClaimWithoutCitation(ValueError):
    """§6 rule 1 violated: a claim was built with no citation to ground it."""


@dataclass(frozen=True)
class Claim:
    """One grounded statement, traceable to the mode and source that produced it.

    ``mode`` is required — it is what tells a reader (and the renderer) which citation shape
    to expect, so it must never be a default that a caller can forget to override.
    """

    text: str
    citations: tuple[Citation, ...]
    mode: str

    def __post_init__(self) -> None:
        # §6 rule 1: "a claim with zero citations is NOT emitted". Enforcing it here means the
        # contract cannot represent an un-sourced claim, so no caller has to remember the rule.
        if not self.citations:
            raise ClaimWithoutCitation(
                f"Mode {self.mode} claim has no citation: {self.text[:80]!r}"
            )


@dataclass(frozen=True)
class Figure:
    """A Mode-C chart that ships with the SQL that produced it (§6, §8)."""

    spec: dict
    query: str
    result: list[dict]


@dataclass(frozen=True)
class Proposed:
    """A passage of an idea or proposal in the reader's scope (architecture §7): what it plans or
    claims, not checked. Shown apart from the answer as what its item says, never evidence, so it
    carries no citation and no claim rests on it."""

    item: str
    title: str
    authors: tuple[str, ...]
    date: str              # the date the item states ("" if none)
    quote: str             # the passage, verbatim
    location: str = ""     # where in the item, e.g. "page 2"
    score: float = 0.0     # the reranker's, against the question it was found for


# --------------------------------------------------------------------------- #
# verdict & unanswered
# --------------------------------------------------------------------------- #

class Verdict(str, Enum):
    """What a fragment (or the merged answer) actually determined.

    The distinction ``VERIFIED_NEGATIVE`` vs ``UNGROUNDED`` is the honesty property the whole
    design rests on: "we checked, and the answer is no" is a *correct answer*, not a coverage
    failure. Mode A produces it from a disconnected subgraph (no direct edge, no ≤2-hop path);
    Mode C's empty-result and unbound-column refusals are coverage failures, not negatives.
    """

    GROUNDED = "GROUNDED"
    VERIFIED_NEGATIVE = "VERIFIED_NEGATIVE"
    UNGROUNDED = "UNGROUNDED"


class UnansweredCode(str, Enum):
    """Why a part could not be grounded — the stable key, distinct from its prose.

    Assert on these, never on ``detail``. Every value names a real refusal arm that exists in
    a mode today; the mode that owns each is noted.
    """

    # Mode A
    NO_ENTITY_MATCH = "NO_ENTITY_MATCH"           # no graph entity in the question matched a node
    NO_RELATIONSHIP = "NO_RELATIONSHIP"           # entity exists, records no relationship
    NOT_CONNECTED = "NOT_CONNECTED"               # verified negative — pairs with VERIFIED_NEGATIVE
    CITE_CHECK_DOWNGRADE = "CITE_CHECK_DOWNGRADE"  # reasoning failed the mechanical cite-check
    # Mode B
    NO_PASSAGE = "NO_PASSAGE"                     # retrieval returned nothing at all
    THIN_RETRIEVAL = "THIN_RETRIEVAL"             # top passage below the rerank / cosine floor
    NO_COVERAGE = "NO_COVERAGE"                   # no indexed doc covers the asked initiative
    NO_CITABLE_PASSAGE = "NO_CITABLE_PASSAGE"     # synthesis cited nothing quotable
    # Mode C
    NO_TABLE_RESOLVED = "NO_TABLE_RESOLVED"       # the resolver could not bind a table/column
    NEEDS_DISAMBIGUATION = "NEEDS_DISAMBIGUATION"  # several tables match; carries `candidates`
    OUT_OF_BAND = "OUT_OF_BAND"                   # the vetted-band gate refused the resolution
    EMPTY_RESULT = "EMPTY_RESULT"                 # the query matched 0 rows
    EXECUTION_FAILED = "EXECUTION_FAILED"         # e.g. a column that fails to bind
    # any mode, offline
    NO_RECORDED_REPLAY = "NO_RECORDED_REPLAY"     # Replay backend has no fixture for this question
    UNSPECIFIED = "UNSPECIFIED"


@dataclass(frozen=True)
class Unanswered:
    """One part of the question no mode could ground — stated, never hidden (§6 rule 4).

    ``__str__`` renders the same ``"{part} — {detail}"`` prose the system emitted before this
    module existed, so every renderer and the wire format are unchanged.
    """

    part: str
    mode: str
    code: UnansweredCode
    detail: str
    candidates: tuple[str, ...] = ()   # NEEDS_DISAMBIGUATION carries its candidates structurally

    @property
    def text(self) -> str:
        return f"{self.part} — {self.detail}"

    def __str__(self) -> str:
        return self.text


# --------------------------------------------------------------------------- #
# the answer
# --------------------------------------------------------------------------- #

@dataclass
class Answer:
    """One mode's §6 fragment, and — after :func:`merge` — the whole answer.

    ``negative`` is set only by a mode that *verified* the answer is "no". Everything else
    follows from the payload, so no layer re-derives ``answered`` from empty lists.
    """

    claims: list[Claim] = field(default_factory=list)
    associations: list = field(default_factory=list)    # graph edges (Mode A + Mode B)
    figures: list[Figure] = field(default_factory=list)  # Mode C only
    unanswered: list[Unanswered] = field(default_factory=list)
    negative: bool = False                               # a verified "the answer is no"
    path: str = ""                                       # which path produced this (Mode A)
    proposals: list[Proposed] = field(default_factory=list)  # Mode B: what ideas say, apart, never evidence

    @property
    def verdict(self) -> Verdict:
        if self.claims or self.figures:
            return Verdict.GROUNDED
        return Verdict.VERIFIED_NEGATIVE if self.negative else Verdict.UNGROUNDED

    @property
    def answered(self) -> bool:
        # a verified not-connected verdict IS a correct answer (the answer is "no")
        return self.verdict is not Verdict.UNGROUNDED


def refusal(question: str, mode: str, code: UnansweredCode, detail: str,
            proposals: list[Proposed] = ()) -> Answer:
    """§6 rule 4: state what could not be grounded, never back-fill by invention. What ideas say
    (``proposals``) may stand beside it, apart: it never fills the gap."""
    return Answer(unanswered=[Unanswered(part=question, mode=mode, code=code, detail=detail)],
                  proposals=list(proposals))


def _edge_key(e: dict) -> tuple:
    return (e.get("source"), e.get("relation"), e.get("target"))


def add_associations(answer: Answer, edges: list) -> None:
    """Merge graph edges into ``answer.associations``, de-duplicated by triple.

    Every association is the same plain link dict, so this de-dups cleanly across fragments.
    """
    seen = {_edge_key(e) for e in answer.associations}
    for e in edges:
        k = _edge_key(e)
        if k not in seen:
            seen.add(k)
            answer.associations.append(e)


def merge(into: Answer, fragment: Answer) -> Answer:
    """Fold one mode's fragment into an accumulating answer, in place.

    Merging every field here means a new field on :class:`Answer` cannot be forgotten by the
    caller.

    ``negative`` propagates: a verified negative from any fragment survives the merge, but a
    grounded claim from any mode outranks it (``verdict`` prefers ``GROUNDED``).
    """
    into.claims.extend(fragment.claims)
    add_associations(into, fragment.associations)
    into.figures.extend(fragment.figures)
    into.unanswered.extend(fragment.unanswered)
    into.negative = into.negative or fragment.negative
    into.path = into.path or fragment.path
    into.proposals.extend(fragment.proposals)
    return into


@dataclass(frozen=True)
class Advice:
    """WDB's own words in a consultation (architecture §7.1): a suggestion, a question back,
    connecting prose. Never a knowledge-base fact, and always shown marked as advice."""

    text: str


@dataclass(frozen=True)
class Idea:
    """An idea or proposal about the same things as the draft, the reader's own included and marked
    (architecture §7.1): shown as an idea, with who had it (its authors, else who added it), and never
    evidence, so it carries no citation and no claim rests on it."""

    item: str
    title: str
    by: str
    shares: tuple[str, ...] = ()   # the draft's things it is about too
    own: bool = False              # the reader added it


@dataclass(frozen=True)
class Route:
    """One part of the question sent to one mode, and why it was sent there."""

    mode: str        # "A" | "B" | "C"
    reason: str


@dataclass
class RouterAnswer(Answer):
    """The whole answer to a question: an :class:`Answer` plus the question and its routes.

    It inherits every field, so a field added to :class:`Answer` cannot be dropped here.
    """

    question: str = ""
    routes: list[Route] = field(default_factory=list)

    @property
    def modes_fired(self) -> list[str]:
        return sorted({r.mode for r in self.routes})

    @property
    def modes_grounded(self) -> list[str]:
        """Modes that actually contributed a claim or figure (not just routed to)."""
        m = {c.mode for c in self.claims}
        if self.figures:
            m.add("C")
        return sorted(m)


@dataclass
class Reply:
    """One consultation turn's reply (architecture §7.1): its parts in order, what the knowledge
    base could not answer, and the questions WDB asked it, each answered by the modes.

    The parts' texts joined give the reply as written. A claim here may cite claims of several
    modes; its ``mode`` then lists them ("BC"), and each citation's shape is its own type.
    """

    parts: list[Claim | Advice] = field(default_factory=list)
    unanswered: list[Unanswered] = field(default_factory=list)
    asked: list[RouterAnswer] = field(default_factory=list)
    notice: str = ""    # what WDB did with the draft ("Read as a proposal: 6 sections checked")
    ideas: list[Idea] = field(default_factory=list)   # related ideas, never evidence
    proposals: list[Proposed] = field(default_factory=list)  # what ideas say on the asks, apart, never evidence

    @property
    def claims(self) -> list[Claim]:
        return [p for p in self.parts if isinstance(p, Claim)]
