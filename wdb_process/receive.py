"""Step 1, receive (architecture §5): the content hash, the duplicate check against the store, and
fetching a link."""

from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from wdb_store import gate
from wdb_store.files import DERIVED, object_path
from wdb_store.models import Item, State
from wdb_store.store import Store


class Unreadable(Exception):
    """The item cannot be read; the message is the reason its owner sees."""


def content_hash(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def receive(store: Store, owner: str, *, name: str | None = None, file_hash: str | None = None,
            text: str | None = None, share: bool = False, kind: str | None = None,
            url: str | None = None, owner_name: str = "") -> tuple[Item, bool]:
    """A file (its ``name`` and the ``file_hash`` the browser computed before uploading) or a
    ``text`` written in the app, with the ``kind`` its writer chose (note or idea) and the ``url``
    it came from, if any. Returns ``(item, True)`` for a new item, or ``(existing, False)`` when
    the user can already see an item with the same content.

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
    item = gate.receive(owner, share=share, owner_name=owner_name, id=item_id, content_hash=h,
                        text=text, kind=kind, url=url, file=object_path(item_id, name) if name else None)
    store.add_item(item)
    return item, True


# ---- links ----

MAX_LINK_BYTES = 32 * 1024 * 1024
# What a link may serve as a file WDB reads (read.py); a web page or plain text becomes a text item.
LINK_FILES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "text/csv": ".csv",
    "text/markdown": ".md",
}


def _public(url: str) -> None:
    """Refuse a link that is not http(s) or whose host resolves to a non-public address: the API
    must not be made to fetch from its own network (cloud metadata, internal services)."""
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise Unreadable("Only http and https links can be added.")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except (socket.gaierror, UnicodeError) as e:
        raise Unreadable(f"WDB could not find {u.hostname}.") from e
    if not all(ipaddress.ip_address(info[4][0]).is_global for info in infos):
        raise Unreadable("That link points into a private network; WDB fetches only public pages.")


class _CheckRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url: str) -> tuple[str, bytes]:
    """``(content type, body)``. ponytail: the host is checked when resolved, not pinned for the
    connection, so DNS rebinding can slip past; pin the address if links come from untrusted users."""
    _public(url)
    opener = urllib.request.build_opener(_CheckRedirects)
    req = urllib.request.Request(url, headers={"User-Agent": "WDB-link-fetcher"})
    try:
        with opener.open(req, timeout=20) as resp:
            data = resp.read(MAX_LINK_BYTES + 1)
            ctype = resp.headers.get("Content-Type", "")
    except urllib.error.URLError as e:
        raise Unreadable(f"WDB could not fetch that link: {getattr(e, 'reason', e)}.") from e
    if len(data) > MAX_LINK_BYTES:
        raise Unreadable("That link serves more than 32 MB.")
    return ctype, data


class _Text(HTMLParser):
    """A web page's visible text, one line per block."""
    SKIP = {"script", "style", "noscript", "template", "svg"}
    BLOCKS = {"p", "div", "li", "tr", "td", "th", "title", "section", "article", "header",
              "footer", "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        self.skipping += tag in self.SKIP
        if tag == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag):
        self.skipping -= tag in self.SKIP and self.skipping > 0
        if tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def fetch(url: str, get=_get) -> dict:
    """A link's content: ``{"name", "data"}`` for a file WDB reads, or ``{"text"}`` for a page."""
    ctype, data = get(url)
    mime, _, params = ctype.partition(";")
    mime = mime.strip().lower()
    if suffix := LINK_FILES.get(mime):
        last = re.sub(r"[^\w.\- ]", "_", unquote(urlsplit(url).path.rsplit("/", 1)[-1]))
        return {"name": last if last.lower().endswith(suffix) else f"link{suffix}", "data": data}
    if mime not in ("text/html", "application/xhtml+xml", "text/plain"):
        raise Unreadable(f"WDB cannot add links to {mime or 'this kind of content'} yet.")
    charset = re.search(r"charset=([\w-]+)", params)
    text = data.decode(charset.group(1) if charset else "utf-8", errors="replace")
    if mime != "text/plain":
        page = _Text()
        page.feed(text)
        text = "".join(page.parts)
    text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not text:
        raise Unreadable("No text found at that link.")
    return {"text": text}


def receive_link(store: Store, files, owner: str, url: str, *, share: bool = False,
                 owner_name: str = "", get=_get) -> tuple[Item, bool]:
    """Fetch a link and receive what it serves: a file is stored as the item's original, a page as
    its text. The duplicate check runs on the content, as for anything else."""
    got = fetch(url, get)
    if "text" in got:
        return receive(store, owner, text=got["text"], url=url, share=share, owner_name=owner_name)
    item, new = receive(store, owner, name=got["name"], file_hash=content_hash(got["data"]), url=url,
                        share=share, owner_name=owner_name)
    if new:
        files.save(item.id, got["name"], got["data"])
    return item, new
