"""The scorecard's measurements, offline: invented reference questions over the in-memory knowledge
base and replayed model answers.

The real questions are private and never appear here.
"""

import pytest

from wdb_answer.fixtures import DATA, DOC, memory_backends, memory_kb
from wdb_contract import Answer, CitationA, Claim, Unanswered, UnansweredCode

from scorecard import _cite_check, _matches, load, score, source_items, summarize, table

MOZ = "Que projetos operam em Moçambique?"
BEIRA = "Average catch per trip in Beira?"
NORWAY = "What does Norway do?"
SQL = "SELECT COUNT(*) AS n, ROUND(AVG(catch_kg), 2) AS avg_catch_kg FROM t WHERE site = 'Beira'"


def place(name):
    return {"as_written": name, "english": name, "code": "", "category": "place"}


ROUTES = {MOZ: {"modes": ["A"], "entities": [place("Moçambique")]},
          BEIRA: {"modes": ["C"], "entities": []},
          NORWAY: {"modes": ["B"], "entities": [place("Norway")]}}
PLANS = {BEIRA: {"outcome": "query", "item": DATA, "sql": SQL, "description": "Average catch:",
                 "assumptions": [], "reason": "", "candidates": []}}

TOML = f'''
version = 1
rules = ["Invented rule for the test."]

[[q]]
id = "A01"
modes = ["A"]
expect = "answer"
question = "{MOZ}"
must_include = ["a project"]
must_not = ["a trap"]
sources = ["peskas/peskas.pdf", "nowhere/missing.md"]
reviewed = true

[[q]]
id = "C01"
modes = ["C"]
expect = "answer"
question = "{BEIRA}"
must_include = ["3.00"]
must_not = []
sources = ["moz/catch.csv", "moz/catch_dict.md"]
reviewed = true

[[q]]
id = "C02"
modes = ["A"]
expect = "answer"
question = "{BEIRA}"
must_include = ["4.00"]
must_not = []
sources = []
reviewed = true

[[q]]
id = "R01"
modes = ["B"]
expect = "refuse"
question = "{NORWAY}"
must_include = []
must_not = ["a made-up fact"]
sources = []
reviewed = true

[[q]]
id = "R02"
modes = ["A"]
expect = "refuse"
question = "{MOZ}"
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


def backends():
    return memory_backends(memory_kb(), routes=ROUTES, plans=PLANS, score=0.1)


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
    b = backends()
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


def test_source_recall_counts_items(run):
    _, r, _ = run
    assert r["A01"]["source_recall"] == 0.5
    assert r["C01"]["source_recall"] == 1.0                # the CSV and its _dict note: one item
    assert r["C02"]["source_recall"] is None


def test_old_folder_paths_map_to_the_items_they_were_loaded_as():
    items = memory_kb()[0].items("scorecard", "org")
    assert source_items(["peskas/peskas.pdf", "x/catch_context.md", "x/gone.md"], items) == {DOC, DATA, "x/gone.md"}


def test_judge_runs_only_on_answers_with_checks(run):
    _, r, judge = run
    assert judge.calls == [MOZ, BEIRA, BEIRA]              # A01, C01, C02; not R01/R02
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
    cit = CitationA(source_file="x.md", note="", subject="a", relation="r", object="b", confidence="EXTRACTED")
    claim = Claim(text="t", citations=(cit,), mode="A")
    assert _cite_check(Answer(claims=[claim], path="reasoning")) is True
    assert _cite_check(Answer(claims=[claim], path="reasoning→enumeration (downgraded: cite-check failed [C1])")) is False
    assert _cite_check(Answer(unanswered=[Unanswered("q", "A", UnansweredCode.CITE_CHECK_DOWNGRADE, "d")])) is False
    assert _cite_check(Answer(claims=[claim], path="enumeration")) is None


def test_summary_per_group_with_refusal_precision_and_recall(run):
    _, r, _ = run
    rows = {row["group"]: row for row in summarize(list(r.values()) + [{"id": "X01", "group": "X", "error": "boom"}])}
    assert list(rows) == ["A", "C", "X", "R", "ALL", "mode A", "mode B", "mode C"]
    assert rows["mode A"]["n"] == 3 and rows["mode C"]["n"] == 1   # X01's error has no modes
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
    assert "Invented rule." in sent["system"][0]["text"]


def test_a_live_run_judges_in_one_batch_at_half_price(tmp_path):
    """Answers first, then one Message Batch; results come in any order, a failed one is that question's error."""
    import json
    from types import SimpleNamespace as NS

    import scorecard.__main__ as cli
    from cost_sim.tracker import CostLog, TrackingClient
    from scorecard.judge import LiveJudge

    sent = []
    usage = NS(input_tokens=1000, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0)

    def verdict(req):
        if req["custom_id"] == "0":
            return NS(type="errored")
        props = req["params"]["output_config"]["format"]["schema"]["properties"]
        out = {"must_include": {k: True for k in props["must_include"]["required"]},
               "must_not": {k: False for k in props["must_not"]["required"]}, "reason": "ok"}
        return NS(type="succeeded", message=NS(model=req["params"]["model"], stop_reason="end_turn", usage=usage,
                                               content=[NS(type="text", text=json.dumps(out))]))

    batches = NS(create=lambda requests: sent.append(requests) or NS(id="b1", processing_status="ended"),
                 results=lambda id: (NS(custom_id=r["custom_id"], result=verdict(r)) for r in reversed(sent[0])))
    log = CostLog()
    judge = LiveJudge([], client=TrackingClient(NS(messages=NS(batches=batches)), log, "judge"))
    path = tmp_path / "questions.toml"
    path.write_text(TOML)
    _, questions = cli.load(path)
    results = [cli.score(q, backends()) for q in questions]
    out = cli._judge(judge, questions, results, None)

    todo = [r["id"] for r in results if r["correct"] is None]
    assert len(sent) == 1 and len(sent[0]) == len(todo) == 3      # A01, C01, C02; refusals never sent
    assert out[0]["id"] == todo[0] and out[0]["error"].startswith("judge:")
    judged = [r for r in out if r.get("judge_reason") == "ok"]
    assert [r["id"] for r in judged] == todo[1:] and all(r["correct"] == r["expect_ok"] for r in judged)
    assert log.total_usd() == pytest.approx(2 * (1000 * 4e-6 + 100 * 20e-6) / 2)  # half price


def test_a_second_run_the_same_day_keeps_the_first(tmp_path):
    from scorecard.__main__ import main

    path = tmp_path / "questions.toml"
    path.write_text(TOML)
    assert main(["--questions", str(path)], backends=backends()) == 0
    assert main(["--questions", str(path)], backends=backends()) == 0
    names = sorted(p.name for p in (tmp_path / "results").iterdir())
    assert len(names) == 2 and names[0].endswith("-replay-2.json") and names[1].endswith("-replay.json")


def test_a_tried_model_changes_this_run_only(tmp_path):
    import json

    from scorecard.__main__ import main

    path = tmp_path / "questions.toml"
    path.write_text(TOML)
    b = backends()
    b.store.set_setting("models", {"passages": "claude-opus-5-5"})
    assert main(["--questions", str(path), "--model", "route=claude-haiku-5-5"], backends=b) == 0
    models = json.loads(next((tmp_path / "results").iterdir()).read_text())["models"]
    assert models["route"] == "claude-haiku-5-5" and models["passages"] == "claude-opus-5-5"
    assert b.store.data["settings"]["models"]["value"] == {"passages": "claude-opus-5-5"}
    with pytest.raises(SystemExit):
        main(["--questions", str(path), "--model", "route=claude-haiku"], backends=backends())
