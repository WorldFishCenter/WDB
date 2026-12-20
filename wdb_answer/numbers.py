"""Numbers, Mode C (architecture §7): Claude picks the dataset from the items' column meanings and
value domains and writes one DuckDB query over its Parquet copy; the query runs with file access
off, and its SQL and result rows are the citation. An unresolvable question, a failing query or an
empty result is a refusal, never a guessed number. The grain and derived-metric guards are the two
the resolver proof found mandatory (``proof_c/RESOLVER_FINDINGS.md``)."""

from __future__ import annotations

import json
import logging
import re
import tempfile
import threading
from collections import OrderedDict

from wdb_contract import Answer, CitationC, Claim, Figure, Unanswered, UnansweredCode, refusal
from wdb_store.models import Item, Scope
from wdb_store.store import Store

from .cite import RULES, source_name
from wdb_process.claude import Claude, NoRecording
log = logging.getLogger(__name__)
MAX_ROWS = 50
TOP = 10  # bars a chart draws; every row stays in the table under it
PARQUET_CACHE_BYTES = 64 * 1024 * 1024  # bounded in-memory cache of downloaded Parquet tables
_PARQUET_LOCK = threading.Lock()
_PARQUET_CACHE: OrderedDict[tuple[int, str, str], bytes] = OrderedDict()
_PARQUET_BYTES = 0


def _read_parquet(files, item: Item) -> bytes:
    """Read ``table.parquet`` once per (files backend, item, content_hash) within a bounded LRU."""
    global _PARQUET_BYTES
    key = (id(files), item.id, item.content_hash)
    with _PARQUET_LOCK:
        if key in _PARQUET_CACHE:
            _PARQUET_CACHE.move_to_end(key)
            return _PARQUET_CACHE[key]
    data = files.read(item.id, "table.parquet")
    if len(data) <= PARQUET_CACHE_BYTES:
        with _PARQUET_LOCK:
            if key not in _PARQUET_CACHE:
                _PARQUET_CACHE[key] = data
                _PARQUET_BYTES += len(data)
            else:
                _PARQUET_CACHE.move_to_end(key)
            while _PARQUET_BYTES > PARQUET_CACHE_BYTES and _PARQUET_CACHE:
                _, evicted = _PARQUET_CACHE.popitem(last=False)
                _PARQUET_BYTES -= len(evicted)
    return data

SYSTEM = """You answer one quantitative question for WDB, WorldFish's knowledge base, by writing one DuckDB query over one of the datasets below, or by saying you cannot.

GRAIN: A dataset's "One row is" line says what each row records. Is that the unit the question asks about? If a row is finer than that unit (each row a catch item, but the question is per trip), collapse to the unit first (GROUP BY its key in a subquery) and aggregate after; never average a trip-level column over catch rows. Without that line, read the column meanings to decide.
DERIVED METRICS: If the asked metric is not a stored column (CPUE, say), never substitute a proxy column: compute it from its inputs and state the denominator and every assumption in assumptions.
CHOOSING: Pick a dataset only when the question's subject (a place, species, gear, programme, period) is in that dataset's values or description. If several fit equally and nothing in the question decides, answer "ambiguous" with their titles. If no dataset holds what is asked, answer "cannot_answer". Never invent a dataset, column or value; filter on values exactly as the domain lists them.
QUERY: one SELECT (WITH allowed) over the table t, which holds the chosen dataset. Return an aggregate or at most 50 grouped rows; include COUNT(*) AS n, the rows behind each value; name result columns in snake_case with their unit (avg_catch_kg); round with ROUND(x, 2).
DESCRIPTION: one sentence saying what the result is, as what the dataset records, and the unit it is counted or averaged at (per trip, per catch item).
""" + RULES

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["outcome", "item", "sql", "description", "assumptions", "reason", "candidates"],
    "properties": {
        "outcome": {"type": "string", "enum": ["query", "ambiguous", "cannot_answer"]},
        "item": {"type": "string", "description": "the chosen dataset's id"},
        "sql": {"type": "string"},
        "description": {"type": "string"},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "reason": {"type": "string", "description": "why not, for ambiguous or cannot_answer"},
        "candidates": {"type": "array", "items": {"type": "string"}},
    },
}


def catalog(datasets: list[Item]) -> str:
    """The datasets as the query writer reads them: title, summary, and each column's type,
    meaning and value domain."""
    parts = ["# The datasets you may query"]
    for d in datasets:
        parts += [f"\n## {d.title}  (id={d.id})", d.summary]
        parts += [f"One row is: {d.grain}"] if d.grain else []
        parts += ["Columns:"]
        parts += [f"- {c['name']} ({c['type']}): {c.get('meaning') or ''} | domain: "
                  f"{json.dumps(c['domain'], ensure_ascii=False)}" for c in d.table or []]
    return "\n".join(parts)


class QueryError(Exception):
    pass


def run(parquet: bytes, sql: str) -> list[dict]:
    """The query's rows, over the dataset as table ``t``, with file access off and the settings
    locked: only one SELECT runs. More than :data:`MAX_ROWS` rows is an error, never a cut result."""
    import duckdb  # imported here: it is slow, and the API imports this module at every cold start

    con = duckdb.connect()
    try:
        with tempfile.NamedTemporaryFile(suffix=".parquet") as f:
            f.write(parquet)
            f.flush()
            con.execute(f"CREATE TABLE t AS SELECT * FROM read_parquet('{f.name}')")
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
        try:
            statements = con.extract_statements(sql)
            if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
                raise QueryError("only one SELECT statement may run")
            rel = con.execute(sql)
            names = [c[0] for c in rel.description]
            rows = rel.fetchmany(MAX_ROWS + 1)
            if len(rows) > MAX_ROWS:
                raise QueryError(f"it returned more than {MAX_ROWS} rows: group more coarsely, "
                                 f"or keep the largest {MAX_ROWS} with ORDER BY … LIMIT {MAX_ROWS} and say so")
            return [dict(zip(names, map(_plain, row))) for row in rows]
        except duckdb.Error as e:
            raise QueryError(str(e)) from e
    finally:
        con.close()


def _plain(v):
    """A JSON-native value: Decimals as floats, dates and other objects as text."""
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    try:
        return float(v)
    except (TypeError, ValueError):
        return str(v)


_DATE = re.compile(r"\d{4}(-\d{2}(-\d{2})?)?([ T].*)?$")  # 2023, 2023-04, 2023-04-01, a timestamp
# ponytail: a period is an ISO date or an integer year/month/quarter/week; month names ("Jan") draw no line
_PERIOD = {"year": (1900, 2100), "month": (1, 12), "quarter": (1, 4), "week": (1, 53)}


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _period(name: str, values: list) -> bool:
    if all(isinstance(v, str) and _DATE.match(v) for v in values):
        return True
    ranges = [_PERIOD[w] for w in name.lower().split("_") if w in _PERIOD]
    return bool(ranges) and all(isinstance(v, int) and not isinstance(v, bool) and ranges[0][0] <= v <= ranges[0][1]
                                for v in values)


def chart(rows: list[dict], sql: str) -> Figure | None:
    """A chart of the query's own rows when their shape suits one, decided in code with no model
    call: one category and one number make bars (drawn largest first, the top :data:`TOP`); a
    date, month or year and one number make a line; one row or any other shape makes none. With
    several numbers the query's first is charted. Counts (``n``, ``n_trips``) are the rows behind
    the number, charted only when there is no other. The
    figure carries the SQL and the rows unchanged, so it always matches the table under it (§8)."""
    if len(rows) < 2:
        return None
    cols = {c: [r.get(c) for r in rows] for c in rows[0]}
    periods = [c for c, vs in cols.items() if _period(c, vs)]
    numbers = [c for c, vs in cols.items() if c not in periods and all(map(_number, vs))]
    labels = [c for c in cols if c not in periods and c not in numbers]
    counts = [c for c in numbers if c == "n" or c.startswith("n_")]  # the rows behind a value
    ys = [c for c in numbers if c not in counts] or [c for c in counts if c != "n"] or counts
    if not ys:
        return None
    if len(periods) == 1 and not labels:
        return Figure(spec={"kind": "line", "x": periods[0], "y": ys[0]}, query=sql.strip(), result=rows)
    if len(labels) == 1 and not periods:
        return Figure(spec={"kind": "bar", "x": labels[0], "y": ys[0], "top": TOP}, query=sql.strip(), result=rows)
    return None


def _rows_text(rows: list[dict]) -> str:
    return ", ".join(f"{k} = {v}" for k, v in rows[0].items())


def answer(store: Store, files, user: str, scope: Scope, question: str, claude: Claude,
           exclude: frozenset[str] = frozenset()) -> Answer:
    datasets = sorted((d for d in store.items(user, scope, kind="dataset") if d.table and d.id not in exclude),
                      key=lambda d: d.id)
    if not datasets:
        return refusal(question, "C", UnansweredCode.NO_TABLE_RESOLVED, "the knowledge base holds no dataset")
    by_id = {d.id: d for d in datasets}
    # The catalog is cached with the instructions: the retry reads it at the cached rate.
    system = [{"type": "text", "text": f"{SYSTEM}\n\n{catalog(datasets)}", "cache_control": {"type": "ephemeral"}}]

    error = None
    for _ in range(2):  # one retry, told why the first query failed
        ask = question if error is None else f"{question}\n\nYour last query failed: {error}\nFix it."
        try:
            plan = claude.json("numbers", question, system=system, messages=[{"role": "user", "content": ask}],
                               schema=SCHEMA, max_tokens=16000, effort="medium").data
        except NoRecording:  # offline with nothing recorded
            plan = {"outcome": "cannot_answer", "reason": "no recorded plan (offline replay)"}
        if plan["outcome"] == "ambiguous":
            return Answer(unanswered=[Unanswered(
                part=question, mode="C", code=UnansweredCode.NEEDS_DISAMBIGUATION,
                detail=plan.get("reason") or "several datasets could answer this; which one?",
                candidates=tuple(plan.get("candidates", ())))])
        item = by_id.get(plan.get("item", ""))
        if plan["outcome"] != "query" or item is None:
            return refusal(question, "C", UnansweredCode.NO_TABLE_RESOLVED,
                           plan.get("reason") or "no dataset holds what is asked")
        try:
            rows = run(_read_parquet(files, item), plan["sql"])
            break
        except QueryError as e:
            error = str(e)
    else:
        log.warning("numbers query failed on %s: %s", item.id, error)
        return refusal(question, "C", UnansweredCode.EXECUTION_FAILED,
                       f"{item.title} holds this, but WDB could not compute it from that dataset")

    if not rows or all(r.get("n") == 0 for r in rows):
        return refusal(question, "C", UnansweredCode.EMPTY_RESULT,
                       f"no rows in {item.title} match the question")
    # Several rows are a table, not a sentence: they stay in the citation for the reader to see.
    text = f"{plan['description']} {_rows_text(rows)}." if len(rows) == 1 else plan["description"]
    claim = Claim(text=text,
                  citations=(CitationC(source_file=source_name(item), note="", sql=plan["sql"].strip(),
                                       result=rows, item=item.id, title=item.title, as_of=item.as_of,
                                       grain=item.grain or "",
                                       assumptions=tuple(plan.get("assumptions", []))),),
                  mode="C")
    figure = chart(rows, plan["sql"])
    return Answer(claims=[claim], figures=[figure] if figure else [])
