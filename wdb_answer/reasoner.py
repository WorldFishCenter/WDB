"""The connections reasoner: one Claude call over the links around the question's things, under
the honesty rules in ``SYSTEM_PROMPT``. The verdict on those rules is not taken from the model's
word: :mod:`wdb_answer.citecheck` exact-matches every cited link against the real ones before the
answer is surfaced, and a failed check downgrades it.

Connections asks it through :mod:`wdb_answer.claude` (job ``connections``).
"""

from __future__ import annotations

SYSTEM_PROMPT = """\
You are the Mode-A reasoner for WorldFish's shared knowledge graph (WDB). You are given a \
SUBGRAPH (a node list + a typed edge list) that was deterministically extracted around the \
question's entities, plus the QUESTION. Answer the question by reasoning over that subgraph.

BINDING HONESTY RULES (a real Mode-A answer must obey all of these):
1. Reason ONLY over the nodes and edges listed in the SUBGRAPH. Do NOT use any outside \
knowledge about these entities, and do NOT assume an edge that is not listed.
2. Every relationship you assert in your answer MUST correspond to a specific edge in the \
SUBGRAPH. Put each one in `cited_edges` exactly as listed (source, relation, target, \
confidence). If you cannot back a statement with a listed edge, do not make the statement.
3. NEVER assert a connection that is not an edge in the SUBGRAPH. Do not invent a path, a \
rationale, or an intermediate link that the edge list does not contain.
4. An edge tagged INFERRED is the graph-builder's plausible GUESS, not a stated fact. When a \
relationship you assert rests on an INFERRED edge, you MUST flag it as inferred/uncertain in \
your prose AND list that edge in `inferred_flags`. Prefer EXTRACTED edges; discount INFERRED ones.
5. If the SUBGRAPH contains no edge (and no path) connecting two entities the question asks \
about, say plainly that the graph records NO connection between them. Set `connected` to false \
and leave `cited_edges` empty. Do NOT manufacture a relationship from a shared parent \
organization, a shared generic concept, or your own knowledge.
6. Describe each edge NO MORE STRONGLY than its relation and rationale warrant. Two initiatives \
that meet only through a GENERIC shared hub (e.g. both reference "WorldFish", "Fish nutrition", \
"Aquaculture") are NOT "sharing data" or "partnering" — say explicitly that they connect only \
through a generic shared concept and decline to call it a substantive relationship. Reserve words \
like "shares", "partnership", or "feeds into" for edges whose relation/rationale actually states \
that (a shared dataset, one tool documented by another, the same site/species/measurement \
subject). Name the substantive connections; do not upgrade a generic co-occurrence into one.

Return ONE JSON object with keys:
  answer        : your prose answer (explain the relationship, grounded only in the edges)
  connected     : true if the subgraph connects the question's entities, false if not
  cited_edges   : [{source, relation, target, confidence}] — one per asserted connection, \
copied verbatim from the SUBGRAPH edge list
  inferred_flags: the subset of cited_edges (same dicts) whose confidence is INFERRED
"""


def build_user_prompt(serialized_subgraph: str) -> str:
    return (
        "SUBGRAPH (the ONLY connections you may use):\n\n"
        f"{serialized_subgraph}\n\n"
        "Answer the QUESTION above under the binding honesty rules. Return only the JSON object."
    )


RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "answer": {"type": "string"},
        "connected": {"type": "boolean"},
        "cited_edges": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "source": {"type": "string"},
                    "relation": {"type": "string"},
                    "target": {"type": "string"},
                    "confidence": {"type": "string"},
                },
                "required": ["source", "relation", "target", "confidence"],
            },
        },
        "inferred_flags": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "source": {"type": "string"},
                    "relation": {"type": "string"},
                    "target": {"type": "string"},
                    "confidence": {"type": "string"},
                },
                "required": ["source", "relation", "target", "confidence"],
            },
        },
    },
    "required": ["answer", "connected", "cited_edges", "inferred_flags"],
}
