"""The §6 answer contract — declared once, for answering (``wdb_answer``), the API and the scorecard.

Import the shape from here, never re-declare it; merge fragments with :func:`merge`.
"""

from .contract import (
    Advice,
    Answer,
    Citation,
    CitationA,
    CitationB,
    CitationC,
    Claim,
    ClaimWithoutCitation,
    Figure,
    Idea,
    Proposed,
    Reply,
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
    source_line,
    unanswered_lines,
)
from .version import __version__, get_version
from .wire import from_wire, to_wire

__all__ = [
    "__version__",
    "get_version",
    "Advice",
    "Answer",
    "Citation",
    "CitationA",
    "CitationB",
    "CitationC",
    "Claim",
    "ClaimWithoutCitation",
    "Figure",
    "Idea",
    "Proposed",
    "Reply",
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
    "source_line",
    "unanswered_lines",
    "from_wire",
    "to_wire",
]
