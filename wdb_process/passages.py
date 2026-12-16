"""Step 4, passages (architecture §5): the item's text cut into passages with their locations,
each embedded with the item's title and summary in front so it makes sense alone.

The stored text is the passage alone, so a quote can be checked against it; only the embedding
sees the prefix. A table has no text: its passages are its column meanings and values.
"""

from __future__ import annotations

import json

from wdb_store.models import Item, Passage
from wdb_store.store import Store

from .embed import Embedder
from .read import is_done, record, stamp

SIZE = 1500  # characters, about 350 tokens
OVERLAP = 200


def cut(text: str) -> list[str]:
    """Pieces of at most ``SIZE`` characters, overlapping by about ``OVERLAP``, broken at a
    paragraph, line, sentence or word where one falls in the second half. Each piece is an exact
    substring of ``text``."""
    out, start = [], 0
    while len(text) - start > SIZE:
        window = text[start:start + SIZE]
        for sep in ("\n\n", "\n", ". ", " "):
            i = window.rfind(sep, SIZE // 2)
            if i != -1:
                end = start + i + len(sep)
                break
        else:
            end = start + SIZE
        out.append(text[start:end].strip())
        nxt = text.find(" ", end - OVERLAP, end)
        start = nxt + 1 if nxt != -1 else end - OVERLAP
    out.append(text[start:].strip())
    return [p for p in out if p]


def table_text(columns: list[dict]) -> str:
    """A table's columns as text: name, meaning, and the values or range the profile found."""
    lines = []
    for c in columns:
        d = c.get("domain") or {}
        line = f"{c['name']}: {c.get('meaning') or ''}".rstrip()
        if "values" in d:
            line += f" Values: {', '.join(map(str, d['values']))}."
        elif "min" in d:
            line += f" From {d['min']} to {d['max']}."
        lines.append(line)
    return "\n".join(lines)


def passages(store: Store, files, item_id: str, embedder: Embedder) -> Item:
    """Cut and embed an item once per content, rule version and embedding model; needs describe."""
    item = store.get_item(item_id)
    want = stamp(store, item, embedder.model)
    if is_done(item, "passages", want):
        return item
    described = {k: want[k] for k in ("content_hash", "rule_version")}
    if not is_done(item, "describe", described):
        raise RuntimeError(f"Item {item_id} has not been described under the current rule version.")

    if item.table is not None:
        pieces = [(p, {}) for p in cut(table_text(item.table))]
    else:
        blocks = json.loads(files.read(item.id, "text.json"))
        pieces = [(p, b["location"]) for b in blocks for p in cut(b["text"])]
    prefix = f"{item.title}\n{item.summary}\n\n"
    vectors = embedder([prefix + text for text, _ in pieces], query=False)
    rv = store.rule_version()
    store.replace_passages(item.id, [Passage(rule_version=rv, text=text, location=loc, embedding=v)
                                     for (text, loc), v in zip(pieces, vectors)])
    return record(store, item, "passages", want, {})
