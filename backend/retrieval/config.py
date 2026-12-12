import hashlib
import json
import re
from urllib.parse import urlsplit

from shared.common.config import Settings

QUERY_INSTRUCTION = "Instruct: Given a question, retrieve relevant passages that answer the question\nQuery: "
SCHEMA_VERSION = "stage4-units-v1"


class RetrievalError(Exception):
    def __init__(self, code: str, status: int = 503) -> None:
        super().__init__(code)
        self.code, self.status = code, status


def revision(value: str) -> str:
    value = value.removeprefix("sha256:")
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise RetrievalError("embedding_revision_required")
    return value


def space_metadata(settings: Settings) -> dict[str, str | int]:
    # This stage is explicitly local-only. Cloud/provider egress requires a separate decision.
    for url in (settings.embedding_url, settings.search_url):
        if urlsplit(url).hostname not in {"127.0.0.1", "localhost"}:
            raise RetrievalError("retrieval_requires_local_endpoints")
    return {
        "schema": SCHEMA_VERSION, "provider": "ollama", "model": settings.embedding_model,
        "revision": revision(settings.embedding_revision), "dimensions": settings.embedding_dimensions,
        "query_instruction": QUERY_INSTRUCTION, "unit_bytes": settings.embedding_input_bytes,
        "splitter": "utf8-spans-v1", "normalization": "l2-v1", "context_tokens": 8192,
        "index_prefix": settings.retrieval_index_prefix,
    }


def space_id(settings: Settings) -> str:
    return hashlib.sha256(json.dumps(space_metadata(settings), sort_keys=True).encode()).hexdigest()[:24]


def index_name(settings: Settings) -> str:
    return f"{settings.retrieval_index_prefix}-{space_id(settings)}"
