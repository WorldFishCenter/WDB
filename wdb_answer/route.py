"""The router (architecture §7): Claude reads the question and returns which modes to ask and the
specific things it names; those names are then matched against ``things`` in scope by name, alias
and code, so a question in Portuguese or Swahili finds the same things. No initiative lists."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Protocol

from wdb_process.things import thing_text
from wdb_store.models import Scope, Thing
from wdb_store.store import Store

DEFAULT_MODEL = "claude-opus-5-5"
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
- english: its usual English or scientific name ("tilápia" gives "tilapia"; the same as as_written when already English);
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


class Router(Protocol):
    def __call__(self, model: str, question: str) -> dict:
        """``{"modes": [...], "entities": [{as_written, english, code, category}]}``."""


class LiveRouter:
    def __init__(self, client=None, effort: str = "low") -> None:
        if client is None:
            import anthropic  # lazily, so the offline path needs no credentials

            client = anthropic.Anthropic()
        self.client, self.effort = client, effort

    def __call__(self, model: str, question: str) -> dict:
        resp = self.client.messages.create(
            model=model, max_tokens=8000, system=SYSTEM,
            messages=[{"role": "user", "content": question}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": SCHEMA}},
        )
        if resp.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"router stopped early ({resp.stop_reason})")
        return json.loads(next(b.text for b in resp.content if b.type == "text"))


def norm(question: str) -> str:
    return " ".join(question.lower().split())


class ReplayRouter:
    """Recorded routes keyed by question; an unrecorded question is asked of every mode, naming nothing."""

    def __init__(self, recorded: dict[str, dict]) -> None:
        self.recorded = {norm(q): r for q, r in recorded.items()}

    def __call__(self, model: str, question: str) -> dict:
        return self.recorded.get(norm(question), {"modes": ["A", "B", "C"], "entities": []})


@dataclass
class Routed:
    modes: list[str]
    things: list[Thing] = field(default_factory=list)   # the named things found, in question order
    missing: list[dict] = field(default_factory=list)   # the named entities the knowledge base lacks


def _key(s: str) -> str:
    return " ".join(s.casefold().split())


def match(store: Store, user: str, scope: Scope, entities: list[dict], embedder, reranker) -> Routed:
    """Each named entity's thing: by exact name, alias or code first, else the nearest thing by
    meaning if the reranker scores it at least :data:`MATCH_FLOOR`."""
    index: dict[str, Thing] = {}
    for t in store.things(user, scope):
        for k in (t.name, *t.aliases, *t.codes):
            index.setdefault(_key(k), t)
    found: dict[str, Thing] = {}
    missing = []
    for e in entities:
        names = [e["as_written"], e["english"], e["code"]]
        t = next((index[k] for k in map(_key, names) if k and k in index), None)
        if t is None:
            query = e["english"] or e["as_written"]
            near = store.search_things(user, scope, embedder([query], query=True)[0], CANDIDATES)
            scores = reranker(query, [thing_text(c) for c in near])
            best = max(zip(scores, near), key=lambda x: x[0], default=None)
            t = best[1] if best and best[0] >= MATCH_FLOOR else None
        if t is None:
            missing.append(e)
        else:
            found.setdefault(t.id, t)
    return Routed(modes=[], things=list(found.values()), missing=missing)


def route(store: Store, user: str, scope: Scope, question: str, router: Router, embedder,
          reranker) -> Routed:
    model = store.get_setting("models", {}).get("route", DEFAULT_MODEL)
    out = router(model, question)
    routed = match(store, user, scope, out["entities"], embedder, reranker)
    routed.modes = [m for m in "ABC" if m in out["modes"]] or ["A", "B", "C"]
    return routed
