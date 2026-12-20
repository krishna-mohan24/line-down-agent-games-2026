"""Private storage for uploaded documents and their page images (BL-003, ADR 011).

GCS when `DOCUMENTS_BUCKET` is set (Application Default Credentials, the service's own service account); otherwise a
local directory under `DOCUMENTS_DIR`. Keys look like `documents/<id>/original.pdf` and `documents/<id>/pages/1.png`.
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import Protocol

from app.core.config import Settings


class Storage(Protocol):
    def uri(self, key: str) -> str: ...

    async def put(self, key: str, data: bytes, content_type: str) -> None: ...

    async def get(self, key: str) -> bytes | None: ...

    async def delete_prefix(self, prefix: str) -> None: ...


class LocalStorage:
    def __init__(self, root: str) -> None:
        self._root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):  # keys are built by the server, but never leave the root
            raise ValueError("invalid storage key")
        return path

    def uri(self, key: str) -> str:
        return f"file://{self._path(key).as_posix()}"

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        def write() -> None:
            path = self._path(key)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)

        await asyncio.to_thread(write)

    async def get(self, key: str) -> bytes | None:
        path = self._path(key)
        return await asyncio.to_thread(lambda: path.read_bytes() if path.is_file() else None)

    async def delete_prefix(self, prefix: str) -> None:
        path = self._path(prefix)
        await asyncio.to_thread(lambda: shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True))


class GcsStorage:
    def __init__(self, bucket: str, project: str | None = None) -> None:
        from google.cloud import storage

        self._name = bucket
        self._bucket = storage.Client(project=project or None).bucket(bucket)

    def uri(self, key: str) -> str:
        return f"gs://{self._name}/{key}"

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        blob = self._bucket.blob(key)
        await asyncio.to_thread(blob.upload_from_string, data, content_type=content_type, timeout=30)

    async def get(self, key: str) -> bytes | None:
        from google.api_core.exceptions import NotFound

        try:
            return await asyncio.to_thread(self._bucket.blob(key).download_as_bytes, timeout=30)
        except NotFound:
            return None

    async def delete_prefix(self, prefix: str) -> None:
        def delete() -> None:
            for blob in self._bucket.list_blobs(prefix=prefix.rstrip("/") + "/"):
                blob.delete()

        await asyncio.to_thread(delete)


def create_storage(settings: Settings) -> Storage:
    if settings.documents_bucket:
        return GcsStorage(settings.documents_bucket, settings.google_cloud_project)
    return LocalStorage(settings.documents_dir)
