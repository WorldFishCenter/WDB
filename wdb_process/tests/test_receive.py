import json

import pytest

from wdb_process import receive as receive_module
from wdb_process.receive import Unreadable, content_hash, fetch, github_repo, receive, receive_link
from wdb_store import gate
from wdb_store.files import MemoryFiles
from wdb_store.gate import Caller

DATA = b"# Notes\n\nSeaweed farming in a coastal village."
H = content_hash(DATA)


def test_new_file_is_an_item_in_processing(store):
    item, new = receive(store, "ana", name="notes.md", file_hash=H)
    assert new and item.content_hash == H and item.state.value == "processing"
    assert item.file == f"items/{item.id}/notes.md"
    assert store.get_item(item.id) == item


def test_the_same_file_again_returns_the_users_item(store):
    first, _ = receive(store, "ana", name="notes.md", file_hash=H)
    again, new = receive(store, "ana", name="copy.md", file_hash=H)
    assert not new and again.id == first.id


def test_an_organisation_item_is_a_duplicate_for_everyone(store):
    item, _ = receive(store, "ana", name="notes.md", file_hash=H)
    gate.apply(store, item.id, "ready", by=None)
    gate.apply(store, item.id, "share", by=Caller("ana"))
    gate.apply(store, item.id, "approve", by=Caller("admin", admin=True))
    found, new = receive(store, "ben", name="notes.md", file_hash=H)
    assert not new and found.id == item.id


def test_another_users_private_item_is_not_revealed(store):
    mine, _ = receive(store, "ana", name="notes.md", file_hash=H)
    gate.apply(store, mine.id, "ready", by=None)
    theirs, new = receive(store, "ben", name="notes.md", file_hash=H)
    assert new and theirs.id != mine.id and theirs.owner == "ben"


def test_a_text_is_hashed_from_its_words(store):
    item, new = receive(store, "ana", text="An idea: dry the catch on solar racks.")
    assert new and item.content_hash == content_hash(b"An idea: dry the catch on solar racks.")
    _, again = receive(store, "ana", text="An idea: dry the catch on solar racks.")
    assert not again


@pytest.mark.parametrize("kw", [{}, {"name": "a.md"}, {"name": "a.md", "text": "x", "file_hash": H},
                                {"name": "table.parquet", "file_hash": H}])
def test_bad_requests_are_refused(store, kw):
    with pytest.raises(ValueError):
        receive(store, "ana", **kw)


# ---- GitHub repositories (T28) ----

README = """<!-- README.md is generated from README.Rmd. Please edit that file -->
<picture>
  <img src="logo.svg" alt="Peskas" height="48">
</picture>

# Peskas Management Platform

[![R-CMD-check](https://github.com/x/y/badge.svg)](https://github.com/x/y/actions) A website where survey
teams check landing data in Kenya and Mozambique. Live at <https://validation.peskas.org>.



It reads the validated trips of the Peskas Fishery Data API.
"""
REPO = {"full_name": "WorldFishCenter/peskas.management", "private": False,
        "description": "Validation portal", "topics": ["fisheries", "kenya"],
        "homepage": "https://validation.peskas.org"}
DOCS = [{"type": "file", "name": "glossary.md", "path": "docs/glossary.md", "size": 900},
        {"type": "file", "name": "huge.md", "path": "docs/huge.md", "size": 90_000},
        {"type": "file", "name": "build.R", "path": "docs/build.R", "size": 300},
        {"type": "dir", "name": "img", "path": "docs/img", "size": 0}]


def github(routes: dict):
    """A fake GitHub API: path after /repos/ → JSON (dict or list), raw text (str), or an HTTP
    status to answer with. ``seen`` keeps each request's path and headers."""
    def get(url, headers=None):
        path = url.removeprefix("https://api.github.com/repos/")
        get.seen.append((path, headers))
        r = routes.get(path, 404)
        if isinstance(r, int):
            raise Unreadable(f"WDB could not fetch that link: HTTP {r}.", r)
        return "application/json", r.encode() if isinstance(r, str) else json.dumps(r).encode()
    get.seen = []
    return get


def public_repo():
    return github({"WorldFishCenter/peskas.management": REPO,
                   "WorldFishCenter/peskas.management/readme": README,
                   "WorldFishCenter/peskas.management/contents/docs": DOCS,
                   "WorldFishCenter/peskas.management/contents/docs/glossary.md": "# Glossary\n\nBMU: beach management unit."})


@pytest.mark.parametrize("url, repo", [
    ("https://github.com/WorldFishCenter/PondCube", ("WorldFishCenter", "PondCube")),
    ("https://www.github.com/WorldFishCenter/PondCube.git/", ("WorldFishCenter", "PondCube")),
    ("https://github.com/WorldFishCenter/PondCube/blob/main/README.md", None),
    ("https://github.com/WorldFishCenter", None),
    ("https://gitlab.com/WorldFishCenter/PondCube", None),
])
def test_a_link_is_a_github_repository_only_at_its_front_page(url, repo):
    assert github_repo(url) == repo


def test_a_public_repository_is_read_for_what_it_is_for_never_its_code(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    get = public_repo()
    text = fetch("https://github.com/WorldFishCenter/peskas.management", get)["text"]
    assert text == (
        "WorldFishCenter/peskas.management\nValidation portal\nTopics: fisheries, kenya\n"
        "Website: https://validation.peskas.org\n\n"
        "# Peskas Management Platform\n\n"
        " A website where survey\nteams check landing data in Kenya and Mozambique. "
        "Live at <https://validation.peskas.org>.\n\n"
        "It reads the validated trips of the Peskas Fishery Data API.\n\n"
        "docs/glossary.md\n\n# Glossary\n\nBMU: beach management unit.")
    # Metadata, README and the docs/ listing, then only the small Markdown file: no code, no token.
    assert [p.removeprefix("WorldFishCenter/peskas.management") for p, _ in get.seen] == [
        "", "/readme", "/contents/docs", "/contents/docs/glossary.md"]
    assert all("Authorization" not in h for _, h in get.seen)


def test_a_private_repository_needs_the_token_and_says_so_without_it(monkeypatch):
    private = {"WorldFishCenter/secret": {**REPO, "full_name": "WorldFishCenter/secret", "private": True},
               "WorldFishCenter/secret/readme": "# Secret\n\nCatch forecasts for Timor-Leste."}
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(Unreadable, match="private and WDB has no GitHub token"):
        fetch("https://github.com/WorldFishCenter/secret", github({}))

    monkeypatch.setenv("GITHUB_TOKEN", "t0ken")
    get = github(private)
    assert "Catch forecasts for Timor-Leste." in fetch("https://github.com/WorldFishCenter/secret", get)["text"]
    assert all(h["Authorization"] == "Bearer t0ken" for _, h in get.seen)
    with pytest.raises(Unreadable, match="the token WDB uses cannot see it"):
        fetch("https://github.com/WorldFishCenter/other", github({}))


def test_github_refusing_or_a_repository_with_nothing_to_read_fails_honestly(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(Unreadable, match="rate limit"):
        fetch("https://github.com/WorldFishCenter/PondCube", github({"WorldFishCenter/PondCube": 403}))
    bare = github({"WorldFishCenter/empty": {**REPO, "full_name": "WorldFishCenter/empty", "description": None}})
    with pytest.raises(Unreadable, match="no description or README"):
        fetch("https://github.com/WorldFishCenter/empty", bare)


def test_the_same_repository_by_another_link_is_a_duplicate_by_content(store, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    files = MemoryFiles()
    item, new = receive_link(store, files, "ana", "https://github.com/WorldFishCenter/peskas.management",
                             get=public_repo())
    assert new and item.text.startswith("WorldFishCenter/peskas.management\n")
    again, new = receive_link(store, files, "ana", "https://www.github.com/WorldFishCenter/peskas.management.git",
                              get=public_repo())
    assert (again.id, new) == (item.id, False)


def test_a_token_is_never_carried_across_a_redirect(monkeypatch):
    sent = []

    class Opener:
        def open(self, req, timeout):
            sent.append(req)
            raise receive_module.urllib.error.URLError("offline")

    monkeypatch.setattr(receive_module, "_public", lambda url: None)
    monkeypatch.setattr(receive_module.urllib.request, "build_opener", lambda *a: Opener())
    with pytest.raises(Unreadable):
        receive_module._get("https://api.github.com/repos/a/b", {"Authorization": "Bearer t", "Accept": "x"})
    assert sent[0].unredirected_hdrs == {"Authorization": "Bearer t"}
    assert sent[0].headers["Accept"] == "x"


def test_a_failed_request_never_shows_the_token_and_a_pasted_line_end_is_trimmed(monkeypatch):
    sent = []

    class Opener:
        def open(self, req, timeout):
            sent.append(req.unredirected_hdrs["Authorization"])
            raise ValueError(f"Invalid header value {req.unredirected_hdrs['Authorization']!r}")

    monkeypatch.setattr(receive_module, "_public", lambda url: None)
    monkeypatch.setattr(receive_module.urllib.request, "build_opener", lambda *a: Opener())
    monkeypatch.setenv("GITHUB_TOKEN", "t0ken\n")
    with pytest.raises(Unreadable) as e:
        fetch("https://github.com/WorldFishCenter/secret")
    assert "t0ken" not in str(e.value) and sent == ["Bearer t0ken"]
