"""One object per item in GCS (``wdb-kb``): ``items/<item_id>/<file name>``, never overwritten.

Who may read a file is decided in Atlas: callers reach an item through the store's scope filter
before asking for its file.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from collections import OrderedDict
from collections.abc import Callable
from datetime import timedelta
from typing import Any
from urllib.parse import quote

BUCKET = "wdb-kb"
# Files processing writes next to the original (architecture §4.1); an original may not take these names.
DERIVED = ("table.parquet", "text.json")
READ_CACHE_BYTES = 64 * 1024 * 1024  # bounded per-instance LRU cache for read_cached()


class Files:
    """Common file-store base owning bounded per-instance caching for immutable versioned reads."""

    def __init__(self, *, cache_bytes: int = READ_CACHE_BYTES) -> None:
        self._cache_limit = cache_bytes
        self._cache_lock = threading.Lock()
        self._cache: OrderedDict[tuple[str, str, str], bytes] = OrderedDict()
        self._cache_bytes = 0

    def read(self, item_id: str, name: str) -> bytes: ...

    def read_cached(self, item_id: str, name: str, version_key: str) -> bytes:
        """Read ``(item_id, name)`` once per ``version_key`` within this instance's bounded LRU."""
        key = (item_id, name, version_key)
        with self._cache_lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        data = self.read(item_id, name)
        if len(data) <= self._cache_limit:
            with self._cache_lock:
                if key not in self._cache:
                    self._cache[key] = data
                    self._cache_bytes += len(data)
                else:
                    self._cache.move_to_end(key)
                while self._cache_bytes > self._cache_limit and self._cache:
                    _, evicted = self._cache.popitem(last=False)
                    self._cache_bytes -= len(evicted)
        return data


def object_path(item_id: str, name: str) -> str:
    """``items/<item_id>/<name>``; refuses anything that could reach outside the item's folder."""
    if not re.fullmatch(r"[0-9a-f]{32}", item_id):
        raise ValueError(f"Not an item id: {item_id!r}")
    if name in ("", ".", "..") or any(c in name for c in "/\\\0"):
        raise ValueError(f"Not a file name: {name!r}")
    return f"items/{item_id}/{name}"


class GcsFiles(Files):
    """The browser uploads straight to the object through a resumable upload session the API opens
    for that one path (Cloud Run caps a request at 32 MB)."""

    def __init__(self, bucket: str = BUCKET, client=None, *,
                 credentials_provider: Callable[[], Any] | None = None,
                 cache_bytes: int = READ_CACHE_BYTES) -> None:
        super().__init__(cache_bytes=cache_bytes)
        if client is None:
            from google.cloud import storage  # imported here: it is slow and warns about grpcio

            client = storage.Client()
        self.bucket = client.bucket(bucket)
        self._creds_provider = credentials_provider
        self._creds = None
        self._creds_lock = threading.Lock()

    def upload_url(self, item_id: str, name: str, *, content_type: str, size: int,
                   origin: str | None = None) -> str:
        # if_generation_match=0: the upload fails if the object exists, so an original never changes.
        return self.bucket.blob(object_path(item_id, name)).create_resumable_upload_session(
            content_type=content_type, size=size, origin=origin, if_generation_match=0)

    def save(self, item_id: str, name: str, data: bytes) -> None:
        """An original the API fetched itself (a link); like an upload, it never overwrites."""
        self.bucket.blob(object_path(item_id, name)).upload_from_string(data, if_generation_match=0)

    def read(self, item_id: str, name: str) -> bytes:
        return self.bucket.blob(object_path(item_id, name)).download_as_bytes()

    def exists(self, item_id: str, name: str) -> bool:
        return self.bucket.blob(object_path(item_id, name)).exists()

    def download_url(self, item_id: str, name: str, *, filename: str) -> str:
        """A URL that downloads the object as ``filename`` for :data:`DOWNLOAD_MINUTES`. Signed through
        IAM as the service's own account (it needs Service Account Token Creator on itself,
        RUNNING.md): Cloud Run holds no key."""
        with self._creds_lock:
            if self._creds is None:
                if self._creds_provider is not None:
                    self._creds = self._creds_provider()
                else:
                    import google.auth

                    self._creds, _ = google.auth.default()
            if not getattr(self._creds, "valid", False) or not getattr(self._creds, "token", None):
                from google.auth.transport.requests import Request

                self._creds.refresh(Request())  # the token, and the account's email in place of "default"
            email, token = self._creds.service_account_email, self._creds.token
        return self.bucket.blob(object_path(item_id, name)).generate_signed_url(
            version="v4", expiration=timedelta(minutes=DOWNLOAD_MINUTES), method="GET",
            service_account_email=email, access_token=token,
            response_disposition=attachment(filename))

    def write(self, item_id: str, name: str, data: bytes) -> None:
        """A derived file; rewritten when the item is reprocessed."""
        self.bucket.blob(object_path(item_id, _derived(name))).upload_from_string(data)

    def delete(self, item_id: str) -> None:
        """Every object of the item, every stored version of each (the bucket keeps old versions);
        the bucket's soft delete still holds them for its retention period."""
        for blob in self.bucket.list_blobs(prefix=_folder(item_id), versions=True):
            blob.delete()  # this version: the listed blob carries its generation

    def read_cache(self, name: str) -> bytes | None:
        """Read a derived cache blob under ``cache/<name>``, or None when absent."""
        from google.api_core.exceptions import NotFound

        try:
            return self.bucket.blob(_cache_path(name)).download_as_bytes()
        except NotFound:
            return None

    def write_cache(self, name: str, data: bytes) -> None:
        """Write a derived cache blob under ``cache/<name>``."""
        self.bucket.blob(_cache_path(name)).upload_from_string(data)


class MemoryFiles(Files):
    """In memory, for unit tests; :meth:`put` stands in for the browser's upload."""

    def __init__(self, *, cache_bytes: int = READ_CACHE_BYTES) -> None:
        super().__init__(cache_bytes=cache_bytes)
        self.objects: dict[str, bytes] = {}

    def upload_url(self, item_id: str, name: str, *, content_type: str, size: int,
                   origin: str | None = None) -> str:
        return f"memory://{object_path(item_id, name)}"

    def put(self, url: str, data: bytes) -> None:
        path = url.removeprefix("memory://")
        if path in self.objects:
            raise FileExistsError(path)
        self.objects[path] = data

    def save(self, item_id: str, name: str, data: bytes) -> None:
        self.put(self.upload_url(item_id, name, content_type="", size=len(data)), data)

    def read(self, item_id: str, name: str) -> bytes:
        return self.objects[object_path(item_id, name)]

    def exists(self, item_id: str, name: str) -> bool:
        return object_path(item_id, name) in self.objects

    def download_url(self, item_id: str, name: str, *, filename: str) -> str:
        return f"memory://{object_path(item_id, name)}?{attachment(filename)}"

    def write(self, item_id: str, name: str, data: bytes) -> None:
        self.objects[object_path(item_id, _derived(name))] = data

    def delete(self, item_id: str) -> None:
        for path in [p for p in self.objects if p.startswith(_folder(item_id))]:
            del self.objects[path]

    def read_cache(self, name: str) -> bytes | None:
        return self.objects.get(_cache_path(name))

    def write_cache(self, name: str, data: bytes) -> None:
        self.objects[_cache_path(name)] = data


DOWNLOAD_MINUTES = 5


def attachment(filename: str) -> str:
    """A Content-Disposition that saves the file under its own name (RFC 6266): an ASCII fallback
    for old browsers, the exact name in UTF-8 for the rest."""
    plain = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
    plain = re.sub(r'["\\\x00-\x1f]', "_", plain) or "original"
    return f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(filename, safe='')}"


def _folder(item_id: str) -> str:
    return object_path(item_id, "_").removesuffix("_")  # items/<item_id>/, the id checked


def _derived(name: str) -> str:
    if name not in DERIVED:
        raise ValueError(f"Not a derived file: {name!r}")
    return name


def _cache_path(name: str) -> str:
    if name in ("", ".", "..") or any(c in name for c in "/\\\0"):
        raise ValueError(f"Not a cache file name: {name!r}")
    return f"cache/{name}"
