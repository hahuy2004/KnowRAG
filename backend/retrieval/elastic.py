import json
import re
import threading
from typing import Any

import httpx

from backend.retrieval.config import RetrievalError, index_name, space_id, space_metadata
from shared.common.config import Settings

HTTP_SLOTS = threading.BoundedSemaphore(8)


class ElasticIndex:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.name = index_name(settings)
        self.space = space_id(settings)

    def request(self, method: str, path: str, payload: Any = None, *, ndjson: str | None = None) -> dict[str, Any]:
        if not HTTP_SLOTS.acquire(blocking=False):
            raise RetrievalError("search_unavailable")
        try:
            return self._request(method, path, payload, ndjson=ndjson)
        finally:
            HTTP_SLOTS.release()

    def _request(self, method: str, path: str, payload: Any = None, *, ndjson: str | None = None) -> dict[str, Any]:
        try:
            with httpx.Client(
                trust_env=False, follow_redirects=False, timeout=8,
                auth=(self.settings.search_username, self.settings.search_password.get_secret_value()),
            ) as client:
                response = client.request(
                    method, self.settings.search_url + "/" + self.name + path,
                    **({"content": ndjson, "headers": {"Content-Type": "application/x-ndjson"}} if ndjson is not None else {"json": payload}),
                )
                if response.status_code == 404:
                    raise RetrievalError("search_index_missing")
                response.raise_for_status()
                value: dict[str, Any] = response.json()
                if not isinstance(value, dict):
                    raise RetrievalError("search_invalid_response")
                return value
        except RetrievalError:
            raise
        except (httpx.HTTPError, ValueError, TypeError):
            raise RetrievalError("search_unavailable") from None

    def initialize(self) -> None:
        try:
            self.check()
            return
        except RetrievalError as exc:
            if exc.code != "search_index_missing":
                raise
        properties: dict[str, Any] = {
            field: {"type": "keyword"} for field in (
                "owner_id", "notebook_id", "source_id", "version_id", "chunk_id", "space_id", "build_id",
            )
        }
        properties.update({
            "unit_order": {"type": "integer"}, "char_start": {"type": "integer"}, "char_end": {"type": "integer"},
            "text": {"type": "text", "analyzer": "folded"},
            "vector": {"type": "dense_vector", "dims": self.settings.embedding_dimensions, "index": True, "similarity": "cosine"},
        })
        self.request("PUT", "", {
            "settings": {"number_of_shards": 1, "number_of_replicas": 0, "analysis": {
                "filter": {"fold_ascii": {"type": "asciifolding", "preserve_original": True}},
                "analyzer": {"folded": {"tokenizer": "standard", "filter": ["lowercase", "fold_ascii"]}},
            }},
            "mappings": {"dynamic": "strict", "_meta": {"space_id": self.space, **space_metadata(self.settings)},
                         "properties": properties},
        })
        self.check()

    def check(self) -> None:
        mapping = self.request("GET", "/_mapping")[self.name]["mappings"]
        if (mapping.get("_meta") != {"space_id": self.space, **space_metadata(self.settings)}
                or mapping.get("properties", {}).get("vector", {}).get("dims") != self.settings.embedding_dimensions):
            raise RetrievalError("embedding_space_mismatch")

    def bulk(self, documents: list[tuple[str, dict[str, Any]]]) -> None:
        body = "".join(json.dumps({"index": {"_id": identity}}) + "\n" + json.dumps(document) + "\n"
                       for identity, document in documents)
        result = self.request("POST", "/_bulk?refresh=wait_for", ndjson=body)
        if result.get("errors"):
            raise RetrievalError("search_bulk_failed")

    def search(
        self, *, owner: str, notebook: str, builds: list[str], query: str,
        vector: list[float] | None = None, limit: int = 60,
    ) -> list[dict[str, Any]]:
        if not builds:
            return []
        filters = [
            {"term": {"owner_id": owner}}, {"term": {"notebook_id": notebook}},
            {"term": {"space_id": self.space}}, {"terms": {"build_id": builds}},
        ]
        body = ({"knn": {"field": "vector", "query_vector": vector, "k": limit,
                         "num_candidates": max(limit, 100), "filter": filters}}
                if vector is not None else
                {"query": {"bool": {"filter": filters, "must": [{"match": {"text": {"query": query}}}]}}})
        result = self.request("POST", "/_search", {**body, "size": limit})
        if result.get("timed_out") or result.get("_shards", {}).get("failed", 0):
            raise RetrievalError("search_partial_failure")
        hits: list[dict[str, Any]] = result["hits"]["hits"]
        return hits

    def delete_build(self, build_id: str) -> None:
        self.request("POST", "/_delete_by_query?refresh=true&conflicts=proceed", {
            "query": {"bool": {"filter": [{"term": {"space_id": self.space}}, {"term": {"build_id": build_id}}]}},
        })

    def delete_snapshot(self, name: str, space: str, build: str) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_-]{2,99}", name):
            raise RetrievalError("search_cleanup_invalid")
        original_name, original_space = self.name, self.space
        try:
            self.name, self.space = name, space
            try:
                mapping = self.request("GET", "/_mapping")[name]["mappings"]
                if mapping.get("_meta", {}).get("space_id") != space:
                    raise RetrievalError("embedding_space_mismatch")
                self.delete_build(build)
            except RetrievalError as exc:
                if exc.code != "search_index_missing":
                    raise
        finally:
            self.name, self.space = original_name, original_space
