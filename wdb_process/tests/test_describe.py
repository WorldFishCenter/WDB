import os
from types import SimpleNamespace

import pytest

from wdb_process import process
from wdb_process.describe import DEFAULT_MODEL, SCHEMA, LiveDescriber, ReplayDescriber, build_prompt
from wdb_process.read import read
from wdb_process.receive import content_hash

MD = b"# Mangrove survey, Inhambane\n\nBy A. Nhantumbo, 2023.\n\n## Results\n\nCover fell 4% a year."
CSV = b"site,catch_kg\nBeira,3.5\nPemba,1.0\n"

DOC = {"type": "report", "title": "Mangrove survey, Inhambane",
       "summary": "A survey of mangrove cover in Inhambane, which fell 4% a year.",
       "authors": ["A. Nhantumbo"], "date": "2023", "language": "en", "columns": []}
TABLE = {"type": "dataset", "title": "Catch by site", "summary": "Catch weight at two sites.",
         "authors": [], "date": "", "language": "en",
         "columns": [{"name": "site", "meaning": "Landing site."},
                     {"name": "catch_kg", "meaning": "Catch weight in kg."}]}


@pytest.fixture
def replay():
    return ReplayDescriber({content_hash(MD): DOC, content_hash(CSV): TABLE})


def test_a_document_is_described_and_records_how(store, files, add, replay, embedder, nothing):
    item = process(store, files, add("ana", "survey.md", MD).id, replay, embedder, nothing, nothing)
    assert (item.kind, item.title, item.authors, item.date, item.language) == (
        "document", "Mangrove survey, Inhambane", ["A. Nhantumbo"], "2023", "en")
    assert item.summary.startswith("A survey of mangrove cover")
    step = item.steps["describe"]
    assert (step["model"], step["served_by"], step["rule_version"]) == (DEFAULT_MODEL, DEFAULT_MODEL, 1)
    assert store.get_item(item.id) == item
    assert item.state.value == "private"  # ready once passages, things and links are in


def test_a_table_gets_its_column_meanings(store, files, add, replay, embedder, nothing):
    item = process(store, files, add("ana", "catch.csv", CSV).id, replay, embedder, nothing, nothing)
    assert item.kind == "dataset" and item.date is None
    assert [(c["name"], c["meaning"]) for c in item.table] == [("site", "Landing site."),
                                                               ("catch_kg", "Catch weight in kg.")]
    assert item.table[1]["domain"]["kind"] == "numeric"


def test_claude_reads_locations_or_the_profile_and_rows(store, files, add):
    doc = read(store, files, add("ana", "survey.md", MD).id)
    assert "[section Results]\nCover fell 4% a year." in build_prompt(files, doc)
    table = read(store, files, add("ana", "catch.csv", CSV).id)
    prompt = build_prompt(files, table)
    assert '"name": "catch_kg"' in prompt and "Beira,3.5" in prompt


def test_describing_again_calls_claude_only_when_rules_or_model_change(store, files, add, replay, embedder, nothing):
    item = add("ana", "survey.md", MD)
    process(store, files, item.id, replay, embedder, nothing, nothing)
    process(store, files, item.id, replay, embedder, nothing, nothing)
    assert len(replay.calls) == 1

    store.set_setting("models", {"describe": "claude-sonnet-5-5"})
    assert process(store, files, item.id, replay, embedder, nothing, nothing).steps["describe"]["model"] == "claude-sonnet-5-5"
    store.set_setting("rule_version", 2)
    process(store, files, item.id, replay, embedder, nothing, nothing)
    assert len(replay.calls) == 3


def test_an_unreadable_or_undescribed_item_fails_with_its_reason(store, files, add, replay, embedder, nothing):
    bad = process(store, files, add("ana", "pivot.csv", b"site,2021,2022\nBeira,1,2\n").id, replay, embedder, nothing, nothing)
    assert bad.state.value == "failed" and "pivot table" in bad.history[-1].note

    other = process(store, files, add("ana", "other.md", b"# Other\n\nA text nobody recorded.").id, replay, embedder, nothing, nothing)
    assert other.state.value == "failed" and "No recorded description" in other.history[-1].note


def test_the_live_describer_asks_for_structured_output_with_fallbacks():
    sent = {}

    def create(**kw):
        sent.update(kw)
        return SimpleNamespace(stop_reason="end_turn", model="claude-opus-5-5",
                               content=[SimpleNamespace(type="text", text='{"kind": "note"}')])

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    result, served_by = LiveDescriber(client)("claude-opus-5-5", "sha256:x", "A note.")
    assert result == {"kind": "note"} and served_by == "claude-opus-5-5"
    assert sent["model"] == "claude-opus-5-5" and sent["fallbacks"] == "default"
    assert sent["output_config"]["format"] == {"type": "json_schema", "schema": SCHEMA}


def test_a_tracked_describe_counts_its_cache_reads_and_writes():
    from cost_sim.tracker import CostLog, TrackingClient

    sent = {}

    def create(**kw):
        sent.update(kw)
        return SimpleNamespace(stop_reason="end_turn", model="claude-opus-5-5",
                               content=[SimpleNamespace(type="text", text='{"kind": "note"}')],
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=100,
                                                     cache_creation_input_tokens=2000, cache_read_input_tokens=0))

    log = CostLog()
    real = SimpleNamespace(messages=None, beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    LiveDescriber(TrackingClient(real, log, "describe"))("claude-opus-5-5", "sha256:x", "A note.")
    assert sent["system"][-1]["cache_control"] == {"type": "ephemeral"}
    [r] = log.records
    assert (r.slot, r.in_tok, r.cache_write) == ("describe", 1000, 2000)
    # $4/M input, 1.25x for the cache write, $20/M output
    assert r.cost_usd == pytest.approx((1000 + 2000 * 1.25) * 4e-6 + 100 * 20e-6)


@pytest.mark.live
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_live_describe_smoke(store, files, add, embedder, nothing):  # pragma: no cover - network
    item = process(store, files, add("ana", "survey.md", MD).id, LiveDescriber(), embedder, nothing, nothing)
    assert item.title and item.summary and item.language == "en"


def test_a_table_with_time_zone_timestamps_can_be_described(store, files, add):
    table = read(store, files, add("ana", "trips.csv", b"landed_at,catch_kg\n2024-01-01T10:00:00Z,3.5\n").id)
    assert table.table[0]["type"] == "TIMESTAMP WITH TIME ZONE"
    assert "3.5" in build_prompt(files, table)


@pytest.mark.parametrize("grain, kept", [
    ("one catch item of a trip", "one catch item of a trip"),
    ("  one nutrient value for one ingredient ", "one nutrient value for one ingredient"),
    ("one row per record", None),   # a shape, not a subject: refused
    ("long format, one site per row", None),
    ("", None),
])
def test_a_tables_grain_is_drafted_as_a_subject_never_a_shape(store, files, add, embedder, nothing, grain, kept):
    replay = ReplayDescriber({content_hash(CSV): TABLE | {"grain": grain}})
    item = process(store, files, add("ana", "catch.csv", CSV).id, replay, embedder, nothing, nothing)
    assert (item.grain, item.grain_by) == (kept, "")


def test_a_document_has_no_grain_and_a_confirmed_grain_survives_a_new_description(store, files, add, embedder, nothing):
    replay = ReplayDescriber({content_hash(MD): DOC | {"grain": "one survey"},
                              content_hash(CSV): TABLE | {"grain": "one landing"}})
    assert process(store, files, add("ana", "survey.md", MD).id, replay, embedder, nothing, nothing).grain is None

    table = add("ana", "catch.csv", CSV)
    process(store, files, table.id, replay, embedder, nothing, nothing)
    store.update_item(table.id, {"grain": "one catch of one boat", "grain_by": "Ana"})
    store.set_setting("rule_version", 2)
    again = process(store, files, table.id, replay, embedder, nothing, nothing)
    assert (again.grain, again.grain_by) == ("one catch of one boat", "Ana") and len(replay.calls) == 3


def test_describe_picks_the_type_kind_follows_it_and_a_chosen_type_survives(store, files, add, embedder, nothing):
    replay = ReplayDescriber({content_hash(MD): DOC | {"type": "scientific paper"}})
    item = process(store, files, add("ana", "survey.md", MD).id, replay, embedder, nothing, nothing)
    assert (item.type, item.type_by, item.kind) == ("scientific paper", "", "document")

    store.update_item(item.id, {"type": "idea", "type_by": "Ana", "kind": "idea"})
    store.set_setting("rule_version", 2)
    again = process(store, files, item.id, replay, embedder, nothing, nothing)
    assert (again.type, again.type_by, again.kind) == ("idea", "Ana", "idea") and len(replay.calls) == 2


def test_a_page_about_a_project_is_a_project_and_reads_as_a_document(store, files, add, embedder, nothing):
    replay = ReplayDescriber({content_hash(MD): DOC | {"type": "project"}})
    item = process(store, files, add("ana", "survey.md", MD).id, replay, embedder, nothing, nothing)
    assert (item.type, item.kind) == ("project", "document")


def test_a_note_is_what_its_writer_said_and_a_github_repository_is_a_code_repository(store, files, embedder, nothing):
    from wdb_process.receive import receive

    page, note = "Peskas: small-scale fisheries data pipelines.", "Catch fell at Beira this week."
    replay = ReplayDescriber({content_hash(t.encode()): DOC | {"type": "report"} for t in (page, note)})
    repo, _ = receive(store, "ana", text=page, url="https://github.com/WorldFishCenter/peskas.coasts")
    written, _ = receive(store, "ana", text=note, kind="note")

    assert ", from https://github.com/WorldFishCenter/peskas.coasts." in build_prompt(files, read(store, files, repo.id))
    repo = process(store, files, repo.id, replay, embedder, nothing, nothing)
    assert (repo.type, repo.kind) == ("code repository", "document")
    written = process(store, files, written.id, replay, embedder, nothing, nothing)
    assert (written.type, written.kind) == ("note", "note")



def _status(cls, code, message):
    import httpx

    response = httpx.Response(code, request=httpx.Request("POST", "https://api.anthropic.com"))
    return cls(message, response=response, body=None)


def _raising(error):
    def describer(model, content_hash, prompt):
        raise error
    return describer


def _refusals():
    import anthropic

    from wdb_process.embed import VoyageError

    return [
        (_status(anthropic.BadRequestError, 400, "Your credit balance is too low to access the Anthropic API."),
         "its credit has run out"),
        (_status(anthropic.AuthenticationError, 401, "invalid x-api-key"), "refused its key"),
        (VoyageError("https://api.voyageai.com/v1/embeddings: 403 forbidden", 403), "refused its key"),
        (_status(anthropic.NotFoundError, 404, "model: claude-x"), "(error 404)"),
    ]


def _passing():
    import anthropic
    import httpx

    from wdb_process.embed import VoyageError

    return [
        _status(anthropic.RateLimitError, 429, "rate limited"),
        _status(anthropic.InternalServerError, 529, "overloaded"),
        anthropic.APITimeoutError(request=httpx.Request("POST", "https://api.anthropic.com")),
        VoyageError("https://api.voyageai.com/v1/embeddings: 503 unavailable", 503),
    ]


@pytest.mark.parametrize("error,says", _refusals())
def test_a_refusal_a_retry_cannot_fix_fails_the_item_with_a_plain_note(store, files, add, embedder, nothing,
                                                                        error, says):
    item = process(store, files, add("ana", "survey.md", MD).id, _raising(error), embedder, nothing, nothing)
    assert item.state.value == "failed" and says in item.history[-1].note
    assert store.get_item(item.id).state.value == "failed"


@pytest.mark.parametrize("error", _passing())
def test_a_passing_error_is_raised_for_the_queue_until_the_last_try_fails_the_item(store, files, add, embedder,
                                                                                    nothing, error):
    item_id = add("ana", "survey.md", MD).id
    with pytest.raises(type(error)):
        process(store, files, item_id, _raising(error), embedder, nothing, nothing)
    assert store.get_item(item_id).state.value == "processing"
    item = process(store, files, item_id, _raising(error), embedder, nothing, nothing, last=True)
    assert item.state.value == "failed" and "after several tries" in item.history[-1].note
