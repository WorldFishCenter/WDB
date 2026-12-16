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
