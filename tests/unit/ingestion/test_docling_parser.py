import pytest

from pi_rag.ingestion import DoclingParser, InvalidSourceContentError


def test_docling_html_parser_extracts_structure_without_remote_fetch() -> None:
    draft = DoclingParser("text/html").parse(
        b"<html><body><h1>Title</h1><p>Paragraph</p></body></html>"
    )

    assert [node.content for node in draft.nodes] == ["Title", "Paragraph"]
    assert draft.parser_name == "docling-html-local"
    assert draft.parser_version.endswith(":pi-1")
    assert all("docling_ref" in node.source_location for node in draft.nodes)


@pytest.mark.parametrize("content", [b"", b"not-a-docx"])
def test_docling_parser_returns_safe_error_for_malformed_input(content: bytes) -> None:
    with pytest.raises(InvalidSourceContentError) as captured:
        DoclingParser(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ).parse(content)

    assert "not-a-docx" not in str(captured.value)


def test_docling_parser_enforces_input_size_limit() -> None:
    with pytest.raises(InvalidSourceContentError, match="size limit"):
        DoclingParser("text/html", max_file_size=3).parse(b"<p>too large</p>")
