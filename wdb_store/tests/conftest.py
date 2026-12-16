import os
import uuid

import pytest

from wdb_store.store import MemoryStore, MongoStore


@pytest.fixture(params=["memory", pytest.param("atlas_local", marks=pytest.mark.integration)])
def store(request):
    """Every store test runs in memory, and on Atlas Local when ``WDB_ATLAS_LOCAL_URI`` is set."""
    if request.param == "memory":
        yield MemoryStore()
        return
    uri = os.environ.get("WDB_ATLAS_LOCAL_URI")
    if not uri:
        pytest.skip("WDB_ATLAS_LOCAL_URI not set")
    s = MongoStore(uri, prefix=f"test_{uuid.uuid4().hex[:8]}_")
    s.ensure_indexes()
    yield s
    for c in s.collections.values():
        c.drop()
