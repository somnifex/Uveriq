from __future__ import annotations

from hashlib import sha256
from typing import Any

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from pi_rag.storage.object_store import ImmutableObjectConflictError, ObjectStoreError


class S3ObjectStore:
    def __init__(
        self,
        *,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        bucket: str,
    ) -> None:
        self._bucket = bucket
        self._client: Any = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="us-east-1",
            config=Config(
                connect_timeout=2,
                read_timeout=5,
                retries={"max_attempts": 2, "mode": "standard"},
                s3={"addressing_style": "path"},
            ),
        )

    def put_immutable(
        self,
        *,
        key: str,
        content: bytes,
        media_type: str,
        checksum_sha256: str,
    ) -> bool:
        existing = self._head(key)
        if existing is not None:
            metadata = existing.get("Metadata", {})
            if metadata.get("sha256") != checksum_sha256 or existing.get("ContentLength") != len(content):
                raise ImmutableObjectConflictError("Immutable object metadata does not match content.")
            return False

        try:
            self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=content,
                ContentType=media_type,
                Metadata={"sha256": checksum_sha256},
            )
        except ClientError:
            raise ObjectStoreError("Unable to retain the source object.") from None
        return True

    def _head(self, key: str) -> dict[str, Any] | None:
        try:
            return self._client.head_object(Bucket=self._bucket, Key=key)
        except ClientError as error:
            code = str(error.response.get("Error", {}).get("Code", ""))
            if code in {"404", "NoSuchKey", "NotFound"}:
                return None
            raise ObjectStoreError("Unable to inspect the source object.") from None

    def get_immutable(self, *, key: str, checksum_sha256: str) -> bytes:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key)
            content = response["Body"].read()
        except ClientError:
            raise ObjectStoreError("Unable to read the source object.") from None
        metadata_checksum = response.get("Metadata", {}).get("sha256")
        actual_checksum = sha256(content).hexdigest()
        if metadata_checksum != checksum_sha256 or actual_checksum != checksum_sha256:
            raise ImmutableObjectConflictError("Immutable object checksum validation failed.")
        return content
