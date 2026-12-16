"""Serialization round-trip: the JSON carries every field the ``RouterAnswer`` holds.

Pins :func:`wdb_api.serialize.serialize_answer` against real answers from :func:`wdb_answer.answer`
over the in-memory knowledge base: no field flattened, no association, citation or ``unanswered``
lost, and the whole thing JSON-native (``json.dumps`` must not raise).
"""

import json

import pytest

from wdb_answer import answer
from wdb_answer.fixtures import memory_backends, memory_kb
from wdb_api.serialize import serialize_answer

from .test_api_answer import BEIRA, MOZ, PLANS, ROUTES, WRITTEN


@pytest.fixture(params=[MOZ, BEIRA])
def ra(request):
    b = memory_backends(memory_kb(), routes=ROUTES, written=WRITTEN, plans=PLANS)
    return answer(request.param, "ana", "both", b)


def test_serialization_is_json_native_and_loses_no_top_level_field(ra):
    data = serialize_answer(ra)
    json.dumps(data)

    assert data["question"] == ra.question
    assert data["answered"] == ra.answered
    assert data["modes_fired"] == ra.modes_fired
    assert data["modes_grounded"] == ra.modes_grounded
    assert len(data["routes"]) == len(ra.routes)
    assert len(data["associations"]) == len(ra.associations)
    assert len(data["figures"]) == len(ra.figures)
    assert data["unanswered"] == list(ra.unanswered)


def test_every_claim_and_citation_is_preserved(ra):
    data = serialize_answer(ra)
    assert data["claims"] and len(data["claims"]) == len(ra.claims)
    for sc, claim in zip(data["claims"], ra.claims):
        assert sc["mode"] == claim.mode
        assert sc["text"] == claim.text
        assert len(sc["citations"]) == len(claim.citations)


def test_each_modes_native_citation_fields_survive():
    b = memory_backends(memory_kb(), routes=ROUTES, written=WRITTEN, plans=PLANS)
    by_mode = {}
    for q in (MOZ, BEIRA):
        for sc in serialize_answer(answer(q, "ana", "both", b))["claims"]:
            by_mode.setdefault(sc["mode"], sc)
    assert {"source_file", "item", "locator", "confidence"} <= by_mode["A"]["citations"][0].keys()
    assert {"source_file", "item", "location", "quote"} <= by_mode["B"]["citations"][0].keys()
    assert {"source_file", "item", "sql", "result"} <= by_mode["C"]["citations"][0].keys()


def test_associations_pass_through_as_link_dicts(ra):
    data = serialize_answer(ra)
    for se, e in zip(data["associations"], ra.associations):
        assert se == e
