"""WDB API — a thin, faithful FastAPI bridge over :func:`wdb_answer.answer` and the item endpoints.

Public surface:

* :func:`create_app`       — build the FastAPI app (tests inject offline backends).
* :data:`app`              — the served ASGI app (``uvicorn wdb_api.app:app``).
"""

from .app import app, create_app

__all__ = ["app", "create_app"]
