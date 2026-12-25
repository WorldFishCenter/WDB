"""Composition root for the HTTP adapter: builds and caches the Atlas store, GCS files, Cloud Tasks
queue, and live/replay model backends lazily per FastAPI application state."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request

from wdb_answer import Backends
from wdb_store.store import Store


LIVE = ("WDB_MONGODB_URI", "VOYAGE_API_KEY", "WDB_KEY_SECRET")


def live_env() -> bool:
    """True when Atlas, Voyage and the secret that seals people's Claude keys are all configured."""
    return all(os.environ.get(k) for k in LIVE)


def not_set_up(*names: str) -> HTTPException:
    """A 503 for a deployment missing settings: their names go to the log, never to the person."""
    logging.getLogger("wdb_api").error("WDB is missing %s", ", ".join(names))
    return HTTPException(503, "WDB is not fully set up yet. Tell an admin.")


def cloud_tasks(queue: str, url: str, account: str) -> Callable[..., None]:
    """One Cloud Task per item: POST ``{url}/tasks/{task}/{id}`` (process, or refresh) with an
    identity token for ``account``; Cloud Tasks retries what fails."""
    from google.cloud import tasks_v2

    client = tasks_v2.CloudTasksClient()

    def enqueue(item_id: str, task: str = "process") -> None:
        client.create_task(parent=queue, task={
            "http_request": {"http_method": tasks_v2.HttpMethod.POST,
                             "url": f"{url}/tasks/{task}/{item_id}",
                             "oidc_token": {"service_account_email": account, "audience": url}},
            "dispatch_deadline": {"seconds": 900}})  # Cloud Run's request timeout
    return enqueue


def backends_from_env(cost_log, store: Store | None = None, files: Any = None) -> Backends | None:
    """Atlas from ``WDB_MONGODB_URI`` and GCS. Live models when ``VOYAGE_API_KEY`` and
    ``WDB_KEY_SECRET`` are set: Claude then runs on each person's own key (:mod:`wdb_api.claude_key`),
    each Claude/Voyage call counted in ``cost_log``; else offline Replay adapters. None without Atlas."""
    uri = os.environ.get("WDB_MONGODB_URI")
    if not uri:
        return None
    from wdb_store.files import GcsFiles
    from wdb_store.store import MongoStore

    store = store or MongoStore(uri)
    files = files or GcsFiles()
    if os.environ.get("VOYAGE_API_KEY") and os.environ.get("WDB_KEY_SECRET"):
        import anthropic

        from cost_sim.tracker import TrackingClient
        from wdb_process.claude import LiveClaude
        from wdb_process.embed import VoyageEmbedder, VoyageReranker

        http = anthropic.DefaultHttpxClient()  # one connection pool, whoever's key a call carries

        def claude_for(key: str) -> LiveClaude:
            real = anthropic.Anthropic(api_key=key, http_client=http)
            return LiveClaude(store, lambda job: TrackingClient(real, cost_log, job))

        b = Backends(store, files, None, VoyageEmbedder(cost_log=cost_log), VoyageReranker(cost_log=cost_log),
                     claude_for=claude_for)
    else:
        from wdb_process.claude import ReplayClaude
        from wdb_process.embed import ReplayEmbedder, ReplayReranker

        b = Backends(store, files, ReplayClaude(store=store), ReplayEmbedder({}), ReplayReranker({}))
    if queue := os.environ.get("WDB_TASKS_QUEUE"):
        b.queue = cloud_tasks(queue, os.environ["WDB_TASKS_URL"], os.environ["WDB_TASKS_SA"])
    return b


def backends(request: Request) -> Backends:
    """WDB's one setup, built on first use (tests inject theirs at startup)."""
    state = request.app.state
    if state.backends is None:
        state.backends = backends_from_env(state.cost_log, getattr(state, "store", None),
                                           getattr(state, "files", None))
    if state.backends is None:
        raise not_set_up("WDB_MONGODB_URI")
    return state.backends


def store(request: Request) -> Store:
    """The store alone, for a request that only reads or moves items: a cold start builds no model
    client for it (:func:`backends` builds them on the first request that needs one)."""
    state = request.app.state
    if state.backends is not None:
        return state.backends.store
    if getattr(state, "store", None) is None:
        if not (uri := os.environ.get("WDB_MONGODB_URI")):
            raise not_set_up("WDB_MONGODB_URI")
        from wdb_store.store import MongoStore

        state.store = MongoStore(uri)
    return state.store


def files(request: Request):
    """The originals alone, as :func:`store` the store."""
    state = request.app.state
    if state.backends is not None:
        return state.backends.files
    if getattr(state, "files", None) is None:
        from wdb_store.files import GcsFiles

        state.files = GcsFiles()
    return state.files


BackendsDep = Annotated[Backends, Depends(backends)]
StoreDep = Annotated[Store, Depends(store)]
FilesDep = Annotated[Any, Depends(files)]
