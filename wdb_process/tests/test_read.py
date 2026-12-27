import io
import json
import tempfile
from pathlib import Path

import duckdb
import pytest

from wdb_process.read import Unreadable, read

MD = b"Preamble line about the survey.\n\n# Methods\n\nNets were set at dawn.\n\n## Results\n\nCatch rose."

WIDE = (b"site_id,site,landing_date,catch_kg,species\n"
        + b"".join(f"S{i},{'Beira' if i % 2 else 'Pemba'},2024-0{1 + i % 3}-15,{i}.5,"
                   f"{'Tilapia' if i % 3 else ''}\n".encode() for i in range(40)))
LONG = (b"sample,parameter,value,unit\n"
        b"1,protein,18.2,g\n1,iron,1.1,mg\n2,protein,20.4,g\n2,iron,0.9,mg\n3,fat_pct,4,\n")


def pdf() -> bytes:
    import fitz

    doc = fitz.open()
    for text in ("Page one: mangrove survey.", "Page two: results by village."):
        doc.new_page().insert_text((72, 72), text)
    return doc.tobytes()


def docx() -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph("A short preamble.")
    doc.add_heading("Findings", level=1)
    doc.add_paragraph("Oysters grew fastest in the lagoon.")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "lagoon", "12 mm"
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def xlsx(select: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.xlsx"
        con = duckdb.connect()
        con.install_extension("excel")
        con.load_extension("excel")
        con.sql(f"COPY ({select}) TO '{path}' (FORMAT xlsx, HEADER true)")
        return path.read_bytes()


def text_blocks(files, item):
    return json.loads(files.read(item.id, "text.json"))


@pytest.mark.parametrize("name,data,expected", [
    ("survey.md", MD, [{"section": "Preamble"}, {"section": "Methods"}, {"section": "Results"}]),
    ("report.pdf", pdf(), [{"page": 1}, {"page": 2}]),
    ("trial.docx", docx(), [{"section": "Preamble"}, {"section": "Findings"}]),
])
def test_documents_become_text_with_locations(store, files, add, name, data, expected):
    item = add("ana", name, data)
    read(store, files, item.id)
    blocks = text_blocks(files, item)
    assert [b["location"] for b in blocks] == expected
    assert all(b["text"] for b in blocks)


def test_a_docx_table_stays_in_its_section(store, files, add):
    item = add("ana", "trial.docx", docx())
    read(store, files, item.id)
    assert "lagoon  |  12 mm" in text_blocks(files, item)[1]["text"]


def test_a_merged_docx_cell_is_read_once():
    from docx import Document

    from wdb_process.read import read_document

    doc = Document()
    t = doc.add_table(rows=3, cols=3)
    t.cell(0, 0).merge(t.cell(0, 2)).text = "Deliverables"
    t.cell(1, 0).merge(t.cell(2, 0)).text = "Phase 1"
    for r in (1, 2):
        t.cell(r, 1).text, t.cell(r, 2).text = f"task {r}", f"month {r}"
    out = io.BytesIO()
    doc.save(out)
    text = read_document("tor.docx", out.getvalue())[0]["text"]
    assert text.split("\n") == ["Deliverables", "Phase 1  |  task 1  |  month 1", "task 2  |  month 2"]


def test_a_note_is_its_own_text(store, files):
    from wdb_process.receive import receive

    item, _ = receive(store, "ana", text="Fishers asked for ice at the landing site.")
    read(store, files, item.id)
    assert text_blocks(files, item) == [{"text": "Fishers asked for ice at the landing site.",
                                         "location": {}}]


def test_a_wide_table_is_profiled_and_saved_as_parquet(store, files, add):
    item = add("ana", "landings.csv", WIDE)
    item = read(store, files, item.id)
    cols = {c["name"]: c for c in item.table}
    assert cols["catch_kg"]["domain"] == {"kind": "numeric", "n_missing": 0, "min": "0.5", "max": "39.5"}
    assert cols["site"]["domain"]["values"] == ["Beira", "Pemba"]
    assert cols["landing_date"]["domain"] == {"kind": "datetime", "n_missing": 0,
                                                     "min": "2024-01-15", "max": "2024-03-15"}
    assert cols["site_id"]["domain"]["kind"] == "id"
    assert cols["site_id"]["domain"]["examples"] == ["S0", "S1", "S10", "S11", "S12"]
    assert cols["species"]["domain"]["n_missing"] == 14
    assert all(c["meaning"] is None for c in item.table)

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.parquet"
        path.write_bytes(files.read(item.id, "table.parquet"))
        assert duckdb.sql(f"SELECT count(*), sum(catch_kg) FROM '{path}'").fetchone() == (40, 800.0)


def test_a_long_table_gets_a_domain_per_parameter(store, files, add):
    item = read(store, files, add("ana", "nutrients.csv", LONG).id)
    names = [c["name"] for c in item.table]
    assert names == ["sample", "parameter", "value"]  # the unit column is folded into the value's
    value = item.table[2]["domain"]
    assert value["parameter_column"] == "parameter" and value["unit_column"] == "unit"
    assert value["parameters"] == [
        {"parameter": "fat_pct", "n": 1, "unit": "%", "min": "4", "max": "4"},
        {"parameter": "iron", "n": 2, "unit": "mg", "min": "0.9", "max": "1.1"},
        {"parameter": "protein", "n": 2, "unit": "g", "min": "18.2", "max": "20.4"},
    ]


def test_an_xlsx_table_is_read(store, files, add):
    data = xlsx("SELECT * FROM (VALUES ('Beira', 3.5), ('Pemba', 1.0)) t(site, catch_kg)")
    item = read(store, files, add("ana", "landings.xlsx", data).id)
    assert [(c["name"], c["domain"]["kind"]) for c in item.table] == [("site", "categorical"),
                                                                        ("catch_kg", "numeric")]


@pytest.mark.parametrize("name,data,problem", [
    ("t.csv", b"site,,kg\nBeira,x,1\n", "blank column header"),
    ("t.csv", b"site,kg\nBeira,1\n\nsite,kg\nPemba,2\n", "more than one table"),
    ("t.csv", b"site,2021,2022,2023\nBeira,1,2,3\n", "pivot table"),
    ("t.csv", b"Landings 2024\nsite,kg,gear\nBeira,1,net\n", "title above the real header"),
    ("t.csv", b"site,kg\nBeira,1,extra\n", "do not have the header's 2 columns"),
    ("t.xlsx", xlsx("SELECT * FROM (VALUES ('Beira', 1), (NULL, NULL), ('Pemba', 2)) t(site, kg)"),
     "more than one table"),
])
def test_an_untidy_table_is_refused_with_what_to_fix(store, files, add, name, data, problem):
    item = add("ana", name, data)
    with pytest.raises(Unreadable, match=problem):
        read(store, files, item.id)


def test_a_file_that_does_not_match_its_upload_hash_is_refused(store, files, add):
    item = add("ana", "survey.md", MD)
    files.objects[item.file] = b"something else"
    with pytest.raises(Unreadable, match="does not match"):
        read(store, files, item.id)


def test_reading_again_does_nothing_until_the_rule_version_changes(store, files, add):
    item = read(store, files, add("ana", "survey.md", MD).id)
    assert item.steps["read"] | {"at": None} == {"content_hash": item.content_hash,
                                                "rule_version": 1, "model": None, "at": None}
    files.objects.pop(f"items/{item.id}/text.json")
    read(store, files, item.id)
    assert f"items/{item.id}/text.json" not in files.objects  # skipped: nothing changed

    store.set_setting("rule_version", 2)
    assert read(store, files, item.id).steps["read"]["rule_version"] == 2
    assert f"items/{item.id}/text.json" in files.objects
