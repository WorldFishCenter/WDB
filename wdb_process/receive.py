"""Step 1, receive (architecture §5): the content hash, the duplicate check against the store, and
fetching a link."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urlsplit
from uuid import uuid4

from wdb_store import gate
from wdb_store.files import DERIVED, object_path
from wdb_store.models import Item, State
from wdb_store.store import Store


class Unreadable(Exception):
    """The item cannot be read; the message is the reason its owner sees, and ``status`` the HTTP
    status a link answered with, if any."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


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
        if item.visibility == "org" or (item.owner == owner and item.state not in (State.RETIRED, State.DELETED)):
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


def _get(url: str, headers: dict[str, str] | None = None) -> tuple[str, bytes]:
    """``(content type, body)``. ponytail: the host is checked when resolved, not pinned for the
    connection, so DNS rebinding can slip past; pin the address if links come from untrusted users."""
    _public(url)
    opener = urllib.request.build_opener(_CheckRedirects)
    req = urllib.request.Request(url, headers={"User-Agent": "WDB-link-fetcher"})
    for k, v in (headers or {}).items():
        # A credential is never carried across a redirect, which may lead to another host.
        (req.add_unredirected_header if k == "Authorization" else req.add_header)(k, v)
    try:
        with opener.open(req, timeout=20) as resp:
            data = resp.read(MAX_LINK_BYTES + 1)
            ctype = resp.headers.get("Content-Type", "")
    except urllib.error.URLError as e:
        raise Unreadable(f"WDB could not fetch that link: {getattr(e, 'reason', e)}.",
                         getattr(e, "code", None)) from e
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


# ---- GitHub repositories ----

GITHUB_API = "https://api.github.com"
DOC_BYTES, DOC_FILES = 32_000, 10  # docs/ Markdown read with a repository: small files, a few


def github_repo(url: str) -> tuple[str, str] | None:
    """``(owner, repo)`` for a link to a GitHub repository's front page, else None."""
    u = urlsplit(url)
    parts = u.path.strip("/").split("/")
    if u.hostname in ("github.com", "www.github.com") and len(parts) == 2 and all(parts):
        return parts[0], parts[1].removesuffix(".git")
    return None


def _markdown_text(md: str) -> str:
    """Markdown as it reads: without HTML comments, images (badges, logos) and HTML tags.
    ponytail: a tag is anything like ``<word ...>``, so ``List<String>`` in prose loses ``<String>``."""
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md)
    md = re.sub(r"\[\s*\]\([^)]*\)", "", md)  # a link whose only content was an image
    md = re.sub(r"</?[a-zA-Z][\w-]*(?:\s[^>]*)?/?>", "", md)  # not an autolink <https://…>
    md = "\n".join(line.rstrip() for line in md.splitlines())
    return re.sub(r"\n{3,}", "\n\n", md).strip()


def _github(owner: str, repo: str, get) -> str:
    """What a GitHub repository is for, through GitHub's API: its description, topics, website,
    README and small docs/ Markdown files, never its code. ``GITHUB_TOKEN``, when set, reaches
    private repositories."""
    token = os.environ.get("GITHUB_TOKEN")

    def api(path: str, raw: bool = False):
        headers = {"Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            _, data = get(f"{GITHUB_API}/repos/{owner}/{repo}{path}", headers)
        except Unreadable as e:
            if e.status in (403, 429):
                raise Unreadable("GitHub refused WDB's request: its rate limit is used up, or the "
                                 "token WDB uses has no access to this organisation. Try again in an "
                                 "hour, or ask an admin.", e.status) from e
            if e.status == 404 and path:
                return None  # no README, no docs/
            if e.status == 404:
                raise Unreadable(f"GitHub shows no repository {owner}/{repo}: " + (
                    "it does not exist, or the token WDB uses cannot see it." if token else
                    "it does not exist, or it is private and WDB has no GitHub token to read it."),
                    404) from e
            raise
        return data.decode("utf-8", errors="replace") if raw else json.loads(data)

    meta = api("")
    about = [meta["full_name"], meta.get("description") or ""]
    if meta.get("topics"):
        about.append("Topics: " + ", ".join(meta["topics"]))
    if meta.get("homepage"):
        about.append("Website: " + meta["homepage"])
    parts = ["\n".join(a for a in about if a)]
    if readme := api("/readme", raw=True):
        parts.append(_markdown_text(readme))
    docs = api("/contents/docs")
    docs = sorted((f for f in docs if f["type"] == "file" and f["name"].lower().endswith(".md")
                   and f["size"] <= DOC_BYTES), key=lambda f: f["name"])[:DOC_FILES] \
        if isinstance(docs, list) else []
    for f in docs:
        if md := api(f"/contents/{quote(f['path'])}", raw=True):
            parts.append(f"{f['path']}\n\n{_markdown_text(md)}")
    if len(parts) == 1 and not meta.get("description"):
        raise Unreadable(f"{owner}/{repo} has no description or README for WDB to read.")
    return "\n\n".join(p for p in parts if p)


def fetch(url: str, get=_get) -> dict:
    """A link's content: ``{"name", "data"}`` for a file WDB reads, or ``{"text"}`` for a page. A
    GitHub repository is read through GitHub's API (:func:`_github`), not as a web page."""
    if repo := github_repo(url):
        return {"text": _github(*repo, get)}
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
