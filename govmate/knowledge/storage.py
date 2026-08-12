"""Pluggable file storage.

- ``LocalStorageBackend`` stores files on disk (used for local development and
  the hackathon demo without AWS).
- ``S3StorageBackend`` stores files in a private S3 bucket with short-lived
  presigned URLs for secure retrieval.

Documents are never stored in CockroachDB: only metadata and the object key are.
"""

from __future__ import annotations

from pathlib import Path

from django.conf import settings


class StorageBackend:
    """Interface contract for storage backends."""

    def save_file(self, key: str, content: bytes) -> str:
        raise NotImplementedError

    def read_file(self, key: str) -> bytes:
        raise NotImplementedError

    def presigned_url(self, key: str, expires_in: int = 3600) -> str:
        raise NotImplementedError


class LocalStorageBackend(StorageBackend):
    """Filesystem storage under GOVMATE_LOCAL_STORAGE_DIR."""

    def __init__(self, root: str | Path | None = None) -> None:
        default_root = Path.cwd() / "local_storage"
        configured = getattr(settings, "GOVMATE_LOCAL_STORAGE_DIR", default_root)
        self.root = Path(str(root or configured))

    def _path(self, key: str) -> Path:
        return self.root / key

    def save_file(self, key: str, content: bytes) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return key

    def read_file(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def presigned_url(self, key: str, expires_in: int = 3600) -> str:
        # Development only: a local HTTP path. Real presigned URLs come from S3.
        return f"/storage/{key}"


class S3StorageBackend(StorageBackend):
    """Private S3 bucket with presigned URLs."""

    def __init__(self, bucket: str | None = None) -> None:
        self.bucket = bucket or getattr(settings, "AWS_S3_BUCKET", "")

    def save_file(self, key: str, content: bytes) -> str:
        import boto3

        boto3.client("s3", region_name=settings.AWS_REGION).put_object(
            Bucket=self.bucket, Key=key, Body=content
        )
        return key

    def read_file(self, key: str) -> bytes:
        import boto3

        obj = boto3.client("s3", region_name=settings.AWS_REGION).get_object(
            Bucket=self.bucket, Key=key
        )
        return obj["Body"].read()

    def presigned_url(self, key: str, expires_in: int = 3600) -> str:
        import boto3

        return boto3.client("s3", region_name=settings.AWS_REGION).generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires_in,
        )


def get_storage_backend() -> StorageBackend:
    backend_name = getattr(settings, "GOVMATE_STORAGE_BACKEND", "local")
    if backend_name == "s3":
        return S3StorageBackend()
    return LocalStorageBackend()
