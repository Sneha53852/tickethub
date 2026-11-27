"""Private S3 / MinIO poster storage abstraction (ST-30)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import boto3
from botocore.exceptions import ClientError
from django.conf import settings


@dataclass(frozen=True)
class StoredObject:
    key: str
    content: bytes
    content_type: str


class PosterStorage(Protocol):
    def put_poster(self, key: str, content: bytes, content_type: str) -> str: ...

    def get_poster(self, key: str) -> StoredObject | None: ...

    def get_presigned_url(self, key: str, expires_in: int = 300) -> str: ...


class S3PosterStorage:
    """AWS S3 / MinIO private bucket storage backed by boto3."""

    def __init__(self, s3_client: Any = None, bucket: str | None = None) -> None:
        self.bucket = bucket or settings.S3_BUCKET_NAME
        if s3_client is not None:
            self.client = s3_client
        else:
            kwargs: dict[str, Any] = {
                "region_name": settings.S3_REGION,
                "aws_access_key_id": settings.AWS_ACCESS_KEY_ID,
                "aws_secret_access_key": settings.AWS_SECRET_ACCESS_KEY,
            }
            if settings.S3_ENDPOINT_URL:
                kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
            self.client = boto3.client("s3", **kwargs)

    def _ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError:
            self.client.create_bucket(Bucket=self.bucket)

    def put_poster(self, key: str, content: bytes, content_type: str) -> str:
        self._ensure_bucket()
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=content,
            ContentType=content_type,
            ACL="private",
        )
        return key

    def get_poster(self, key: str) -> StoredObject | None:
        try:
            obj = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError:
            return None
        return StoredObject(
            key=key,
            content=obj["Body"].read(),
            content_type=obj.get("ContentType", "application/octet-stream"),
        )

    def get_presigned_url(self, key: str, expires_in: int = 300) -> str:
        return str(
            self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=expires_in,
            )
        )


class InMemoryPosterStorage:
    """In-memory private poster store used when S3_ENABLED=false in tests."""

    def __init__(self) -> None:
        self._objects: dict[str, StoredObject] = {}

    def put_poster(self, key: str, content: bytes, content_type: str) -> str:
        self._objects[key] = StoredObject(key=key, content=content, content_type=content_type)
        return key

    def get_poster(self, key: str) -> StoredObject | None:
        return self._objects.get(key)

    def get_presigned_url(self, key: str, expires_in: int = 300) -> str:
        return f"memory://{settings.S3_BUCKET_NAME}/{key}?expires_in={expires_in}"


_default_memory_store = InMemoryPosterStorage()


def get_poster_storage() -> PosterStorage:
    if settings.S3_ENABLED:
        return S3PosterStorage()
    return _default_memory_store
