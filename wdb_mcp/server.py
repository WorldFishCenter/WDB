"""WDB's read tools for Claude: the evidence WDB's answering reads, with no model call.

Claude answers; these tools hand it what the knowledge base holds, through the engines and gates
WDB's own answering uses (:mod:`wdb_answer`), so WDB spends no Anthropic credit on it. Every read is
in the caller's scope (:func:`wdb_store.scope.scope_filter`), and the caller is the verified token's
Clerk id, never an argument. Ideas, proposals among them, are never evidence: no link or dataset tool
returns one, and a search gives their passages in a list of their own, marked not checked.
A gate's refusal comes back as ``status: "refused"`` with its code, and nothing in its place.
"""

import io
import json
import logging
import threading
import time
import zipfile
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, Literal, NotRequired, TypedDict
from urllib.parse import urlparse

from mcp.extensions.skills.server import Skills
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from wdb_answer import Backends, connections, idea, numbers, passages
from wdb_answer.cite import label, source_name
from wdb_answer.route import match
from wdb_api.catalog import Browse, browse_library
from wdb_contract import RouterAnswer, UnansweredCode, __version__, to_wire
from wdb_store.gate import Caller
from wdb_store.models import Item, ItemType, Link, Passage, Scope
from wdb_store.page import item_page, public_thing

from .auth import ClerkVerifier

SITE = "https://wdb.worldfish.digital"
WEB = f"{SITE}/items/"
SKILLS = {name: Path(__file__).parent / name for name in ("wdb-brain", "wdb-proposal")}  # served to Claude, and zipped
PLUGIN = "wdb"  # both skills in one upload, for Claude's Free plan
MAX_CHARS = 100_000  # Claude takes a tool result of up to ~150,000 characters
IDEAS_PAGE = 10  # ideas beside a draft per call; the rest by ideas_offset
SCOPES = ["openid", "offline_access"]  # what Claude asks Clerk for: the sign-in, and a refresh token
VOYAGE_CALLS, VOYAGE_WINDOW = 60, 600  # searches per reader per 10 minutes: stops a runaway loop, not a long session
log = logging.getLogger("wdb_mcp")
READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

INSTRUCTIONS = """WDB is WorldFish's shared knowledge base: reports, papers, datasets, notes and ideas, and the links between the projects, places, species, people and organisations they name.
Each result names the item it comes from (title, as_of date, url on wdb.worldfish.digital).
A search the knowledge base cannot ground comes back refused, with its reason and no passages.
A link with basis "inferred" was concluded from its item, not stated in it.
An item of kind "idea" is someone's proposal, not evidence.
A search's "proposals" are what ideas and proposals say: proposed or claimed, not checked."""

ScopeArg = Annotated[Scope, Field(description='"org": approved organisation material; "mine": the '
                                              'caller\'s own; "both": either')]


class Entity(BaseModel):
    """A specific thing a question names."""
    as_written: str = Field(description="The name exactly as the question writes it")
    english: str = Field("", description='Its usual English or scientific name ("tilápia" gives "tilapia")')
    code: str = Field("", description='Its standard code if it has one: "iso3166:MZ", "asfis:TLP", "doi:10.…"')


class Source(TypedDict):
    """The item a fact comes from: cite it by title and as_of, and link the reader to url."""
    item_id: str
    title: str
    source_file: str
    as_of: str
    url: str


class Outcome(TypedDict):
    status: Literal["answered", "refused"]
    code: NotRequired[str]    # why it was refused (wdb_contract.UnansweredCode)
    reason: NotRequired[str]
    notice: NotRequired[str]


class Found(TypedDict):
    id: str
    name: str
    category: str
    aliases: list[str]
    codes: list[str]
    description: str
    visibility: str


class Resolved(TypedDict):
    matched_things: list[Found]
    missing_entities: list[str]


class Edge(Source):
    subject: str
    subject_id: str
    relation: str
    object: str
    object_id: str
    basis: Literal["extracted", "inferred", "curated"]
    quote: str
    note: NotRequired[str]    # a curated link's why, who added it and when


class Connections(Outcome):
    connected: NotRequired[bool]
    verified_negative: NotRequired[bool]
    edges: NotRequired[list[Edge]]
    unknown_ids: NotRequired[list[str]]


class Hit(Source):
    text: str
    location: str
    score: float


class Proposed(Hit):
    authors: list[str]
    date: str
    mark: Literal["proposed or claimed, not checked"]


class Passages(Outcome):
    passages: NotRequired[list[Hit]]
    proposals: list[Proposed]  # from ideas and proposals, apart: never evidence


class Dataset(Source):
    summary: str
    grain: str                # what one row records
    columns: list[dict[str, Any]]


class Datasets(TypedDict):
    datasets: list[Dataset]
    notice: NotRequired[str]


class Rows(Source, Outcome):
    sql: NotRequired[str]
    rows: NotRequired[list[dict[str, Any]]]
    row_count: NotRequired[int]
    grain: NotRequired[str]
    assumptions: NotRequired[list[str]]
    chart: NotRequired[dict[str, Any] | None]


class DraftContext(TypedDict):
    named_things: list[Found]           # the things the draft names, as WDB knows them
    near_things: list[Found]            # the things it is about by meaning without naming them
    sections: dict[str, dict[str, Any]]  # datasets, people, initiatives, gaps: each in WDB's answer form
    ideas: list[dict[str, Any]]         # one page of ideas about the same things, the caller's own too: never evidence
    ideas_total: int                    # how many ideas there are in all
    notice: NotRequired[str]


class Listed(Source):
    kind: str
    type: str
    summary: str
    places: list[str]
    connections: int
    added_by: str
    added: str
    visibility: str


class Library(TypedDict):
    total: int
    items: list[Listed]
    facets: dict[str, list[dict[str, Any]]]   # what each filter can take, with how many items
    notice: NotRequired[str]


class ItemPage(Source):
    kind: str
    type: str
    state: str
    visibility: str
    summary: str
    authors: list[str]
    date: str
    language: str
    link: str                 # the web page or repository it was read from
    grain: str
    columns: list[dict[str, Any]]
    links: list[dict[str, Any]]
    versions: list[dict[str, str]]
    text: NotRequired[str]    # an idea's or proposal's, to build on: never evidence
    notice: NotRequired[str]


def token_user() -> str:
    """The signed-in person's Clerk user id, from the access token the transport verified."""
    token = get_access_token()
    if token is None or not token.subject:
        raise ToolError("Sign in to WDB first.")
    return token.subject


def _source(item: Item) -> dict:
    return {"item_id": item.id, "title": label(item), "source_file": source_name(item),
            "as_of": item.as_of, "url": WEB + item.id}


def _hit(p: Passage, score: float, item: Item) -> dict:
    return {"text": p.text, "location": passages.location(p), "score": round(score, 3)} | _source(item)


def _text(files, item: Item) -> str:
    """An idea's text as written in the app, else as read from its file or page, each block under its place."""
    if item.text is not None:
        return item.text
    if not files.exists(item.id, "text.json"):
        return ""  # not read yet
    blocks = json.loads(files.read(item.id, "text.json"))
    where = lambda b: ", ".join(f"{k} {v}" for k, v in b["location"].items())  # noqa: E731
    return "\n\n".join(f"[{where(b)}]\n{b['text']}" if b["location"] else b["text"] for b in blocks)


def _support(lk: Link) -> dict:
    """What states a link: its item's words, or a curated link's note with who added it and when."""
    return {"quote": lk.quote} | ({"note": connections.said(lk)} if lk.basis == "curated" else {})


def _section(s: RouterAnswer) -> dict:
    """A section in WDB's answer form (:mod:`wdb_contract.wire`), each citation with its item's url;
    the map's associations, which repeat the citations, left out."""
    out = {k: v for k, v in to_wire(s).items()
           if k not in ("associations", "figures", "routes", "modes_fired", "modes_grounded")}
    for claim in out["claims"]:
        for c in claim["citations"]:
            c["url"] = WEB + c["item"]
    return out


def timed(b: Backends):
    """Middleware: a line when a tool call starts and one when it ends, with how long it took, how it
    ended (ok, error, or WDB's code: refused, not connected, empty) and the Voyage tokens it spent: a
    call that hangs shows as a start with no end. Never its arguments or its result: they may be a
    reader's private words."""
    def voyage_tokens() -> int:
        # ponytail: the backends' running totals, so calls overlapping on one instance count each other's tokens
        return sum(getattr(x, "tokens", 0) for x in (b.embedder, b.reranker))

    async def middleware(ctx, call_next):
        if ctx.method != "tools/call":
            return await call_next(ctx)
        tool, start, outcome, before = (ctx.params or {}).get("name", "?"), time.monotonic(), "cancelled", voyage_tokens()
        log.info("tool=%s started", tool)
        try:
            result = await call_next(ctx)
            wire = result if isinstance(result, dict) else result.model_dump(by_alias=True)
            outcome = "error" if wire.get("isError") else (wire.get("structuredContent") or {}).get("code") or "ok"
            return result
        except BaseException as e:
            outcome = type(e).__name__
            raise
        finally:
            log.info("tool=%s outcome=%s ms=%d voyage_tokens=%d", tool, outcome, (time.monotonic() - start) * 1000,
                     voyage_tokens() - before)
    return middleware


def skill_zip(*folders: Path, plugin: str = "") -> bytes:
    """Skills as Claude uploads them: one skill's folder, zipped; or, named ``plugin``, several as one
    plugin (its manifest, then each skill under ``skills/``), so they are uploaded at once."""
    out = io.BytesIO()
    under = f"{plugin}/skills/" if plugin else ""
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if plugin:
            z.writestr(f"{plugin}/.claude-plugin/plugin.json", json.dumps({
                "name": plugin, "displayName": "WDB", "version": __version__, "author": {"name": "WorldFish"},
                "description": "WDB's rules for Claude: answers from WorldFish's shared knowledge base, and "
                               "ideas and proposals developed with it. Works with the WDB connector."}, indent=2))
        for folder in folders:
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    z.write(f, under + f.relative_to(folder.parent).as_posix())
    return out.getvalue()


def _refused(code: UnansweredCode, reason: str, **more) -> dict:
    return {"status": "refused", "code": code.value, "reason": reason} | more


def build(b: Backends, verifier: ClerkVerifier | None = None, caller: Callable[[], str] = token_user) -> MCPServer:
    """The connector over ``b``. With ``verifier`` every HTTP request needs a Clerk access token for
    ``verifier.audience``, and the server publishes its protected-resource metadata (RFC 9728).
    ``caller`` names the reader; tests pass one."""
    auth = None if verifier is None else AuthSettings(
        issuer_url=verifier.issuer, resource_server_url=verifier.audience, scopes_supported=SCOPES,
        validate_token_resource=False)  # the verifier checks the audience itself
    mcp = MCPServer("wdb", title="WDB", version=__version__, instructions=INSTRUCTIONS,
                    website_url=SITE, token_verifier=verifier, auth=auth,
                    middleware=[timed(b)], extensions=[Skills(*SKILLS.values())])  # Claude loads the skills from here
    recent: defaultdict[str, deque[float]] = defaultdict(deque)
    lock = threading.Lock()

    def voyage_caller() -> str:
        """The reader, with this call counted against their search budget; a call past it is an error."""
        # ponytail: in memory per instance, so each wdb-mcp instance allows the budget; a shared counter if that matters
        user, now = caller(), time.monotonic()
        with lock:
            calls = recent[user]
            while calls and now - calls[0] > VOYAGE_WINDOW:
                calls.popleft()
            if len(calls) >= VOYAGE_CALLS:
                raise ToolError(f"Too many searches: WDB answers {VOYAGE_CALLS} every {VOYAGE_WINDOW // 60} "
                                "minutes for each reader.")
            calls.append(now)
        return user

    @mcp.custom_route("/{name}.zip", methods=["GET"])
    async def skill(request: Request) -> Response:
        """The skills for the web app's download links, one each or all as one plugin: public, as the
        repository is, and always the ones these tools are described in."""
        name = request.path_params["name"]
        if name == PLUGIN:
            body = skill_zip(*SKILLS.values(), plugin=PLUGIN)
        elif name in SKILLS:
            body = skill_zip(SKILLS[name])
        else:
            return Response(status_code=404)
        return Response(body, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}.zip"'})

    @mcp.tool(title="Find things by name", annotations=READ)
    def wdb_resolve_entities(entities: list[Entity], scope: ScopeArg = "both") -> Resolved:
        """The things in the knowledge base (projects, places, species, people, organisations,
        publications, datasets) that the given names refer to, matched by name, alias or standard code,
        else by meaning. missing_entities lists the names it holds nothing for. The ids feed
        wdb_query_connections."""
        routed = match(b.store, voyage_caller(), scope, [e.model_dump() for e in entities], b.embedder, b.reranker)
        return {"matched_things": [public_thing(t) for t in routed.things],
                "missing_entities": [e["as_written"] for e in routed.missing]}

    @mcp.tool(title="Links around things", annotations=READ)
    def wdb_query_connections(
            thing_ids: Annotated[list[str], Field(min_length=1, description="Thing ids from wdb_resolve_entities")],
            scope: ScopeArg = "both") -> Connections:
        """The links the knowledge base records around one thing, or between several (directly, or
        through one thing or item between them), each thing read with its parts (the projects
        "part of" it, at any depth), "part of" and stated links first, at most 150. Each link names the
        item that states it and its basis: extracted (stated in the item), curated (added by a person,
        with their note) or inferred (concluded, not stated). Between several things with no such path,
        verified_negative is true: the knowledge base records no connection between them. connected is
        true when a link joins them directly; when they meet only through other things, the notice
        names those and connected is left out."""
        ev = connections.evidence(b.store, caller(), scope, thing_ids)
        g, anchors, unknown, links = ev.graph, ev.anchors, ev.unknown, ev.links
        if ev.refused:
            code, reason = ev.refused
            if code is not UnansweredCode.NOT_CONNECTED:
                return _refused(code, reason, unknown_ids=unknown)
            return {"status": "answered", "code": code.value, "connected": False, "verified_negative": True,
                    "edges": [], "unknown_ids": unknown, "reason": reason}
        names = " and ".join(g.names[a] for a in anchors)
        several = len(anchors) > 1
        notes = []
        if n := sum(not connections.stated(lk) for lk in links):
            notes.append(f"{n} of {len(links)} links are inferred: concluded from their item, not stated in it.")
        if several and not ev.direct:
            notes.append(f"No link joins {names} directly; they meet only through {connections.through(ev.via)}. "
                         "A shared place, organisation or topic is not by itself a working relationship.")
        if len(links) == connections.MAX_EDGES:
            notes.append(f"Cut at {connections.MAX_EDGES} links, stated ones first.")
        edges = [{"subject": g.names[lk.subject], "subject_id": lk.subject, "relation": lk.relation,
                  "object": g.names[lk.object], "object_id": lk.object, "basis": lk.basis}
                 | _support(lk) | _source(g.items[lk.item]) for lk in links]
        # Meeting through a third thing is no verdict on a relationship: Mode A leaves that to its reasoner.
        verdict = {"verified_negative": False} | ({"connected": True} if ev.direct else {}) if several else {}
        return ({"status": "answered", "edges": edges, "unknown_ids": unknown} | verdict
                | ({"notice": " ".join(notes)} if notes else {}))

    @mcp.tool(title="Search the documents", annotations=READ)
    def wdb_search_passages(
            question: str,
            entities: Annotated[list[Entity], Field(description="Every specific thing the question names")] = [],
            scope: ScopeArg = "both") -> Passages:
        """Passages from the knowledge base's documents that answer the question, by keyword and
        meaning, reranked, best first, at most 8, verbatim with their location. Refused, with no
        passages, when nothing matched (NO_PASSAGE), the best passage scores below WDB's floor
        (THIN_RETRIEVAL), or no passage covers a thing the question names (NO_COVERAGE): that check
        needs the entities. Apart, with or without a refusal, proposals: the best passages from ideas
        and proposals, at most 8, each above the same floor: what they plan or claim, not checked,
        never evidence."""
        user = voyage_caller()
        routed = match(b.store, user, scope, [e.model_dump() for e in entities], b.embedder, b.reranker)
        ev = passages.evidence(b.store, user, scope, question, routed.things, routed.missing,
                               b.embedder, b.reranker)
        hits, found = passages.search(b.store, user, scope, question, b.embedder, b.reranker,
                                      k=passages.TOP_K, ideas=True)
        proposed = {"proposals": [
            _hit(p, s, found[p.item]) | {"authors": found[p.item].authors, "date": found[p.item].date or "",
                                         "mark": "proposed or claimed, not checked"}
            for p, s in hits if s >= passages.FLOOR]}
        if ev.refused:
            return _refused(*ev.refused) | proposed
        return {"status": "answered", "passages": [_hit(p, s, ev.items[p.item]) for p, s in ev.hits]} | proposed

    @mcp.tool(title="List the datasets", annotations=READ)
    def wdb_list_datasets(scope: ScopeArg = "both") -> Datasets:
        """The datasets wdb_query_dataset can query: what one row records (grain), and each column's
        type, meaning and values (domain)."""
        found = sorted((d for d in b.store.items(caller(), scope, kind="dataset") if d.table), key=lambda d: d.id)
        out = [_source(d) | {"summary": d.summary, "grain": d.grain or "", "columns": d.table} for d in found]
        if len(json.dumps(out, ensure_ascii=False)) <= MAX_CHARS:
            return {"datasets": out}
        bare = [d | {"columns": [{k: c.get(k) for k in ("name", "type", "meaning")} for c in d["columns"]]}
                for d in out]
        return {"datasets": bare, "notice": "Too many datasets to list each column's values here; "
                                            "wdb_get_item gives one dataset's columns in full."}

    @mcp.tool(title="Query a dataset", annotations=READ)
    def wdb_query_dataset(
            item_id: Annotated[str, Field(description="A dataset's item_id from wdb_list_datasets")],
            sql: Annotated[str, Field(description="One DuckDB SELECT (WITH allowed) over the table t, which "
                                                  "holds the dataset")],
            assumptions: Annotated[list[str], Field(description="Every assumption the query makes: a "
                                                                "denominator, a filter, a unit")] = []) -> Rows:
        """The rows of one SELECT over one dataset, run with file access off and settings locked. More
        than 50 rows is an error, never a cut result. The result carries the SQL, the dataset's grain
        and the assumptions given, and a chart spec when the rows' shape suits one. A query that fails
        returns its error, coded EXECUTION_FAILED; no matching rows is refused (EMPTY_RESULT), with no
        rows."""
        found = [d for d in b.store.items(caller(), "both", item_id=item_id, kind="dataset") if d.table]
        if not found:
            raise ToolError("No dataset with that id that you may read: wdb_list_datasets lists them.")
        d = found[0]
        try:
            rows = numbers.run(numbers.read_parquet(b.files, d), sql)
        except numbers.QueryError as e:
            raise ToolError(f"{UnansweredCode.EXECUTION_FAILED.value}: the query failed: {e}") from None
        if numbers.empty(rows):
            return _source(d) | _refused(UnansweredCode.EMPTY_RESULT, f"no rows in {d.title} match the query")
        figure = numbers.chart(rows, sql)
        return _source(d) | {"status": "answered", "sql": sql.strip(), "rows": rows, "row_count": len(rows),
                             "grain": d.grain or "", "assumptions": assumptions,
                             "chart": figure.spec if figure else None}

    @mcp.tool(title="Open an item", annotations=READ)
    def wdb_get_item(item_id: str) -> ItemPage:
        """One item the caller may open: its description, type, dates, a dataset's columns, the links
        found in it with their quotes (at most 150), when each earlier version was read, and an idea's
        or proposal's text, to build on, cut to fit and saying so: what it says is not checked."""
        # ponytail: an admin opens items here as a member does; admin reads come with the curator tools
        try:
            page = item_page(b.store, Caller(caller()), item_id)
        except LookupError:
            raise ToolError("No such item.") from None  # never says that a private item exists
        item, links, things = page.item, page.links, page.things
        names = {t.id: t.name for t in things} | {item.id: label(item)}
        out = _source(item) | {
            "kind": item.kind or "", "type": item.type or "", "state": item.state.value,
            "visibility": item.visibility, "summary": item.summary, "authors": item.authors,
            "date": item.date or "", "language": item.language or "", "link": item.url or "",
            "grain": item.grain or "", "columns": item.table or [],
            "links": [{"subject": names.get(lk.subject, lk.subject), "relation": lk.relation,
                       "object": names.get(lk.object, lk.object), "basis": lk.basis} | _support(lk)
                      for lk in links[:connections.MAX_EDGES]],
            "versions": [{"received": v.received, "replaced": v.replaced} for v in item.versions]}
        notes = [f"Showing {connections.MAX_EDGES} of its {len(links)} links."] if len(links) > connections.MAX_EDGES else []
        if item.kind == "idea":
            text = _text(b.files, item)
            room = max(0, MAX_CHARS - len(json.dumps(out, ensure_ascii=False)))
            out["text"] = text[:room]
            notes.append(f"This is {'a proposal' if item.type == 'proposal' else 'an idea'}: what it says is "
                         "proposed or claimed, not checked, and not evidence.")
            if len(text) > room:
                notes.append(f"Its text is long: showing the first {room:,} of its {len(text):,} characters.")
        return out | ({"notice": " ".join(notes)} if notes else {})

    @mcp.tool(title="What WDB holds on a draft", annotations=READ)
    def wdb_check_draft_context(
            text: Annotated[str, Field(min_length=1, max_length=200_000,
                                       description="The draft, or the parts of it that say what it is about")],
            entities: Annotated[list[Entity], Field(description="Every specific thing the draft names")] = [],
            exclude_item_id: Annotated[str, Field(description="The draft's own item id, when it is in WDB, "
                                                              "so it is not evidence about itself")] = "",
            ideas_offset: Annotated[int, Field(ge=0, description="Where the page of ideas starts: 0, then the "
                                                                 "offset the notice gives")] = 0) -> DraftContext:
        """What WDB holds around a draft (a proposal, concept note, plan or paper), read from the links
        with no model: the datasets that cover its places and species, the people and partners linked
        to what it names, other initiatives one or two links away, and what WDB lacks on it. Each
        section is in WDB's answer form: claims with the links that cite them, or what it could not
        answer and why. Ideas and proposals about the same things, the caller's own too (marked own),
        come apart, as ideas with who had them, never evidence: the best ranked first, a page at a time
        with their total."""
        user = voyage_caller()
        routed = match(b.store, user, idea.SCOPE, [e.model_dump() for e in entities], b.embedder, b.reranker)
        near = idea.by_meaning(b.store, user, text, b.embedder, b.reranker)
        g = connections.load(b.store, user, idea.SCOPE, frozenset({exclude_item_id}) - {""})
        section_key = {q: k for k, q in idea.QUESTIONS.items()}
        named = {t.id for t in routed.things}
        about = list({t.id: t for t in [*routed.things, *near]}.values())
        ranked = idea.related_ideas(b.store, user, about, graph=g)
        found = [asdict(i) | {"shares": list(i.shares), "url": WEB + i.item}
                 for i in ranked[ideas_offset:ideas_offset + IDEAS_PAGE]]
        end = ideas_offset + len(found)
        more = (f" Showing {ideas_offset + 1}-{end} of {len(ranked)}: call again with the same draft and "
                f"ideas_offset={end} for the next." if found and end < len(ranked) else "")
        return ({"named_things": [public_thing(t) for t in routed.things],
                 "near_things": [public_thing(t) for t in near if t.id not in named],
                 "sections": {section_key[s.question]: _section(s) for s in idea.link_sections(
                     b.store, user, routed.things, routed.missing, near, graph=g)},
                 "ideas": found, "ideas_total": len(ranked)}
                | ({"notice": "The ideas are proposals on the same things, not evidence." + more} if found else {}))

    @mcp.tool(title="Browse the Library", annotations=READ)
    def wdb_browse_library(
            q: Annotated[str, Field(description="Words that must all be in an item's title, summary or the "
                                                "things it names")] = "",
            type: Annotated[ItemType | None, Field(description="Only items of this type")] = None,
            place: Annotated[str, Field(description="Only items naming this place: its thing id")] = "",
            owner: Annotated[str, Field(description="Only items this person added: an id from facets.owners")] = "",
            since: Annotated[Literal["any", "week", "month", "older"],
                             Field(description="Added in the last week or month, or before (older)")] = "any",
            sort: Literal["newest", "oldest", "connected"] = "newest",
            offset: Annotated[int, Field(ge=0)] = 0,
            limit: Annotated[int, Field(ge=1, le=50)] = 25) -> Library:
        """The items the caller may read, as WDB's Library lists them: one page, the total that match,
        and what each filter can take. Ideas are listed too, by kind: someone's proposal, never
        evidence."""
        page = browse_library(b.store, Caller(caller()), Browse(
            q=q, type=type, place=place, owner=owner, since=since, sort=sort, offset=offset, limit=limit))
        n = sum(e.item.kind == "idea" for e in page.entries)
        return {"total": page.total, "facets": page.facets, "items": [
            _source(e.item) | {"kind": e.item.kind or "", "type": e.item.type or "", "summary": e.item.summary,
                               "places": e.places, "connections": e.connections, "added_by": e.item.owner_name,
                               "added": e.item.history[0].at[:10] if e.item.history else "",
                               "visibility": e.item.visibility}
            for e in page.entries]} | ({"notice": f"Ideas on this page: {n}. An idea is someone's proposal, "
                                                  "not evidence."} if n else {})

    return mcp


def http_app(b: Backends, url: str, issuer: str, jwks_url: str | None = None) -> Starlette:
    """The connector served at ``url``, the connector URL exactly as Claude is given it: the tokens'
    audience, the metadata's ``resource``, the only Host accepted and the route served. Stateless with
    JSON responses, so any Cloud Run instance serves any request and the service scales to zero."""
    where = urlparse(url)
    app = build(b, ClerkVerifier(issuer, url, jwks_url)).streamable_http_app(
        streamable_http_path=where.path, stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=[where.netloc]))
    # RFC 9728 puts the metadata under the URL's path; a client that looks for it at the root finds it there too.
    meta = next(r for r in app.routes if getattr(r, "path", "").startswith("/.well-known/oauth-protected-resource"))
    app.router.routes.append(Route("/.well-known/oauth-protected-resource", meta.endpoint, methods=["GET", "OPTIONS"]))
    return app
