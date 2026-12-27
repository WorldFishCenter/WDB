"""Step 2, read (architecture §5): a document becomes text blocks with their locations
(``text.json``); a table is checked for a tidy shape, profiled, and saved as ``table.parquet``.
Both are written next to the original in the item's GCS folder.
"""

from __future__ import annotations

import csv
import io
import json
import re
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from wdb_store.models import Item
from wdb_store.store import Store

from .receive import Unreadable, content_hash
from .tables import NotTidy, check_rows, profile

DOCUMENTS = (".pdf", ".docx", ".md", ".markdown")
TABLES = (".csv", ".xlsx")


# ---- step bookkeeping, shared with describe ----

def stamp(store: Store, item: Item, model: str | None) -> dict:
    return {"content_hash": item.content_hash, "rule_version": store.rule_version(), "model": model}


def is_done(item: Item, step: str, want: dict) -> bool:
    """Already ran on this content, under this rule version and model."""
    done = item.steps.get(step, {})
    return all(done.get(k) == v for k, v in want.items())


def record(store: Store, item: Item, step: str, want: dict, fields: dict) -> Item:
    at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    steps = {**item.steps, step: {**want, "at": at}}
    store.update_item(item.id, {**fields, "steps": steps})
    return item.model_copy(update={**fields, "steps": steps})


# ---- documents ----

def _pdf(data: bytes) -> list[dict]:
    import fitz  # PyMuPDF

    with fitz.open(stream=data, filetype="pdf") as doc:
        return [{"text": t, "location": {"page": i}}
                for i, page in enumerate(doc, start=1) if (t := page.get_text("text").strip())]


def _sections(pairs) -> list[dict]:
    """(heading or None, paragraph) pairs → one block per section."""
    out: list[dict] = []
    for heading, para in pairs:
        if heading is not None or not out:
            out.append({"text": "", "location": {"section": heading or "Preamble"}})
        if para:
            out[-1]["text"] = (out[-1]["text"] + "\n" + para).strip()
    return [b for b in out if b["text"]]


def _docx(data: bytes) -> list[dict]:
    from docx import Document
    from docx.table import Table

    def pairs():
        for block in Document(io.BytesIO(data)).iter_inner_content():
            if isinstance(block, Table):
                # A merged cell comes back once per grid column and row it spans: read it where it starts.
                taken = set()
                for row in block.rows:
                    texts = []
                    for c in row.cells:
                        if c._tc not in taken and (t := c.text.strip()):
                            texts.append(t)
                        taken.add(c._tc)
                    yield None, "  |  ".join(texts)
                continue
            text = block.text.strip()
            if text and block.style is not None and block.style.name.startswith("Heading"):
                yield text, None
            elif text:
                yield None, text
    return _sections(pairs())


def _markdown(data: bytes) -> list[dict]:
    def pairs():
        for line in data.decode("utf-8", errors="replace").splitlines():
            if m := re.match(r"#{1,6}\s+(.*)", line):
                yield m.group(1).strip(), None
            else:
                yield None, line.rstrip()
    return _sections(pairs())


def read_document(name: str, data: bytes) -> list[dict]:
    suffix = Path(name).suffix.lower()
    blocks = _pdf(data) if suffix == ".pdf" else _docx(data) if suffix == ".docx" else _markdown(data)
    if not blocks:
        hint = " A scanned PDF needs OCR first." if suffix == ".pdf" else ""
        raise Unreadable("No text found in the file." + hint)
    return blocks


# ---- tables ----

def _xlsx_sheets(data: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return re.findall(r'<sheet [^>]*name="([^"]+)"', z.read("xl/workbook.xml").decode())


def _sql(s: str) -> str:
    return s.replace("'", "''")


def read_table(name: str, data: bytes) -> tuple[list[dict], bytes]:
    """The column profile and the Parquet copy. Raises :class:`Unreadable` if the table is not tidy."""
    import duckdb  # imported here: it is slow, and the API imports this module at every cold start

    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / f"original{Path(name).suffix.lower()}", Path(tmp) / "table.parquet"
        src.write_bytes(data)
        con = duckdb.connect()
        try:
            if src.suffix == ".csv":
                check_rows(list(csv.reader(io.StringIO(data.decode("utf-8-sig")))))
                rel = f"read_csv('{src}', header=true)"
            else:
                con.install_extension("excel")
                con.load_extension("excel")
                sheets = {s: con.sql(f"SELECT * FROM read_xlsx('{src}', sheet='{_sql(s)}', header=false, "
                                     f"all_varchar=true, stop_at_empty=false)").fetchall()
                          for s in _xlsx_sheets(data)}
                filled = [s for s, rows in sheets.items() if any(any(c for c in r) for r in rows)]
                if len(filled) != 1:
                    raise NotTidy([f"the workbook has {len(filled)} sheets with data ({filled}): "
                                   f"submit one table per file."])
                check_rows([list(r) for r in sheets[filled[0]]])
                rel = f"read_xlsx('{src}', sheet='{_sql(filled[0])}', header=true, stop_at_empty=false)"
            con.sql(f"CREATE TABLE t AS SELECT * FROM {rel}")
            columns = profile(con, "t")
            con.sql(f"COPY t TO '{out}' (FORMAT parquet)")
        except NotTidy as e:
            raise Unreadable("The table is not one tidy table: " + "; ".join(e.problems)) from e
        except duckdb.Error as e:
            raise Unreadable(f"The table could not be read: {e}") from e
        finally:
            con.close()
        return columns, out.read_bytes()


# ---- the step ----

def read(store: Store, files, item_id: str) -> Item:
    """Read an item once per content and rule version; a rerun with nothing changed does nothing."""
    item = store.get_item(item_id)
    want = stamp(store, item, None)
    if is_done(item, "read", want):
        return item
    if item.text is not None:
        blocks = [{"text": item.text, "location": {}}]
        files.write(item.id, "text.json", json.dumps(blocks).encode())
        return record(store, item, "read", want, {})

    name = item.file.rsplit("/", 1)[1]
    data = files.read(item.id, name)
    if content_hash(data) != item.content_hash:
        raise Unreadable("The stored file does not match the one checked at upload.")
    suffix = Path(name).suffix.lower()
    if suffix in TABLES:
        columns, parquet = read_table(name, data)
        files.write(item.id, "table.parquet", parquet)
        return record(store, item, "read", want, {"table": columns})
    if suffix in DOCUMENTS:
        blocks = read_document(name, data)
        files.write(item.id, "text.json", json.dumps(blocks, ensure_ascii=False).encode())
        return record(store, item, "read", want, {})
    raise Unreadable(f"WDB cannot read {suffix or 'this kind of'} files yet "
                     f"(it reads {', '.join(DOCUMENTS + TABLES)}).")
