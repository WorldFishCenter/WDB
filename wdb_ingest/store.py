"""Workflow persistence — the ``WorkflowStore`` protocol, on SQLite or MongoDB Atlas.

``MongoWorkflowStore`` (Atlas) is used when ``WDB_MONGODB_URI`` is set; ``SqliteWorkflowStore`` stays
for local dev and tests. Approved *notes* never live here — they go to the knowledge base on sign-off
(design §5); this store holds workflow state only. Each submission's ``history`` (state, time, actor,
note — every entry appended by ``gate.apply``) is the audit log.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Protocol

from pymongo import MongoClient
from pymongo.server_api import ServerApi

from .models import Submission, WorkflowState


class WorkflowStore(Protocol):
    def get(self, sub_id: str) -> Submission | None: ...
    def list_submissions(
        self, *, contributor: str | None = None, states: list[WorkflowState] | None = None
    ) -> list[Submission]: ...
    def upsert(self, submission: Submission) -> None: ...
    def meta_get(self, key: str) -> str | None: ...
    def meta_set(self, key: str, value: str) -> None: ...
    def reset(self) -> None: ...


class SqliteWorkflowStore:
    """File-backed store. Opens a fresh connection per call (threadpool-safe — FastAPI runs the
    sync endpoints across threads). The full Submission is kept as JSON; ``state``/``contributor``
    are mirrored into columns for role-scoped queries and ordering by submission time."""

    def __init__(self, db_path: Path | str) -> None:
        # No disk touch here — importing the app (which constructs the default store) must not create
        # files. The DB is created lazily on first use via _ensure().
        self.db_path = str(db_path)
        self._initialized = False

    def _connect(self) -> sqlite3.Connection:
        self._ensure()
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure(self) -> None:
        if self._initialized:
            return
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialized = True
        self._init()

    def _init(self) -> None:
        with self._connect() as c:
            c.execute(
                """CREATE TABLE IF NOT EXISTS submissions (
                       id TEXT PRIMARY KEY,
                       contributor TEXT NOT NULL,
                       state TEXT NOT NULL,
                       created_at TEXT NOT NULL,
                       data TEXT NOT NULL
                   )"""
            )
            c.execute("""CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)""")

    def get(self, sub_id: str) -> Submission | None:
        with self._connect() as c:
            row = c.execute("SELECT data FROM submissions WHERE id = ?", (sub_id,)).fetchone()
        return Submission.model_validate_json(row["data"]) if row else None

    def list_submissions(
        self, *, contributor: str | None = None, states: list[WorkflowState] | None = None
    ) -> list[Submission]:
        sql = "SELECT data FROM submissions"
        clauses: list[str] = []
        params: list[str] = []
        if contributor is not None:
            clauses.append("contributor = ?")
            params.append(contributor)
        if states:
            clauses.append(f"state IN ({','.join('?' for _ in states)})")
            params.extend(s.value for s in states)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY created_at DESC"
        with self._connect() as c:
            rows = c.execute(sql, params).fetchall()
        return [Submission.model_validate_json(r["data"]) for r in rows]

    def upsert(self, submission: Submission) -> None:
        # created_at = the SUBMITTED timestamp (first history entry) so ordering is stable.
        created_at = submission.history[0].at if submission.history else submission.provenance.captured_at
        data = submission.model_dump_json(by_alias=True)
        with self._connect() as c:
            c.execute(
                """INSERT INTO submissions (id, contributor, state, created_at, data)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET state=excluded.state, data=excluded.data""",
                (submission.id, submission.owner or submission.provenance.contributor, submission.state.value, created_at, data),
            )

    def meta_get(self, key: str) -> str | None:
        with self._connect() as c:
            row = c.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def meta_set(self, key: str, value: str) -> None:
        with self._connect() as c:
            c.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def reset(self) -> None:
        with self._connect() as c:
            c.execute("DELETE FROM submissions")
            c.execute("DELETE FROM meta")


class MongoWorkflowStore:
    """Atlas-backed store: one document per submission (``_id`` = its id) in ``submissions``, one per
    key in ``meta``. ``contributor``/``created_at`` sit beside the submission's fields, as SQLite's
    columns do, for the role-scoped query and the newest-first order. ``prefix`` keeps the tests'
    collections apart from the real ones in the one database the user may write."""

    def __init__(self, uri: str, *, prefix: str = "") -> None:
        # One client per process (thread-safe, pooled). connect=False defers even the SRV lookup to
        # the first query, so importing the app never touches the network.
        client = MongoClient(
            uri, connect=False, server_api=ServerApi("1", strict=True, deprecation_errors=True)
        )
        db = client.get_default_database("wdb")
        self.submissions = db[f"{prefix}submissions"]
        self.meta = db[f"{prefix}meta"]

    def get(self, sub_id: str) -> Submission | None:
        doc = self.submissions.find_one({"_id": sub_id})
        return Submission.model_validate(doc) if doc else None

    def list_submissions(
        self, *, contributor: str | None = None, states: list[WorkflowState] | None = None
    ) -> list[Submission]:
        query: dict = {}
        if contributor is not None:
            query["contributor"] = contributor
        if states:
            query["state"] = {"$in": [s.value for s in states]}
        docs = self.submissions.find(query).sort("created_at", -1)
        return [Submission.model_validate(d) for d in docs]

    def upsert(self, submission: Submission) -> None:
        created_at = submission.history[0].at if submission.history else submission.provenance.captured_at
        doc = submission.model_dump(by_alias=True, mode="json")
        doc |= {
            "_id": submission.id,
            "contributor": submission.owner or submission.provenance.contributor,
            "created_at": created_at,
        }
        self.submissions.replace_one({"_id": submission.id}, doc, upsert=True)

    def meta_get(self, key: str) -> str | None:
        doc = self.meta.find_one({"_id": key})
        return doc["value"] if doc else None

    def meta_set(self, key: str, value: str) -> None:
        self.meta.update_one({"_id": key}, {"$set": {"value": value}}, upsert=True)

    def reset(self) -> None:
        self.submissions.delete_many({})
        self.meta.delete_many({})
