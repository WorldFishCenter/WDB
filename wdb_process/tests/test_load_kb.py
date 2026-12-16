from wdb_process.describe import ReplayDescriber
from wdb_process.load_kb import load, parse_note, report
from wdb_process.receive import content_hash
from wdb_store.models import State

NOTE = """# Data dictionary: trips.csv

## Summary
Fishing trips landed at two sites.

## Grain
One row = one trip.

## Columns
- site: landing site where the boat came in — 2 distinct ∈ {A, B}
- `catch_kg`: catch weight in kilograms

## Notes / caveats
Blank catch means not weighed.
"""


def test_parse_note():
    summary, meanings = parse_note(NOTE)
    assert summary == "Fishing trips landed at two sites."
    assert meanings == {"site": "landing site where the boat came in",
                        "catch_kg": "catch weight in kilograms"}


def test_load(tmp_path, store, files, embedder, nothing):
    kb = tmp_path / "kb"
    (kb / "a").mkdir(parents=True)
    (kb / "graphify-out").mkdir()
    (kb / "graphify-out" / "graph.json").write_text("{}")
    trips = b"site,catch_kg,day\nA,1.5,2025-01-01\nB,2.0,2025-01-02\n"
    about = b"# Project A\n\nProject A monitors landings in Kenya.\n"
    (kb / "a" / "trips.csv").write_bytes(trips)
    (kb / "a" / "trips_dict.md").write_text(NOTE)
    (kb / "a" / "a_about.md").write_bytes(about)
    (kb / "a" / "convert.py").write_text("print(1)\n")
    claude = {"kind": "dataset", "title": "Trips", "summary": "Claude's summary.", "authors": [],
              "date": "", "language": "en"}
    describer = ReplayDescriber({
        content_hash(trips): claude | {"columns": [{"name": "site", "meaning": "Claude's site"},
                                                   {"name": "day", "meaning": "Claude's day"}]},
        content_hash(about): claude | {"kind": "note", "title": "Project A", "columns": []},
    })

    def out_of_credit(model, h, prompt):
        raise RuntimeError("credit balance is too low")

    # A run stopped mid-item by an API error, then resumed with fresh in-memory files.
    try:
        load(store, files, "user_owner", kb, describer, out_of_credit, nothing, embedder, pause=0)
    except RuntimeError:
        pass
    files = files.__class__()
    loaded = {p.name: item for p, item in load(store, files, "user_owner", kb, describer, nothing,
                                                nothing, embedder, pause=0)}

    assert set(loaded) == {"trips.csv", "a_about.md", "convert.py"}
    t = store.get_item(loaded["trips.csv"].id)
    assert (t.state, t.visibility, t.owner) == (State.ORG, "org", "user_owner")
    assert t.summary == "Fishing trips landed at two sites."  # imported over Claude's
    assert {c["name"]: c["meaning"] for c in t.table} == {
        "site": "landing site where the boat came in", "catch_kg": "catch weight in kilograms",
        "day": "Claude's day"}
    assert [h.state for h in t.history] == [State.PROCESSING, State.PENDING, State.ORG]
    assert t.history[-1].actor == "user_owner" and "trips_dict.md" in t.history[-1].note
    assert store.get_item(loaded["a_about.md"].id).summary == "Claude's summary."
    assert loaded["convert.py"].state is State.FAILED

    # A rerun picks up where it stopped: nothing is described again, the failed file is retried.
    calls = len(describer.calls)
    again = load(store, files.__class__(), "user_owner", kb, describer, nothing, nothing, embedder,
                 pause=0)
    assert len(describer.calls) == calls
    assert [i.state for _, i in again].count(State.ORG) == 2

    r = report(store, again)
    assert r["states"] == {"org": 2, "failed": 1}
    assert list(r["failed"]) == ["convert.py"] and ".py" in r["failed"]["convert.py"]
    assert r["checks"]["shared_codes"] == 0 and r["checks_pass"]["shape_links"]
