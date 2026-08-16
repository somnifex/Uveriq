from __future__ import annotations

import json
from dataclasses import asdict
from typing import Protocol
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import UUID

from uveriq.retrieval import IndexDocument


class OpenSearchError(RuntimeError):
    pass


class HttpTransport(Protocol):
    def request(
        self,
        method: str,
        url: str,
        body: bytes | None,
        content_type: str,
    ) -> tuple[int, bytes]: ...


class UrllibTransport:
    def request(
        self,
        method: str,
        url: str,
        body: bytes | None,
        content_type: str,
    ) -> tuple[int, bytes]:
        request = Request(url, data=body, method=method)
        request.add_header("Content-Type", content_type)
        try:
            with urlopen(request, timeout=15) as response:
                return response.status, response.read()
        except HTTPError as error:
            return error.code, error.read()


class OpenSearchBM25Backend:
    def __init__(self, base_url: str, transport: HttpTransport | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._transport = transport or UrllibTransport()

    def _request(
        self,
        method: str,
        path: str,
        payload: object | bytes | None = None,
        *,
        content_type: str = "application/json",
        expected: tuple[int, ...] = (200,),
    ) -> dict[str, object]:
        body = payload if isinstance(payload, bytes) else (
            None if payload is None else json.dumps(payload).encode("utf-8")
        )
        status, response = self._transport.request(
            method,
            f"{self._base_url}/{path.lstrip('/')}",
            body,
            content_type,
        )
        if status not in expected:
            raise OpenSearchError(f"OpenSearch request failed with status {status}.")
        return {} if not response else json.loads(response)

    def ensure_index(self, index_name: str) -> None:
        path = quote(index_name, safe="")
        if self.index_exists(index_name):
            return
        keyword = {"type": "keyword"}
        self._request(
            "PUT",
            path,
            {
                "settings": {"index": {"number_of_shards": 1, "number_of_replicas": 0}},
                "mappings": {
                    "dynamic": "strict",
                    "properties": {
                        "generation_id": keyword,
                        "chunk_id": keyword,
                        "parent_chunk_id": keyword,
                        "projection_id": keyword,
                        "canonical_document_id": keyword,
                        "document_id": keyword,
                        "document_version_id": keyword,
                        "tenant_id": keyword,
                        "knowledge_base_id": keyword,
                        "title": {"type": "text", "fields": {"keyword": keyword}},
                        "kind": keyword,
                        "content": {"type": "text"},
                        "token_count": {"type": "integer"},
                    },
                },
            },
        )

    def index_exists(self, index_name: str) -> bool:
        path = quote(index_name, safe="")
        status, _ = self._transport.request(
            "HEAD", f"{self._base_url}/{path}", None, "application/json"
        )
        if status == 200:
            return True
        if status == 404:
            return False
        raise OpenSearchError(f"OpenSearch index check failed with status {status}.")

    def upsert(self, index_name: str, documents: tuple[IndexDocument, ...]) -> None:
        lines: list[str] = []
        for document in documents:
            document_id = f"{document.generation_id}:{document.chunk_id}"
            lines.append(json.dumps({"index": {"_index": index_name, "_id": document_id}}))
            source = {
                key: (str(value) if isinstance(value, UUID) else value)
                for key, value in asdict(document).items()
            }
            lines.append(json.dumps(source))
        if not lines:
            return
        response = self._request(
            "POST",
            "_bulk?refresh=wait_for",
            ("\n".join(lines) + "\n").encode("utf-8"),
            content_type="application/x-ndjson",
        )
        if response.get("errors") is True:
            raise OpenSearchError("OpenSearch bulk indexing failed.")

    def search(
        self,
        index_name: str,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        generation_ids: tuple[UUID, ...],
        query: str,
        limit: int,
    ) -> tuple[dict[str, object], ...]:
        if not generation_ids:
            return ()
        response = self._request(
            "POST",
            f"{quote(index_name, safe='')}/_search",
            {
                "size": min(limit * 4, 400),
                "query": {
                    "bool": {
                        "must": [{"multi_match": {"query": query, "fields": ["content", "title^2"]}}],
                        "filter": [
                            {"term": {"tenant_id": str(tenant_id)}},
                            {"term": {"knowledge_base_id": str(knowledge_base_id)}},
                            {"terms": {"generation_id": [str(item) for item in generation_ids]}},
                            {"terms": {"kind": ["leaf", "child"]}},
                        ],
                    }
                },
                "highlight": {"fields": {"content": {}}, "fragment_size": 240},
            },
        )
        hits = response.get("hits", {})
        raw_hits = hits.get("hits", []) if isinstance(hits, dict) else []
        results = []
        for hit in raw_hits:
            source = hit["_source"]
            fragments = hit.get("highlight", {}).get("content", [])
            results.append(
                {
                    "document_id": source["document_id"],
                    "document_version_id": source["document_version_id"],
                    "title": source["title"],
                    "chunk_id": source["chunk_id"],
                    "score": hit.get("_score", 0.0),
                    "snippet": fragments[0] if fragments else source["content"][:240],
                }
            )
        return tuple(results)


class OpenSearchVectorBackend(OpenSearchBM25Backend):
    def ensure_index(self, index_name: str, dimensions: int) -> None:
        path = quote(index_name, safe="")
        status, _ = self._transport.request(
            "HEAD", f"{self._base_url}/{path}", None, "application/json"
        )
        if status == 200:
            return
        if status != 404:
            raise OpenSearchError(f"OpenSearch index check failed with status {status}.")
        keyword = {"type": "keyword"}
        self._request(
            "PUT",
            path,
            {
                "settings": {
                    "index": {
                        "knn": True,
                        "number_of_shards": 1,
                        "number_of_replicas": 0,
                    }
                },
                "mappings": {
                    "dynamic": "strict",
                    "properties": {
                        "generation_id": keyword,
                        "chunk_id": keyword,
                        "parent_chunk_id": keyword,
                        "projection_id": keyword,
                        "canonical_document_id": keyword,
                        "document_id": keyword,
                        "document_version_id": keyword,
                        "tenant_id": keyword,
                        "knowledge_base_id": keyword,
                        "title": {"type": "text", "fields": {"keyword": keyword}},
                        "kind": keyword,
                        "content": {"type": "text", "index": False},
                        "token_count": {"type": "integer"},
                        "embedding": {
                            "type": "knn_vector",
                            "dimension": dimensions,
                            "method": {
                                "name": "hnsw",
                                "space_type": "cosinesimil",
                                "engine": "lucene",
                            },
                        },
                    },
                },
            },
        )

    def upsert(
        self,
        index_name: str,
        documents: tuple[IndexDocument, ...],
        vectors: dict[UUID, tuple[float, ...]],
    ) -> None:
        lines: list[str] = []
        for document in documents:
            document_id = f"{document.generation_id}:{document.chunk_id}"
            lines.append(json.dumps({"index": {"_index": index_name, "_id": document_id}}))
            source = {
                key: (str(value) if isinstance(value, UUID) else value)
                for key, value in asdict(document).items()
            }
            source["embedding"] = list(vectors[document.chunk_id])
            lines.append(json.dumps(source))
        if not lines:
            return
        response = self._request(
            "POST",
            "_bulk?refresh=wait_for",
            ("\n".join(lines) + "\n").encode("utf-8"),
            content_type="application/x-ndjson",
        )
        if response.get("errors") is True:
            raise OpenSearchError("OpenSearch vector bulk indexing failed.")

    def search(
        self,
        index_name: str,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        generation_ids: tuple[UUID, ...],
        vector: tuple[float, ...],
        limit: int,
    ) -> tuple[dict[str, object], ...]:
        if not generation_ids:
            return ()
        response = self._request(
            "POST",
            f"{quote(index_name, safe='')}/_search",
            {
                "size": min(limit * 4, 400),
                "query": {
                    "knn": {
                        "embedding": {
                            "vector": list(vector),
                            "k": min(limit * 4, 400),
                            "filter": {
                                "bool": {
                                    "filter": [
                                        {"term": {"tenant_id": str(tenant_id)}},
                                        {"term": {"knowledge_base_id": str(knowledge_base_id)}},
                                        {"terms": {"generation_id": [str(item) for item in generation_ids]}},
                                        {"terms": {"kind": ["leaf", "child"]}},
                                    ]
                                }
                            },
                        }
                    }
                },
            },
        )
        hits = response.get("hits", {})
        raw_hits = hits.get("hits", []) if isinstance(hits, dict) else []
        return tuple(
            {
                "document_id": hit["_source"]["document_id"],
                "document_version_id": hit["_source"]["document_version_id"],
                "title": hit["_source"]["title"],
                "chunk_id": hit["_source"]["chunk_id"],
                "score": hit.get("_score", 0.0),
                "snippet": hit["_source"]["content"][:240],
            }
            for hit in raw_hits
        )
