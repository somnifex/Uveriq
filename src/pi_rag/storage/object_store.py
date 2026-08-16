from typing import Protocol


class ObjectStoreError(RuntimeError):
    pass


class ImmutableObjectConflictError(ObjectStoreError):
    pass


class ObjectStore(Protocol):
    def put_immutable(
        self,
        *,
        key: str,
        content: bytes,
        media_type: str,
        checksum_sha256: str,
    ) -> bool: ...

    def get_immutable(self, *, key: str, checksum_sha256: str) -> bytes: ...
