"""The §6 answer contract — declared once, for answering (``wdb_answer``), the API and the scorecard.

Import the shape from here, never re-declare it; merge fragments with :func:`merge`.
"""

from .contract import (
    Answer,
    Citation,
    CitationA,
    CitationB,
    CitationC,
    Claim,
    ClaimWithoutCitation,
    Figure,
    Route,
    RouterAnswer,
    Unanswered,
    UnansweredCode,
    Verdict,
    add_associations,
    merge,
    refusal,
)
from .render import (
    association_lines,
    citation_lines,
    claim_lines,
    figure_lines,
    render,
    unanswered_lines,
)

__all__ = [
    "Answer",
    "Citation",
    "CitationA",
    "CitationB",
    "CitationC",
    "Claim",
    "ClaimWithoutCitation",
    "Figure",
    "Route",
    "RouterAnswer",
    "Unanswered",
    "UnansweredCode",
    "Verdict",
    "add_associations",
    "merge",
    "refusal",
    "association_lines",
    "citation_lines",
    "claim_lines",
    "figure_lines",
    "render",
    "unanswered_lines",
]
