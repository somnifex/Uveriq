from datetime import UTC, datetime
from uuid import uuid4

import pytest

from pi_rag.domain import DocumentNode, DocumentVersion, DocumentVersionStatus, SourceFile

NOW = datetime(2026, 8, 15, tzinfo=UTC)
CHECKSUM = "a" * 64


def test_document_version_accepts_stable_source_identity() -> None:
    version = DocumentVersion(
        id=uuid4(),
        document_id=uuid4(),
        version_number=1,
        source_checksum_sha256=CHECKSUM,
        status=DocumentVersionStatus.PENDING,
        created_at=NOW,
    )

    assert version.source_checksum_sha256 == CHECKSUM
    assert version.status == "pending"


@pytest.mark.parametrize("checksum", ["a" * 63, "A" * 64, "not-a-hash"])
def test_document_version_rejects_invalid_checksum(checksum: str) -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        DocumentVersion(
            id=uuid4(),
            document_id=uuid4(),
            version_number=1,
            source_checksum_sha256=checksum,
            status=DocumentVersionStatus.PENDING,
            created_at=NOW,
        )


def test_document_version_rejects_nonpositive_number() -> None:
    with pytest.raises(ValueError, match="positive"):
        DocumentVersion(
            id=uuid4(),
            document_id=uuid4(),
            version_number=0,
            source_checksum_sha256=CHECKSUM,
            status=DocumentVersionStatus.PENDING,
            created_at=NOW,
        )


def test_source_file_rejects_negative_size() -> None:
    with pytest.raises(ValueError, match="negative"):
        SourceFile(
            id=uuid4(),
            document_version_id=uuid4(),
            object_key="sources/example.pdf",
            original_filename="example.pdf",
            media_type="application/pdf",
            byte_size=-1,
            checksum_sha256=CHECKSUM,
            created_at=NOW,
        )


def test_document_node_rejects_negative_ordinal_and_empty_content() -> None:
    with pytest.raises(ValueError, match="ordinal"):
        DocumentNode(
            id=uuid4(),
            canonical_document_id=uuid4(),
            ordinal=-1,
            kind="paragraph",
            content="content",
            source_location={"page": 1},
            created_at=NOW,
        )

    with pytest.raises(ValueError, match="content"):
        DocumentNode(
            id=uuid4(),
            canonical_document_id=uuid4(),
            ordinal=0,
            kind="paragraph",
            content=" ",
            source_location={"page": 1},
            created_at=NOW,
        )
