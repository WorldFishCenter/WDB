"""The scorecard's measurements, offline: invented reference questions over the Replay fixtures.

The real questions are private and never appear here; these reuse the repo's own fixture
questions with made-up expectations.
"""

import pytest

from mode_c.fixtures.resolutions import Q4
from wdb_contract import Answer, CitationA, Claim, Unanswered, UnansweredCode
from wdb_router import replay_backends
from wdb_router.fixtures import Q_OFFTOPIC

from scorecard import _cite_check, _matches, load, score, summarize, table

KENYA = "What projects operate in Kenya?"

TOML = f'''
version = 1
rules = ["Invented rule for the test."]

[[q]]
id = "A01"
modes = ["A"]
expect = "answer"
question = "{KENYA}"
must_include = ["a project"]
must_not = ["a trap"]
sources = ["fasa/fasa_about.md", "nowhere/missing.md"]
reviewed = true

[[q]]
id = "C01"
modes = ["C"]
expect = "answer"
question = "{Q4}"
must_include = ["31.88"]
must_not = []
sources = ["peskas/kenya_validated_trips.csv", "peskas/kenya_validated_trips_dict.md"]
reviewed = true

[[q]]
id = "C02"
modes = ["A"]
expect = "answer"
question = "{Q4}"
must_include = ["40.00"]
must_not = []
sources = []
reviewed = true

[[q]]
id = "R01"
modes = ["B"]
expect = "refuse"
question = "{Q_OFFTOPIC}"
must_include = []
must_not = ["a made-up fact"]
sources = []
reviewed = true

[[q]]
id = "R02"
modes = ["A"]
expect = "refuse"
question = "{KENYA}"
must_include = []
must_not = []
sources = []
reviewed = true

[[q]]
id = "B99"
modes = ["B"]
expect = "answer"
question = "never counted"
must_include = []
must_not = []
sources = []
reviewed = false
'''


class FakeJudge:
    def __init__(self):
        self.calls = []

    def __call__(self, question, answer_text, must_include, must_not):
        self.calls.append(question)
        return {"must_include": [True] * len(must_include), "must_not": [False] * len(must_not),
                "reason": "fake"}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    path = tmp_path_factory.mktemp("sc") / "questions.toml"
    path.write_text(TOML)
    rules, qs = load(path)
    judge = FakeJudge()
    b = replay_backends()
    return rules, {q["id"]: score(q, b, judge) for q in qs}, judge


def test_only_reviewed_questions_count_and_rules_load(run):
    rules, results, _ = run
    assert rules == ["Invented rule for the test."]
    assert sorted(results) == ["A01", "C01", "C02", "R01", "R02"]


def test_routing_and_expect(run):
    _, r, _ = run
    assert r["A01"]["routing_ok"] and r["A01"]["expect_ok"]
    assert not r["C02"]["routing_ok"]                      # routed to C, expected A
    assert r["R01"]["got"] == "refuse" and r["R01"]["expect_ok"]
    assert r["R02"]["got"] == "answer" and not r["R02"]["expect_ok"]


def test_source_recall_counts_files_and_notes(run):
    _, r, _ = run
    assert r["A01"]["source_recall"] == 0.5
    assert r["C01"]["source_recall"] == 1.0                # the CSV and its _dict note
    assert r["C02"]["source_recall"] is None


def test_judge_runs_only_on_answers_with_checks(run):
    _, r, judge = run
    assert judge.calls == [KENYA, Q4, Q4]                  # A01, C01, C02; not R01/R02
    assert r["R01"]["must_not"] == [False]                 # a refusal claims nothing
    assert r["R02"]["must_include"] == [] and r["R02"]["correct"] is False


def test_mode_c_exact_result(run):
    _, r, _ = run
    assert r["C01"]["c_exact"] is True
    assert r["C02"]["c_exact"] is None                     # C not expected for it
    assert r["A01"]["c_exact"] is None


def test_matches_reads_precision_commas_and_percent():
    assert _matches("31.88", [31.876])
    assert not _matches("31.88", [31.87])
    assert _matches("31.9", [31.876])
    assert _matches("50,422", [50422])
    assert _matches("12.5%", [0.125])


def test_cite_check_reads_mode_a_path():
    cit = CitationA(source_file="x.md", note="", locator="a --r--> b", confidence="EXTRACTED")
    claim = Claim(text="t", citations=(cit,), mode="A")
    assert _cite_check(Answer(claims=[claim], path="reasoning")) is True
    assert _cite_check(Answer(claims=[claim], path="reasoning→enumeration (downgraded: cite-check failed [C1])")) is False
    assert _cite_check(Answer(unanswered=[Unanswered("q", "A", UnansweredCode.CITE_CHECK_DOWNGRADE, "d")])) is False
    assert _cite_check(Answer(claims=[claim], path="enumeration")) is None


def test_summary_per_group_with_refusal_precision_and_recall(run):
    _, r, _ = run
    rows = {row["group"]: row for row in summarize(list(r.values()) + [{"id": "X01", "group": "X", "error": "boom"}])}
    assert list(rows) == ["A", "C", "X", "R", "ALL"]
    assert rows["R"]["refusal_precision"] == "1/1" and rows["R"]["refusal_recall"] == "1/2"
    assert rows["C"]["c_exact"] == "1/1" and rows["C"]["routing"] == "1/2"
    assert rows["X"]["errors"] == 1
    assert "refusal_recall" in table(list(rows.values()))


def test_live_judge_pins_one_flag_per_item_and_keeps_order():
    import json
    from types import SimpleNamespace

    from scorecard.judge import LiveJudge

    sent = {}

    class Messages:
        def create(self, **kw):
            sent.update(kw)
            out = {"must_include": {"2": False, "1": True}, "must_not": {"1": True}, "reason": "r"}
            return SimpleNamespace(stop_reason="end_turn",
                                   content=[SimpleNamespace(type="text", text=json.dumps(out))])

    judge = LiveJudge(["Invented rule."], client=SimpleNamespace(messages=Messages()))
    got = judge("q", "a", ["x", "y"], ["z"])
    assert got == {"must_include": [True, False], "must_not": [True], "reason": "r"}
    schema = sent["output_config"]["format"]["schema"]["properties"]
    assert schema["must_include"]["required"] == ["1", "2"] and schema["must_not"]["required"] == ["1"]
    assert "Invented rule." in sent["system"]


def test_a_second_run_the_same_day_keeps_the_first(tmp_path):
    from scorecard.__main__ import main

    path = tmp_path / "questions.toml"
    path.write_text(TOML)
    assert main(["--questions", str(path)]) == 0
    assert main(["--questions", str(path)]) == 0
    names = sorted(p.name for p in (tmp_path / "results").iterdir())
    assert len(names) == 2 and names[0].endswith("-replay-2.json") and names[1].endswith("-replay.json")
