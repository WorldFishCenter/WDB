"""The router (architecture §7): Claude reads the question and returns which modes to ask and the
specific things it names; those names are then matched against ``things`` in scope by name, alias
and code, so a question in Portuguese or Swahili finds the same things. No initiative lists."""

from __future__ import annotations

from dataclasses import dataclass, field

from wdb_process.things import thing_text
from wdb_store.models import Scope, Thing
from wdb_store.store import Store

from wdb_process.claude import Claude, NoRecording

# The reranker's score a name with no exact match needs against its nearest thing. ponytail: an
# uncalibrated midpoint; measure it on the router's names from a live scorecard run.
MATCH_FLOOR = 0.5
CANDIDATES = 5

SYSTEM = """You route one question to WDB, WorldFish's knowledge base of reports, papers, datasets and notes.

Decide which modes the question needs:
- A, connections: how named things relate; which projects, datasets, papers, organisations, places or species are linked to or involved with a named thing; lists of related things.
- B, passages: what the documents say: methods, findings, explanations, descriptions, impacts, challenges, recommendations, definitions.
- C, numbers: a figure computed from a data table: a count, total, average, minimum or maximum, ranking, comparison or trend.
Ask every mode the question needs: a question asking for facts and a figure asks B and C. When unsure between A and B, ask both. Always ask at least one.

List every specific thing the question names: a person, organisation, place, project or initiative, publication, dataset or species. Do not list general topics (aquaculture, nutrition, catch, gear) as entities. For each give:
- as_written: exactly as it appears in the question;
- english: its usual English or scientific name ("tilápia" gives "tilapia"; demonyms and misspellings give the place name, e.g. "Kenyan" gives "Kenya", "africani" gives "Africa"; the same as as_written when already English);
- code: a standard code when it has one ("iso3166:MZ" for a country, "asfis:TLP" for a species, "doi:10.…" for a paper), otherwise "";
- category: one of person, organisation, place, project, publication, dataset, species."""

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["modes", "entities"],
    "properties": {
        "modes": {"type": "array", "items": {"type": "string", "enum": ["A", "B", "C"]}},
        "entities": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["as_written", "english", "code", "category"],
            "properties": {
                "as_written": {"type": "string"}, "english": {"type": "string"},
                "code": {"type": "string"},
                "category": {"type": "string", "enum": ["person", "organisation", "place", "project",
                                                        "publication", "dataset", "species"]},
            }}},
    },
}


@dataclass
class Routed:
    modes: list[str]
    things: list[Thing] = field(default_factory=list)   # the named things found, in question order
    missing: list[dict] = field(default_factory=list)   # the named entities the knowledge base lacks


def _key(s: str) -> str:
    return " ".join(s.casefold().split())


def search_matching_things(store: Store, user: str, scope: Scope, query: str, vector: list[float],
                           reranker, *, candidates: int = CANDIDATES,
                           floor: float = MATCH_FLOOR) -> list[Thing]:
    """Things matching ``query``/``vector`` in ``scope`` whose reranker score reaches ``floor``,
    best first."""
    near = store.search_things(user, scope, vector, candidates)
    if not near:
        return []
    scores = reranker(query, [thing_text(c) for c in near])
    kept = [(score, t) for score, t in zip(scores, near) if score >= floor]
    kept.sort(key=lambda x: x[0], reverse=True)
    return [t for _, t in kept]


def match(store: Store, user: str, scope: Scope, entities: list[dict], embedder, reranker) -> Routed:
    """Each named entity's thing: by exact name, alias or code first, else the nearest thing by
    meaning if the reranker scores it at least :data:`MATCH_FLOOR`."""
    # A thing's own name or code outranks another thing's alias: "FASA" is FASA, not a part of it
    # that also goes by its name (architecture §4.4).
    things = store.things(user, scope)
    index: dict[str, Thing] = {}
    for t in things:
        for k in (t.name, *t.codes):
            index.setdefault(_key(k), t)
    for t in things:
        for k in t.aliases:
            index.setdefault(_key(k), t)
    resolved: list[Thing | None] = []
    unresolved: list[tuple[int, str]] = []
    for i, e in enumerate(entities):
        names = [e["as_written"], e["english"], e["code"]]
        t = next((index[k] for k in map(_key, names) if k and k in index), None)
        resolved.append(t)
        if t is None:
            unresolved.append((i, e["english"] or e["as_written"]))
    if unresolved:
        # Batch every unmatched entity into one embedding call instead of one round-trip each.
        vectors = embedder([q for _, q in unresolved], query=True)
        for (i, query), vec in zip(unresolved, vectors):
            hits = search_matching_things(store, user, scope, query, vec, reranker)
            resolved[i] = hits[0] if hits else None
    found: dict[str, Thing] = {}
    missing = []
    for e, t in zip(entities, resolved):
        if t is None:
            missing.append(e)
        else:
            found.setdefault(t.id, t)
    return Routed(modes=[], things=list(found.values()), missing=missing)


def route(store: Store, user: str, scope: Scope, question: str, claude: Claude, embedder,
          reranker) -> Routed:
    try:
        out = claude.json("route", question, system=SYSTEM, messages=[{"role": "user", "content": question}],
                          schema=SCHEMA, max_tokens=8000, effort="low").data
    except NoRecording:  # offline with nothing recorded: every mode, naming nothing
        out = {"modes": ["A", "B", "C"], "entities": []}
    routed = match(store, user, scope, out["entities"], embedder, reranker)
    routed.modes = [m for m in "ABC" if m in out["modes"]] or ["A", "B", "C"]
    return routed
