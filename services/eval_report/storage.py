"""Storage adapters for the dataset archive.

The builder writes through this interface only, so tests use the filesystem and
production wiring uses the object-storage adapter.  Writes go to a temporary key
and are renamed into place, so a reader never sees a half-written archive.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Protocol


class DatasetStorage(Protocol):
    def write_atomic(self, key: str, data: bytes) -> None: ...

    def read(self, key: str) -> bytes: ...


class LocalStorage:
    """Filesystem adapter: keys are relative paths under ``root``."""

    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        if key.startswith("/") or ".." in Path(key).parts:
            raise ValueError(f"key must be a relative path inside the bucket: {key!r}")
        return self.root / key

    def write_atomic(self, key: str, data: bytes) -> None:
        target = self._path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-", suffix=".json")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, target)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()


class S3StorageStub:
    """Join point for the real bucket; raises until the deployment wires boto3.

    Kept in the repo so the production call site never changes, and so nothing
    in the code path imports an SDK that is not installed.
    """

    def __init__(self, bucket: str, prefix: str = "") -> None:
        self.bucket = bucket
        self.prefix = prefix

    def write_atomic(self, key: str, data: bytes) -> None:
        raise NotImplementedError(
            "S3 adapter not wired in this ticket: pass a LocalStorage or implement put_object here"
        )

    def read(self, key: str) -> bytes:
        raise NotImplementedError(
            "S3 adapter not wired in this ticket: pass a LocalStorage or implement get_object here"
        )
