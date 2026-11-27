"""WDB read API — a thin, faithful FastAPI bridge over :func:`wdb_router.answer`
and read-only :class:`~wdb_paths.KnowledgeBase` graph/source reads.

Public surface:

* :func:`create_app`       — build the FastAPI app (tests inject offline backends / KB).
* :func:`serialize_answer` — ``RouterAnswer`` → JSON-native dict (the UI's contract).
* :data:`app`              — the served ASGI app (``uvicorn wdb_api.app:app``).
"""

from .app import app, create_app
from .serialize import serialize_answer

__all__ = ["app", "create_app", "serialize_answer"]
