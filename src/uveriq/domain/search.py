from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields, is_dataclass
from enum import StrEnum
from uuid import UUID


class SearchRoute(StrEnum):
    FAST = "fast"
    AUTO = "auto"
    DEEP = "deep"


class TraceStatus(StrEnum):
    SUCCEEDED = "succeeded"
    DEGRADED = "degraded"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class SearchResult:
    document_id: UUID
    document_version_id: UUID
    title: str
    score: float
    citation_ids: tuple[str, ...]
    snippet: str | None = None


@dataclass(frozen=True, slots=True)
class CitationLocator:
    quality: str
    page: int | None = None
    bbox: tuple[float, ...] | None = None
    line_start: int | None = None
    line_end: int | None = None
    section: str | None = None


def locator_from_location(location: Mapping[str, object]) -> CitationLocator:
    page = location.get("page")
    page = page if isinstance(page, int) else None
    bbox_value = location.get("bbox")
    if isinstance(bbox_value, (list, tuple)) and bbox_value:
        try:
            bbox = tuple(float(value) for value in bbox_value)
        except (TypeError, ValueError):
            bbox = None
    else:
        bbox = None
    line_start = location.get("line_start")
    line_start = line_start if isinstance(line_start, int) else None
    line_end = location.get("line_end")
    line_end = line_end if isinstance(line_end, int) else None
    section = location.get("section")
    section = section if isinstance(section, str) else None
    if page is not None:
        quality = "page"
    elif line_start is not None:
        quality = "line"
    elif section is not None:
        quality = "section"
    else:
        quality = "unavailable"
    return CitationLocator(quality, page, bbox, line_start, line_end, section)


@dataclass(frozen=True, slots=True)
class Citation:
    id: str
    evidence_ids: tuple[UUID, ...]
    source_file_id: UUID
    quote: str
    page: int | None = None
    section: str | None = None
    locator: CitationLocator | None = None


@dataclass(frozen=True, slots=True)
class SourceFileDescriptor:
    id: UUID
    document_version_id: UUID
    filename: str
    media_type: str
    byte_size: int
    access_path: str


@dataclass(frozen=True, slots=True)
class SearchTraceStep:
    tool: str
    status: TraceStatus
    duration_ms: int
    result_count: int
    input_summary: str


@dataclass(frozen=True, slots=True)
class SearchMeta:
    request_id: str
    route: SearchRoute
    duration_ms: int
    warnings: tuple[str, ...]
    trace: tuple[SearchTraceStep, ...]


@dataclass(frozen=True, slots=True)
class SearchResponse:
    query: str
    results: tuple[SearchResult, ...]
    citations: tuple[Citation, ...]
    source_files: tuple[SourceFileDescriptor, ...]
    meta: SearchMeta


def _to_wire(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, StrEnum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _to_wire(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, tuple):
        return [_to_wire(item) for item in value]
    return value


def search_response_to_wire(response: SearchResponse) -> dict[str, object]:
    payload = _to_wire(response)
    if not isinstance(payload, dict):
        raise TypeError("search response serialization did not produce an object")
    return payload
