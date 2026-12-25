"""Step 5, extract (architecture §5, D10): one Claude call returns the things an item is about and
the relations it states between them, each with the words that support it.

Two checks run on the answer before anything is kept: the **format-blind rule** (no link on a
table's shape or format, no stored similarity) and the **quote check** (a quote must be in what
Claude read). What fails is dropped and counted.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

from wdb_store.models import Item, Link
from wdb_store.store import Store

CATEGORIES = ("person", "organisation", "place", "project", "publication", "dataset", "species",
              "topic")
# scheme → how its values are written, so the same code is always the same string.
SCHEMES = {"iso3166": str.upper, "gaul": str, "asfis": str.upper, "fishbase": str,
           "doi": str.lower, "ror": str.lower, "orcid": str.upper}

SYSTEM = """\
You read one item from WorldFish's shared knowledge base (a document, a data table, a note or an \
idea) and list the things it is about, so it can be connected to every other item about the same \
things.

A thing is a real-world entity that another item could also mention. Each gets one category:
- person; organisation (funders, partners, ministries, companies); place (countries, regions, \
districts, sites, water bodies); project (initiatives, programmes and platforms that WorldFish \
or its partners run, and their parts: a country deployment, an app, a portal, a pipeline or a \
repository of one); publication (a paper, report or book the item cites or is); dataset (a \
named data collection); species (an organism or group of organisms); topic (everything else: \
gear, nutrients, methods, policies, and a tool or service an item only uses, such as a survey app \
or a data repository…).
- Do not list the item's own outline (its sections, chapters or figures): those are found by \
searching its text.
- A code repository is about the project it serves, the places it works in, the people and \
organisations who use it and the datasets it reads or writes: list those, not its code (files, \
functions, languages, libraries, services it runs on).
- Name each thing by the one name it is known by: the proper name a project uses for itself \
("Peskas", not "the Peskas platform"), the full name of an organisation or place, the common \
English name of a species. Other names the item uses go in aliases (other languages, \
abbreviations, scientific names).
- A whole and its parts are different things. The bare name is the whole's: a part is named as \
itself, with its whole's name in it where the item gives one ("Peskas Kenya", "Peskas Kenya data \
pipeline"), never by its whole's bare name. A repository's name is an alias of the part whose code \
it holds, not of the whole. Never give a part its whole's name as an alias, or a whole its part's. \
What a project produced (a dataset, a database) is named as itself, never by the name of what \
produced it.
- codes: the standard codes you are sure of, as "scheme:value": iso3166 (country, e.g. \
"iso3166:MZ"), gaul (FAO GAUL unit), asfis (FAO ASFIS 3-alpha species code, e.g. "asfis:TLN"), \
fishbase (FishBase species id), doi, ror, orcid. Leave it empty rather than guess a code.
- description: one sentence on what the thing is, in general terms (e.g. "Country in southern \
Africa."), not what this item says about it.
- quote: words copied exactly from the item that show it is about this thing.

Relations: the connections the item states between two things you listed (e.g. Peskas — operates \
in → Mozambique), each thing named exactly as you named it in your list, with a short relation \
in plain words, basis \
"extracted" when the item states it or "inferred" when you conclude it from what it states, and \
an exact quote. When one project is a part of another (a country deployment of a platform, an app \
or a pipeline of a deployment), state it from the part to its nearest whole with exactly the \
relation "part of". What a project produced is not a part of it: state it as the item says it \
("produces").

Format-blind rule. Connect things only on what they mean: the same study, shared variables, one \
feeding another, the same site, species or subject. Never list a thing, or a relation, whose basis \
is a table's shape, format or storage: wide or long layout, tidy data, entity-attribute-value, \
"one row per …" as a structure, a parameter per column, file type, encoding. These are shared by \
every file of that form and connect nothing. Grain is not shape: what one row records (a catch, \
a trip, a nutrient value) is a subject and may be a thing. Never state that two things are \
similar or related: similarity is computed when it is shown, not stored.

Use only what the item shows."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["things", "relations"],
    "properties": {
        "things": {"type": "array", "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["category", "name", "aliases", "codes", "description", "quote"],
            "properties": {
                "category": {"type": "string", "enum": list(CATEGORIES)},
                "name": {"type": "string"},
                "aliases": {"type": "array", "items": {"type": "string"}},
                "codes": {"type": "array", "items": {"type": "string"}},
                "description": {"type": "string"},
                "quote": {"type": "string"},
            },
        }},
        "relations": {"type": "array", "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["subject", "relation", "object", "basis", "quote"],
            "properties": {
                "subject": {"type": "string"},
                "relation": {"type": "string"},
                "object": {"type": "string"},
                "basis": {"type": "string", "enum": ["extracted", "inferred"]},
                "quote": {"type": "string"},
            },
        }},
    },
}


class ExtractError(Exception):
    """The call returned no usable extraction; the message is the reason its owner sees."""


# ---- wholes and their parts (architecture §4.4) ----

PART_OF = "part of"  # the one relation between things the code reads: a part to its nearest whole


def as_part_of(relation: str) -> str:
    """``relation``, with "is part of" (any case or spacing) written as :data:`PART_OF`."""
    return PART_OF if _norm(relation) in (PART_OF, "is part of") else relation


def part_of(relation: str, subject_category: str, object_category: str) -> bool:
    """A link is *part of* only between two projects; between other things it is plain text."""
    return relation == PART_OF and subject_category == object_category == "project"


# ---- the format-blind rule, as code ----

_SIMILAR = re.compile(r"\bsimilar|\bresembl|\brelated\b|\brelates\b|\bsemantic", re.I)
_SHAPE = re.compile(
    r"\b(wide|long)[- ](format|form|layout|table)|\btidy\b|\beav\b|entity[- ]attribute[- ]value"
    r"|\brows? (per|for each)\b|\bone row\b|\bcolumns? (per|for each)\b|\bparameter[- ]per[- ]column"
    r"|\bfile (type|format|extension)|\bencod|\b(csv|xlsx?|parquet|json)\b|\bspreadsheet"
    r"|\b(table|data|file|dataset)'?s? (shape|structure|layout|format)|\bsame (shape|structure|layout|format)"
    r"|\bstructural|\bformat", re.I)


def format_blind(text: str, *, relation: bool) -> str | None:
    """Why ``text`` (a relation, or a topic's name) breaks the format-blind rule, or None.

    A relation may not be a similarity (computed when shown, never stored) or name a shape or
    format; a topic may not be a shape or format.
    """
    if relation and (m := _SIMILAR.search(text)):
        return f"similarity is not stored ({m.group(0)!r})"
    if m := _SHAPE.search(text):
        return f"shape or format is not a connection ({m.group(0)!r})"
    return None


# ---- what a person writes (architecture §6): a curated link (T24) and a dataset's grain (T25) ----

def curated_link(store: Store, subject: str, relation: str, obj: str, note: str, *, author: str,
                 author_name: str, **fields) -> Link:
    """A connection a person adds to an item, stamped as theirs, under the rules of a link WDB finds:
    ``ValueError`` saying why it may not be kept. Which things it may join is the store's to check
    (:meth:`Store.put_curated_link`)."""
    relation, note = relation.strip(), note.strip()
    if not (relation and note):
        raise ValueError("A connection needs a relation and a note saying why.")
    if subject == obj:
        raise ValueError("A connection joins two different things.")
    if why := format_blind(relation, relation=True):
        raise ValueError(f"Not a connection WDB keeps: {why}.")
    if (relation := as_part_of(relation)) == PART_OF:
        cats = {t.id: t.category for t in store.things_by_ids([subject, obj])}
        if not part_of(relation, cats.get(subject, ""), cats.get(obj, "")):
            raise ValueError("“Part of” joins two projects, from the part to its whole.")
    at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return Link(rule_version=store.rule_version(), subject=subject, relation=relation, object=obj,
                note=note, basis="curated", model="", author=author, author_name=author_name, at=at, **fields)


def dataset_grain(text: str, item: Item) -> str | None:
    """What one row of ``item`` records, as a person writes it (None clears it), or ``ValueError``:
    only a dataset has a grain, and a grain is a subject, never the table's shape."""
    if item.table is None:
        raise ValueError("Only a dataset has a grain.")
    if why := format_blind(text, relation=False):
        raise ValueError(f"Say what one row records, not the table's shape: {why}.")
    return text.strip() or None


# ---- the quote check ----

_DASH = re.compile(r"\s*[-­‐-―−]\s*")  # hyphens, soft hyphens, dashes, minus
_QUOTE = str.maketrans("“”„‟‘’‚‛", "\"\"\"\"''''", "*`")


def _norm(text: str) -> str:
    # PDF text splits words across lines ("fish-\neries") and uses typographic dashes and quotes,
    # and Markdown wraps words in ** and `, that Claude writes plainly; none of that changes which
    # words were said.
    text = _DASH.sub("", unicodedata.normalize("NFKC", text).translate(_QUOTE))
    return " ".join(text.split()).casefold()


def quoted(quote: str, source: str) -> bool:
    """``quote`` appears in ``source``, ignoring case, spacing, hyphenation and quote styles."""
    q = _norm(quote)
    return bool(q) and q in _norm(source)


def _code(code: str) -> str | None:
    scheme, _, value = code.partition(":")
    scheme, value = scheme.strip().lower(), value.strip()
    return f"{scheme}:{SCHEMES[scheme](value)}" if scheme in SCHEMES and value else None


def prompt(item: Item, body: str) -> str:
    grain = f"\nOne row is: {item.grain}" if item.grain else ""
    return f"Title: {item.title}\nSummary: {item.summary}{grain}\n\n{body}"


def check(found: dict, source: str) -> tuple[list[dict], list[dict], dict]:
    """The things and relations that pass both checks, and how many of each were dropped."""
    dropped = {"format_blind": 0, "unquoted": 0}
    things: list[dict] = []
    for t in found["things"]:
        if t["category"] == "topic" and any(format_blind(n, relation=False)
                                            for n in (t["name"], *t["aliases"])):
            dropped["format_blind"] += 1
        elif not quoted(t["quote"], source):
            dropped["unquoted"] += 1
        else:
            things.append({**t, "codes": sorted({c for c in map(_code, t["codes"]) if c})})
    # Relations name their things: Claude miscounted positions in a long list and linked neighbours.
    # ponytail: two kept things with one name resolve to the first; the category would tell them apart
    at: dict[str, int] = {}
    for i, t in enumerate(things):
        at.setdefault(_norm(t["name"]), i)
    relations = []
    for r in found["relations"]:
        s, o = at.get(_norm(r["subject"])), at.get(_norm(r["object"]))
        if s is None or o is None or s == o:
            continue  # names a thing that was dropped or not listed, or one thing twice
        if format_blind(r["relation"], relation=True):
            dropped["format_blind"] += 1
        elif not quoted(r["quote"], source):
            dropped["unquoted"] += 1
        else:
            relations.append({**r, "subject": s, "object": o, "relation": as_part_of(r["relation"])})
    return things, relations, dropped
