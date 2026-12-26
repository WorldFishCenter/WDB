"""The connector's service: Cloud Run ``wdb-mcp``, the API's image with its own entrypoint
(``uvicorn wdb_mcp.app:app``), so ``wdb-api`` is never changed or redeployed for it.

Environment: ``WDB_MCP_URL``, the connector URL exactly as Claude is given it (``…/mcp``);
``CLERK_ISSUER``, Clerk's Frontend API (``https://clerk.wdb.worldfish.digital``); ``WDB_MONGODB_URI``
and ``VOYAGE_API_KEY`` as the API has them. No ``ANTHROPIC_API_KEY``: the connector calls no model.
"""

import os

from wdb_answer import Backends
from wdb_process.embed import VoyageEmbedder, VoyageReranker
from wdb_store.files import GcsFiles
from wdb_store.store import MongoStore

from .server import http_app

# No Claude: a tool that tried to call one would fail rather than spend.
backends = Backends(MongoStore(os.environ["WDB_MONGODB_URI"]), GcsFiles(), None, VoyageEmbedder(), VoyageReranker())
app = http_app(backends, os.environ["WDB_MCP_URL"], os.environ["CLERK_ISSUER"])
