"""Step 3, describe (architecture §5): one Claude call returns the item's type, title, summary,
authors, date, language and, for a table, what each column means and what one row records (its
grain). Replaces the companion notes.

The model id comes from the store's settings (``models`` → ``describe``). :class:`LiveDescriber`
calls the API; :class:`ReplayDescriber` returns recorded answers keyed by content hash, for tests.
"""

from __future__ import annotations

import csv
import io
import json
import tempfile
from pathlib import Path
from typing import Protocol, get_args

from wdb_store.models import Item, ItemType, kind_of
from wdb_store.store import Store

from .read import is_done, record, stamp
from .receive import github_repo

DEFAULT_MODEL = "claude-opus-5-5"
# ponytail: a longer text is cut here (~100k tokens) and Claude is told so; describe from parts
# if very long documents get poor summaries.
MAX_CHARS = 400_000
SAMPLE_ROWS = 20

SYSTEM = """\
You describe one item that someone added to WorldFish's shared knowledge base: a document, a data \
table, a note or an idea. Your description is what people see when they find the item, and what \
search uses to understand it.

Return:
- type: what the item is, from its content and its link, one of: "scientific paper" (a research \
article, published or preprint, or a thesis); "report" (a project, technical or donor report, or a \
brief); "proposal" (a funding or project proposal, a concept note); "presentation" (slides or a \
poster); "protocol or manual" (a method, procedure, guideline, questionnaire, manual or training \
material); "dataset" (a data table, or a page that offers one); "code repository" (a software \
repository, such as one on GitHub, or its README); "application or website" (an app, a dashboard, \
a tool or a website); "project" (a page about a project, programme or initiative: its aims, \
partners, places, history); "note" (a short piece someone wrote down: an observation, minutes, a \
summary); "idea" (a suggestion or question worth pursuing, not yet a proposal); "other" (anything \
else).
- title: the item's own title if it has one, else a short descriptive title.
- summary: two to four sentences on what the item is about and what it contains: its subject, \
places, species, period, findings. Say what it is about, not how the file is laid out. For a code \
repository: what it is for, who uses it, and what data goes in and comes out, not how its code \
is built.
- authors: the people or organisations the item names as its authors; empty if it names none.
- date: when the item was written or published, as YYYY, YYYY-MM or YYYY-MM-DD; empty if it does \
not say.
- language: the ISO 639-1 code of the item's main language.
- columns: for a table, every column with its meaning in one short sentence (units included where \
the data shows them); empty for anything else.
- grain: for a table, one line saying what one row records, as a real-world subject: "one catch \
item of a trip", "one nutrient value for one ingredient". Never the table's shape ("one row per \
record", "long format", "tidy"). Empty for anything else.

Use only what the item shows. Leave a field empty rather than guess."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["type", "title", "summary", "authors", "date", "language", "columns", "grain"],
    "properties": {
        "type": {"type": "string", "enum": list(get_args(ItemType))},
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "authors": {"type": "array", "items": {"type": "string"}},
        "date": {"type": "string"},
        "language": {"type": "string"},
        "columns": {"type": "array", "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["name", "meaning"],
            "properties": {"name": {"type": "string"}, "meaning": {"type": "string"}},
        }},
        "grain": {"type": "string"},
    },
}


class DescribeError(Exception):
    """The call returned no usable description; the message is the reason its owner sees."""


class Describer(Protocol):
    def __call__(self, model: str, content_hash: str, prompt: str) -> tuple[dict, str]:
        """The description, and the id of the model that wrote it."""


class LiveDescriber:
    """One structured-output Claude call; extract and match reuse it with their own prompt."""
    system, schema, error = SYSTEM, SCHEMA, DescribeError

    def __init__(self, client=None, effort: str = "medium") -> None:
        if client is None:
            import anthropic  # imported lazily so the offline path needs no credentials

            client = anthropic.Anthropic()
        self.client, self.effort = client, effort

    def __call__(self, model: str, content_hash: str, prompt: str) -> tuple[dict, str]:
        resp = self.client.beta.messages.create(
            model=model,
            max_tokens=16000,
            # The fixed instructions, read from the cache when items come in a row (a reprocess, a backfill).
            system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": self.effort,
                           "format": {"type": "json_schema", "schema": self.schema}},
            # On a refusal the API reruns the request on a fallback model; resp.model says which.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if resp.stop_reason in ("refusal", "max_tokens"):
            raise self.error(f"The call stopped early ({resp.stop_reason}).")
        text = next(b.text for b in resp.content if b.type == "text")
        return json.loads(text), resp.model


class ReplayDescriber:
    """Recorded descriptions keyed by content hash; ``calls`` lists the hashes asked for."""
    error, what = DescribeError, "description"

    def __init__(self, recorded: dict[str, dict]) -> None:
        self.recorded, self.calls = recorded, []

    def __call__(self, model: str, content_hash: str, prompt: str) -> tuple[dict, str]:
        self.calls.append(content_hash)
        if content_hash not in self.recorded:
            raise self.error(f"No recorded {self.what} for this content (offline replay).")
        return self.recorded[content_hash], model


def _location(loc: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in loc.items())


def build_prompt(files, item: Item) -> str:
    """What Claude reads: a document's text with its locations, or a table's profile and first rows."""
    if item.table is not None:
        import duckdb  # imported here: it is slow, and the API imports this module at every cold start

        name = item.file.rsplit("/", 1)[1]
        profile = [{k: c[k] for k in ("name", "type", "domain")} for c in item.table]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "table.parquet"
            path.write_bytes(files.read(item.id, "table.parquet"))
            # As text in SQL: DuckDB turns a time-zone timestamp into Python only with pytz installed.
            rel = duckdb.sql(f"SELECT COLUMNS(*)::VARCHAR FROM '{path}' LIMIT {SAMPLE_ROWS}")
            out = io.StringIO()
            csv.writer(out).writerows([rel.columns, *rel.fetchall()])
        return (f"A data table, file name {name!r}.\n\nColumns and their values:\n"
                f"{json.dumps(profile, ensure_ascii=False, default=str)}\n\n"
                f"First {SAMPLE_ROWS} rows:\n{out.getvalue()}")

    blocks = json.loads(files.read(item.id, "text.json"))
    text = "\n\n".join(f"[{_location(b['location'])}]\n{b['text']}" if b["location"] else b["text"]
                       for b in blocks)
    what = (f"A file, name {item.file.rsplit('/', 1)[1]!r}" if item.file
            else "A GitHub repository's description, README and docs" if github_repo(item.url or "")
            else "A web page" if item.url else "A text written in the app")
    if item.url:
        what += f", from {item.url}"
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS]
        what += f" (its text is long: only the first {MAX_CHARS:,} characters follow)"
    return f"{what}.\n\n{text}"


def grain_line(text: str | None) -> str | None:
    """A grain line fit to keep: stripped, and None when empty or when it names a shape or format
    (the format-blind rule: grain is a subject, not a shape)."""
    from .extract import format_blind  # extract builds on this module

    text = (text or "").strip()
    return text if text and not format_blind(text, relation=False) else None


def item_type(item: Item, described: str | None) -> str | None:
    """The item's type: a person's choice stays; a note or idea written in the app is what its writer
    said; a link to a GitHub repository is a code repository; anything else is what describe said."""
    if item.type_by:
        return item.type
    if item.text is not None and item.url is None and item.kind in ("note", "idea"):
        return item.kind
    if github_repo(item.url or ""):
        return "code repository"
    return described or None


def describe(store: Store, files, item_id: str, describer: Describer) -> Item:
    """Describe an item once per content, rule version and model; needs the read step first."""
    item = store.get_item(item_id)
    model = store.get_setting("models", {}).get("describe", DEFAULT_MODEL)
    want = stamp(store, item, model)
    if is_done(item, "describe", want):
        return item
    if not is_done(item, "read", stamp(store, item, None)):
        raise RuntimeError(f"Item {item_id} has not been read under the current rule version.")

    result, served_by = describer(model, item.content_hash, build_prompt(files, item))
    fields = {k: result[k] for k in ("title", "summary", "authors")}
    if t := item_type(item, result.get("type")):
        fields |= {"type": t, "kind": kind_of(t)}
    fields |= {"date": result["date"] or None, "language": result["language"] or None}
    if item.table is not None:
        meanings = {c["name"]: c["meaning"] for c in result["columns"]}
        fields["table"] = [{**c, "meaning": meanings.get(c["name"]) or None} for c in item.table]
        if not item.grain_by:  # a person's grain stays as they confirmed it
            fields["grain"] = grain_line(result.get("grain"))
    return record(store, item, "describe", {**want, "served_by": served_by}, fields)
