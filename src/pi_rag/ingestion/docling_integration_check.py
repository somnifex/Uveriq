from __future__ import annotations

from io import BytesIO
from uuid import UUID

import psycopg
from docx import Document
from pptx import Presentation

from pi_rag.ingestion import (
    CanonicalizationService,
    DoclingParser,
    ParserRegistry,
    RetainSourceCommand,
    SourceRetentionService,
)
from pi_rag.ingestion.canonical_postgres import PostgresCanonicalRepository
from pi_rag.ingestion.integration_check import create_bucket, require_environment
from pi_rag.ingestion.postgres import PostgresSourceIngestionRepository
from pi_rag.storage import S3ObjectStore

TENANT_ID = UUID("10000000-0000-0000-0000-000000000301")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000000301")


def _docx_bytes() -> bytes:
    document = Document()
    document.add_heading("DOCX Policy", level=1)
    document.add_paragraph("Retain canonical evidence.")
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _pptx_bytes() -> bytes:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "PPTX Policy"
    slide.placeholders[1].text = "Citations resolve to evidence."
    output = BytesIO()
    presentation.save(output)
    return output.getvalue()


def _pdf_bytes(text: str) -> bytes:
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("ascii")
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length "
        + str(len(stream)).encode("ascii")
        + b" >>\nstream\n"
        + stream
        + b"\nendstream",
    )
    content = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for object_number, payload in enumerate(objects, start=1):
        offsets.append(len(content))
        content.extend(f"{object_number} 0 obj\n".encode("ascii"))
        content.extend(payload)
        content.extend(b"\nendobj\n")
    xref_offset = len(content)
    content.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        content.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    content.extend(
        b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"
        + str(xref_offset).encode("ascii")
        + b"\n%%EOF\n"
    )
    return bytes(content)


def main() -> None:
    database_url = require_environment("DATABASE_URL")
    endpoint = require_environment("OBJECT_STORAGE_ENDPOINT")
    access_key = require_environment("OBJECT_STORAGE_ACCESS_KEY")
    secret_key = require_environment("OBJECT_STORAGE_SECRET_KEY")
    bucket = require_environment("OBJECT_STORAGE_BUCKET")
    create_bucket(endpoint, access_key, secret_key, bucket)

    with psycopg.connect(database_url) as connection:
        connection.execute(
            """
            insert into knowledge_bases (id, tenant_id, slug, name)
            values (%s, %s, 'docling-integration', 'Docling Integration')
            on conflict do nothing
            """,
            (KNOWLEDGE_BASE_ID, TENANT_ID),
        )

    store = S3ObjectStore(
        endpoint_url=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        bucket=bucket,
    )
    retention = SourceRetentionService(store, PostgresSourceIngestionRepository(database_url))
    canonicalization = CanonicalizationService(
        store,
        PostgresCanonicalRepository(database_url),
        ParserRegistry(
            (
                DoclingParser("application/pdf"),
                DoclingParser(
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                ),
                DoclingParser(
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation"
                ),
                DoclingParser("text/html"),
            )
        ),
    )
    fixtures = (
        ("pdf", "policy.pdf", "application/pdf", _pdf_bytes("PDF canonical evidence")),
        (
            "docx",
            "policy.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            _docx_bytes(),
        ),
        (
            "pptx",
            "policy.pptx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            _pptx_bytes(),
        ),
        (
            "html",
            "policy.html",
            "text/html",
            b"<html><body><h1>HTML Policy</h1><p>Keep source provenance.</p></body></html>",
        ),
    )

    canonical_ids = []
    for format_name, filename, media_type, content in fixtures:
        retained = retention.retain(
            RetainSourceCommand(
                tenant_id=TENANT_ID,
                knowledge_base_id=KNOWLEDGE_BASE_ID,
                external_key=f"docling-{format_name}",
                title=f"Docling {format_name.upper()}",
                original_filename=filename,
                media_type=media_type,
                content=content,
            )
        )
        first = canonicalization.canonicalize(
            tenant_id=TENANT_ID,
            source_file_id=retained.source_file_id,
        )
        retry = canonicalization.canonicalize(
            tenant_id=TENANT_ID,
            source_file_id=retained.source_file_id,
        )
        assert first.created is True
        assert retry.created is False
        assert first.canonical_document_id == retry.canonical_document_id
        assert first.node_count > 0
        canonical_ids.append(first.canonical_document_id)

    with psycopg.connect(database_url) as connection:
        canonical_count = connection.execute(
            """
            select count(*)
            from canonical_documents c
            join document_versions v on v.id = c.document_version_id
            join documents d on d.id = v.document_id
            where d.knowledge_base_id = %s
            """,
            (KNOWLEDGE_BASE_ID,),
        ).fetchone()[0]
        rows = connection.execute(
            """
            select c.parser_name, n.source_location
            from canonical_documents c
            join document_nodes n on n.canonical_document_id = c.id
            where c.id = any(%s)
            """,
            (canonical_ids,),
        ).fetchall()

    assert canonical_count == 4
    assert {row[0] for row in rows} == {
        "docling-pdf-local",
        "docling-docx-local",
        "docling-pptx-local",
        "docling-html-local",
    }
    assert all(row[1].get("docling_ref") for row in rows)
    pdf_locations = [row[1] for row in rows if row[0] == "docling-pdf-local"]
    assert pdf_locations
    assert all(location.get("page") == 1 for location in pdf_locations)
    assert all(len(location.get("bbox", [])) == 4 for location in pdf_locations)

    print("Docling format integration check passed.")


if __name__ == "__main__":
    main()
