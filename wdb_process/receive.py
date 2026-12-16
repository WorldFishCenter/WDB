"""Step 1, receive (architecture §5): the content hash, and the duplicate check against the store."""

from __future__ import annotations

import hashlib
from uuid import uuid4

from wdb_store import gate
from wdb_store.files import DERIVED, object_path
from wdb_store.models import Item, State
from wdb_store.store import Store


def content_hash(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def receive(store: Store, owner: str, *, name: str | None = None, file_hash: str | None = None,
            text: str | None = None, share: bool = False) -> tuple[Item, bool]:
    """A file (its ``name`` and the ``file_hash`` the browser computed before uploading) or a
    ``text`` written in the app. Returns ``(item, True)`` for a new item, or ``(existing, False)``
    when the user can already see an item with the same content.

    Another user's private item never counts as a duplicate: saying so would reveal it.
    """
    if (text is None) == (name is None) or (name is not None and not file_hash):
        raise ValueError("Give a file name and its hash, or a text.")
    if name in DERIVED:
        raise ValueError(f"{name!r} is reserved for a file WDB derives; rename the file.")
    h = content_hash(text.encode()) if text is not None else file_hash
    for item in store.items_by_hash(h):
        if item.visibility == "org" or (item.owner == owner and item.state is not State.RETIRED):
            return item, False
    item_id = uuid4().hex
    item = gate.receive(owner, share=share, id=item_id, content_hash=h, text=text,
                        file=object_path(item_id, name) if name else None)
    store.add_item(item)
    return item, True
