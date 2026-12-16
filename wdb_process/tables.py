"""Tables: the tidy-shape check and the column profile, moved from ``.claude/scripts/dict_enricher.py``
(architecture §5 step 2; the script goes at T21). DuckDB does the loading and typing, so no pandas.

A table is either *wide* (one row per entity, one column per variable) or *long* (a variable
column and a value column): a long table's values are profiled per parameter, never as one mixed
domain. The enricher's grain facts are not carried over: they only fed the graph build.
"""

from __future__ import annotations

import re

MAX_LIST = 30  # list a column's distinct values when there are at most this many
EXAMPLES = 5

# Column-name hints for a long table (case-insensitive, exact match).
VAR_NAME_HINTS = ("parameter", "variable", "var", "measure", "metric", "indicator", "attribute")
VALUE_NAME_HINTS = ("value", "val", "measurement", "quantity", "result", "reading", "amount")
UNIT_NAME_HINTS = ("unit", "units", "uom")
# A unit guessed from a parameter-name suffix when there is no unit column.
SUFFIX_UNITS = {
    "percent": "%", "pct": "%",
    "kcal_kg": "kcal/kg", "mj_kg": "MJ/kg", "kg": "kg", "g": "g", "mg": "mg",
    "mg_l": "mg/L", "mgl": "mg/L", "degc": "degC", "celsius": "degC",
}
NUMERIC = re.compile(r"TINYINT|SMALLINT|INTEGER|BIGINT|HUGEINT|UTINYINT|USMALLINT|UINTEGER|UBIGINT"
                     r"|UHUGEINT|FLOAT|DOUBLE|DECIMAL.*")


class NotTidy(Exception):
    """The table is not one tidy table; ``problems`` says what to fix."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


def _looks_numeric(s: str) -> bool:
    try:
        float(s.strip().replace(",", ""))
        return bool(s.strip())
    except ValueError:
        return False


def _looks_date(s: str) -> bool:
    s = s.strip()
    return bool(re.fullmatch(r"\d{4}[-/]\d{1,2}([-/]\d{1,2})?", s)
                or re.fullmatch(r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}", s))


def check_rows(rows: list[list[str]]) -> None:
    """The enricher's structural gate over raw rows (header first). Raises :class:`NotTidy`."""
    rows = [[(c or "") for c in r] for r in rows]
    while rows and all(c.strip() == "" for c in rows[-1]):
        rows.pop()
    if not rows:
        raise NotTidy(["the file is empty"])
    header, data = rows[0], rows[1:]
    problems: list[str] = []

    blank = [i + 1 for i, c in enumerate(header) if c.strip() == ""]
    if blank:
        problems.append(f"blank column header(s) at position(s) {blank}: a merged or multi-row "
                        f"header, or a missing column name. Give every column one plain name.")
    names = [c.strip().lower() for c in header if c.strip()]
    dupes = sorted({c.strip() for c in header if c.strip() and names.count(c.strip().lower()) > 1})
    if dupes:
        problems.append(f"duplicate column header(s) {dupes}: each column needs a unique name.")

    widths = [sum(1 for c in r if c.strip()) for r in data[:8]]
    if widths and len(names) <= 1 and max(widths) >= 3:
        problems.append("the first row looks like a title above the real header. Remove the rows "
                        "above the column headers so row 1 is the header.")

    gaps = [i + 2 for i, r in enumerate(data[:-1]) if all(c.strip() == "" for c in r)]
    if gaps:
        problems.append(f"blank row(s) at line(s) {gaps} mid-table: looks like more than one "
                        f"table. Put one table per file.")
    key = tuple(c.strip().lower() for c in header)
    repeats = [i + 2 for i, r in enumerate(data) if tuple(c.strip().lower() for c in r) == key]
    if repeats:
        problems.append(f"the header row repeats at line(s) {repeats}: looks like several tables "
                        f"joined. Put one table per file.")

    n = len(header)
    ragged = [i + 2 for i, r in enumerate(data) if any(c.strip() for c in r) and len(r) != n]
    if ragged:
        more = f" (+{len(ragged) - 10} more)" if len(ragged) > 10 else ""
        problems.append(f"row(s) at line(s) {ragged[:10]}{more} do not have the header's "
                        f"{n} columns.")

    valueish = [c for c in header if _looks_numeric(c) or _looks_date(c)]
    if len(header) >= 3 and len(valueish) >= max(2, len(header) / 2):
        problems.append(f"{len(valueish)} of {len(header)} column names are numbers or dates "
                        f"({valueish[:6]}): this looks like a pivot table. Reshape it to long: one "
                        f"column naming the variable and one `value` column.")
    if problems:
        raise NotTidy(problems)
    if not data:
        raise NotTidy(["the file has a header but no data rows."])


def _fmt_num(x) -> str:
    f = float(x)
    return str(int(f)) if f == int(f) and abs(f) < 1e15 else f"{f:.6g}"


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def describe_column(con, rel: str, name: str, dtype: str) -> dict:
    """One column's value domain, by the enricher's rules, computed in DuckDB."""
    c = _q(name)
    total, present = con.sql(f"SELECT count(*), count({c}) FROM {rel}").fetchone()
    missing = total - present
    if present == 0:
        return {"kind": "empty", "n_missing": missing}
    if NUMERIC.fullmatch(dtype):
        lo, hi = con.sql(f"SELECT min({c}), max({c}) FROM {rel}").fetchone()
        return {"kind": "numeric", "n_missing": missing, "min": _fmt_num(lo), "max": _fmt_num(hi)}
    if dtype == "DATE" or dtype.startswith("TIMESTAMP"):
        lo, hi = con.sql(f"SELECT min({c})::DATE, max({c})::DATE FROM {rel}").fetchone()
        return {"kind": "datetime", "n_missing": missing, "min": str(lo), "max": str(hi)}
    if dtype == "BOOLEAN":
        values = [r[0] for r in con.sql(f"SELECT DISTINCT {c}::VARCHAR v FROM {rel} "
                                         f"WHERE {c} IS NOT NULL ORDER BY v").fetchall()]
        return {"kind": "boolean", "n_missing": missing, "values": values}

    v = f"trim({c}::VARCHAR)"
    n_values, empty, avg_len = con.sql(
        f"SELECT count({c}), count(*) FILTER ({v} = ''), avg(length({v})) FROM {rel}").fetchone()
    distinct = [r[0] for r in con.sql(f"SELECT DISTINCT {v} d FROM {rel} WHERE {c} IS NOT NULL "
                                      f"AND {v} <> '' ORDER BY d").fetchall()]
    out = {"kind": "categorical", "n_distinct": len(distinct), "n_missing": missing + empty}
    if len(distinct) <= MAX_LIST:
        out["values"] = distinct
    else:
        out["kind"] = ("id" if len(distinct) == n_values else
                       "free_text" if (avg_len or 0) > 40 else "high_cardinality")
        out["examples"] = distinct[:EXAMPLES]
    return out


def _unit_from_name(name: str) -> str | None:
    low = name.lower()
    for suffix, unit in SUFFIX_UNITS.items():
        if low.endswith("_" + suffix) or low.endswith(suffix):
            return unit
    return None


def profile(con, rel: str) -> list[dict]:
    """Each column of ``rel``: name, DuckDB type, value domain, and an empty meaning for describe.

    A long table's value column gets one domain per parameter (range and unit).
    """
    cols = [(r[0], r[1]) for r in con.sql(f"DESCRIBE SELECT * FROM {rel}").fetchall()]
    lower = {n.strip().lower(): n for n, _ in cols}
    pick = lambda hints: next((lower[h] for h in hints if h in lower), None)  # noqa: E731
    var, value, unit = pick(VAR_NAME_HINTS), pick(VALUE_NAME_HINTS), pick(UNIT_NAME_HINTS)
    # ponytail: only one of variable/value found → read as wide (a tidy wide table may have a
    # "value" column); the enricher stopped and asked instead.
    long = var is not None and value is not None

    out = []
    for name, dtype in cols:
        if long and name == unit:
            continue
        if long and name == value:
            domain = {"kind": "per_parameter", "parameter_column": var, "unit_column": unit,
                      "parameters": _per_parameter(con, rel, var, value, unit)}
        else:
            domain = describe_column(con, rel, name, dtype)
        out.append({"name": name, "type": dtype, "domain": domain, "meaning": None})
    return out


def _per_parameter(con, rel: str, var: str, value: str, unit: str | None) -> list[dict]:
    units = f"list(DISTINCT {_q(unit)}::VARCHAR) FILTER ({_q(unit)} IS NOT NULL)" if unit else "[]"
    x = f"TRY_CAST({_q(value)} AS DOUBLE)"
    rows = con.sql(f"SELECT {_q(var)}::VARCHAR p, count({x}), min({x}), max({x}), {units} "
                   f"FROM {rel} GROUP BY p ORDER BY p").fetchall()
    out = []
    for p, n, lo, hi, us in rows:
        us = sorted(us or [])
        entry = {"parameter": p, "n": n,
                 "unit": us[0] if len(us) == 1 else (us or _unit_from_name(str(p)))}
        if n:
            entry["min"], entry["max"] = _fmt_num(lo), _fmt_num(hi)
        out.append(entry)
    return out
