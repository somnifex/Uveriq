from __future__ import annotations

from importlib.metadata import version
from io import BytesIO
from typing import Any

from pi_rag.ingestion.canonicalization import (
    CanonicalDraft,
    CanonicalNodeDraft,
    InvalidSourceContentError,
)


class DoclingParser:
    _formats = {
        "application/pdf": ("pdf", "pdf"),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
            "docx",
            "docx",
        ),
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": (
            "pptx",
            "pptx",
        ),
        "text/html": ("html", "html"),
    }

    def __init__(self, media_type: str, *, max_file_size: int = 50 * 1024 * 1024) -> None:
        if media_type not in self._formats:
            raise ValueError("Docling parser media type is unsupported")
        self.media_types = (media_type,)
        self._format_name, self._extension = self._formats[media_type]
        self._max_file_size = max_file_size
        self.name = f"docling-{self._format_name}-local"
        self.version = f"{version('docling-slim')}:pi-1"

    def parse(self, content: bytes) -> CanonicalDraft:
        if not content:
            raise InvalidSourceContentError("Source contains no data.")
        if len(content) > self._max_file_size:
            raise InvalidSourceContentError("Source exceeds the parser size limit.")
        try:
            if self._format_name == "pdf":
                nodes = self._parse_pdf(content)
            else:
                nodes = self._parse_declarative(content)
        except InvalidSourceContentError:
            raise
        except Exception:
            raise InvalidSourceContentError("Docling conversion failed.") from None
        if not nodes:
            raise InvalidSourceContentError("Docling produced no textual nodes.")
        return CanonicalDraft(
            canonical_format="pi-canonical",
            schema_version="1",
            parser_name=self.name,
            parser_version=self.version,
            nodes=tuple(nodes),
        )

    def _input_document(self, content: bytes) -> Any:
        from docling.backend.html_backend import HTMLDocumentBackend
        from docling.backend.mspowerpoint_backend import MsPowerpointDocumentBackend
        from docling.backend.msword_backend import MsWordDocumentBackend
        from docling.backend.pypdfium2_backend import PyPdfiumDocumentBackend
        from docling.datamodel.backend_options import HTMLBackendOptions
        from docling.datamodel.document import InputDocument, InputFormat

        choices = {
            "pdf": (InputFormat.PDF, PyPdfiumDocumentBackend, None),
            "docx": (InputFormat.DOCX, MsWordDocumentBackend, None),
            "pptx": (InputFormat.PPTX, MsPowerpointDocumentBackend, None),
            "html": (
                InputFormat.HTML,
                HTMLDocumentBackend,
                HTMLBackendOptions(enable_remote_fetch=False, enable_local_fetch=False),
            ),
        }
        input_format, backend, options = choices[self._format_name]
        document = InputDocument(
            BytesIO(content),
            input_format,
            backend,
            backend_options=options,
            filename=f"source.{self._extension}",
        )
        if not document.valid or not document._backend.is_valid():
            document._backend.unload()
            raise InvalidSourceContentError("Docling rejected the source document.")
        return document

    def _parse_declarative(self, content: bytes) -> list[CanonicalNodeDraft]:
        document_input = self._input_document(content)
        try:
            document = document_input._backend.convert()
            nodes: list[CanonicalNodeDraft] = []
            for item, level in document.iterate_items():
                text = getattr(item, "text", None)
                label = getattr(getattr(item, "label", None), "value", None)
                if not text and label == "table":
                    text = item.export_to_markdown(document)
                if not isinstance(text, str) or not text.strip():
                    continue
                source_location: dict[str, object] = {
                    "docling_ref": getattr(item, "self_ref", ""),
                    "hierarchy_level": level,
                }
                provenance = getattr(item, "prov", ())
                if provenance:
                    source_location.update(self._provenance(provenance[0]))
                nodes.append(
                    CanonicalNodeDraft(
                        kind=label or "text",
                        content=text.strip(),
                        source_location=source_location,
                    )
                )
            return nodes
        finally:
            document_input._backend.unload()

    def _parse_pdf(self, content: bytes) -> list[CanonicalNodeDraft]:
        document_input = self._input_document(content)
        backend = document_input._backend
        nodes: list[CanonicalNodeDraft] = []
        try:
            for page_index in range(backend.page_count()):
                page = backend.load_page(page_index)
                offset = 0
                try:
                    for cell in page.get_text_cells():
                        text = cell.text.strip()
                        if not text:
                            continue
                        bbox = cell.rect.to_bounding_box()
                        source_location = {
                            "docling_ref": f"#/pages/{page.page_no}/cells/{cell.index}",
                            "page": page.page_no,
                            "char_start": offset,
                            "char_end": offset + len(text),
                            "bbox": list(bbox.as_tuple()),
                            "coord_origin": bbox.coord_origin.value,
                        }
                        nodes.append(
                            CanonicalNodeDraft(
                                kind="text",
                                content=text,
                                source_location=source_location,
                            )
                        )
                        offset += len(text) + 1
                finally:
                    page.unload()
            return nodes
        finally:
            backend.unload()

    @staticmethod
    def _provenance(provenance: Any) -> dict[str, object]:
        bbox = provenance.bbox
        charspan = provenance.charspan
        return {
            "page": provenance.page_no,
            "char_start": charspan[0],
            "char_end": charspan[1],
            "bbox": list(bbox.as_tuple()),
            "coord_origin": bbox.coord_origin.value,
        }
