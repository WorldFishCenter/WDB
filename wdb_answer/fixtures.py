"""A small knowledge base in memory and replayed model answers: offline tests of answering and of the
scorecard over it."""

import tempfile

import duckdb

from wdb_process.claude import ReplayClaude
from wdb_store.files import MemoryFiles
from wdb_store.models import Item, Link, Passage, State, Thing
from wdb_store.store import MemoryStore, _doc

from . import Backends

TABLE = [{"name": "site", "type": "VARCHAR", "meaning": "landing site",
          "domain": {"kind": "categorical", "values": ["Beira", "Pemba"]}},
         {"name": "catch_kg", "type": "DOUBLE", "meaning": "catch of the trip",
          "domain": {"kind": "numeric", "min": "1", "max": "9"}}]
DOC, DATA, BOBS = "d" * 32, "a" * 32, "b" * 32
QUOTE = "Peskas records catch at landing sites in Mozambique."


def parquet() -> bytes:
    with tempfile.TemporaryDirectory() as d:
        con = duckdb.connect()
        con.execute(f"COPY (SELECT * FROM (VALUES ('Beira', 2.0), ('Beira', 4.0), ('Pemba', 9.0)) "
                    f"v(site, catch_kg)) TO '{d}/t.parquet' (FORMAT parquet)")
        return open(f"{d}/t.parquet", "rb").read()


class Flat:
    """Every text has the same vector; the reranker gives each text a fixed score."""
    model, dimensions = "flat", 2

    def __init__(self, score: float = 0.9) -> None:
        self.score = score

    def __call__(self, texts, *, query=False):
        return [[1.0, 0.0] for _ in texts]

    def rerank(self, query, texts):
        return [self.score for _ in texts]


def memory_kb():
    """Ana's organisation items (a document, a dataset) and Bob's private note."""
    store, files = MemoryStore(), MemoryFiles()

    def item(id, owner="ana", visibility="org", **kw):
        store._insert("items", [_doc(Item(id=id, owner=owner, state=State.ORG if visibility == "org"
                                          else State.PRIVATE, visibility=visibility, **kw))])

    item(DOC, title="Peskas overview", kind="document", file="items/doc/peskas.pdf")
    item(DATA, title="Mozambique catch", kind="dataset", file="items/data/catch.csv", table=TABLE, date="2025-06")
    item(BOBS, owner="bob", visibility="private", title="Bob's notes", kind="note", text="x")
    files.write(DATA, "table.parquet", parquet())
    store.add_things([
        Thing(id="peskas", rule_version=1, category="project", name="Peskas", visibility="org"),
        Thing(id="mz", rule_version=1, category="place", name="Mozambique", aliases=["Moçambique"],
              codes=["iso3166:MZ"], visibility="org"),
        Thing(id="timor", rule_version=1, category="place", name="Timor-Leste", visibility="org"),
        Thing(id="kenya", rule_version=1, category="place", name="Kenya", visibility="org")])
    store.add_passages(DOC, [Passage(id="p1", rule_version=1, text=QUOTE, location={"page": 2},
                                       embedding=[1.0, 0.0])])
    link = dict(rule_version=1, basis="extracted", model="m")
    store.add_links(DOC, [Link(id="l1", subject=DOC, relation="about", object="peskas", quote="Peskas", **link),
                            Link(id="l2", subject="peskas", relation="operates in", object="mz", quote=QUOTE, **link)])
    # Bob's private link: never seen by Ana's questions.
    store.add_links(BOBS, [Link(id="l3", subject="timor", relation="near", object="kenya", quote="q", **link)])
    return store, files


def memory_backends(kb, routes=None, reasoned=None, written=None, plans=None, score=0.9,
                    asks=None, replies=None, kinds=None, described=None, extracted=None,
                    matched=None, queue=None) -> Backends:
    """``described``/``extracted``/``matched``: recorded processing answers keyed by content hash."""
    store, files = kb
    flat = Flat(score)
    recorded = {"route": routes, "connections": reasoned, "passages": written, "numbers": plans,
                "describe": described, "extract": extracted, "match": matched,
                # a plan: its questions, or the whole plan (an opening's kind and sections)
                "consult_plan": {m: q if isinstance(q, dict) else {"questions": [{"section": "", "question": x}
                                                                                 for x in q]}
                                 for m, q in (asks or {}).items()},
                "consult_compose": replies,
                "consult_kind": {m: {"kind": k} for m, k in (kinds or {}).items()}}
    return Backends(store, files, ReplayClaude({j: r for j, r in recorded.items() if r}, store=store),
                    flat, flat.rerank, queue=queue)
