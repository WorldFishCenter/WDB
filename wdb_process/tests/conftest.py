import pytest

from wdb_process.receive import content_hash, receive
from wdb_store.files import MemoryFiles
from wdb_store.store import MemoryStore


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def files():
    return MemoryFiles()


@pytest.fixture
def add(store, files):
    """Receive a file and upload it, as the browser would: ``add(owner, name, data) -> item``."""
    def add(owner: str, name: str, data: bytes, **kw):
        item, new = receive(store, owner, name=name, file_hash=content_hash(data), **kw)
        assert new
        files.put(files.upload_url(item.id, name, content_type="", size=len(data)), data)
        return item
    return add


class _SameVector:
    """Every text gets the same vector: for tests that do not search."""
    model, dimensions = "same", 2

    def __call__(self, texts, *, query):
        return [[1.0, 0.0] for _ in texts]


@pytest.fixture
def embedder():
    return _SameVector()


def _nothing(model, content_hash, prompt):
    """An extraction that finds no things: for tests of the earlier steps."""
    return {"things": [], "relations": []}, model


@pytest.fixture
def nothing():
    return _nothing
