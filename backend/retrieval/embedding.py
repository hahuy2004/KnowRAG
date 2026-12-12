import math
import threading
from typing import Any

import httpx

from backend.retrieval.config import QUERY_INSTRUCTION, RetrievalError, revision
from shared.common.config import Settings

INFERENCE_SLOTS = threading.BoundedSemaphore(2)


class OllamaEmbedding:
    """No automatic model download, no proxy, no redirect and no synthetic vectors."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def model_digest(self) -> str:
        try:
            with httpx.Client(trust_env=False, follow_redirects=False, timeout=5) as client:
                response = client.get(self.settings.embedding_url + "/api/tags")
                response.raise_for_status()
                models = response.json()["models"]
                for model in models:
                    if model.get("name") == self.settings.embedding_model:
                        return revision(model["digest"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise RetrievalError("embedding_unavailable") from None
        raise RetrievalError("embedding_model_missing")

    def embed(self, texts: list[str], *, query: bool = False) -> list[list[float]]:
        if not INFERENCE_SLOTS.acquire(blocking=False):
            raise RetrievalError("embedding_unavailable")
        try:
            return self._embed(texts, query=query)
        finally:
            INFERENCE_SLOTS.release()

    def _embed(self, texts: list[str], *, query: bool = False) -> list[list[float]]:
        if self.model_digest() != revision(self.settings.embedding_revision):
            raise RetrievalError("embedding_revision_mismatch")
        inputs = [(QUERY_INSTRUCTION + text) if query else text for text in texts]
        try:
            with httpx.Client(trust_env=False, follow_redirects=False,
                              timeout=self.settings.embedding_timeout_seconds) as client:
                response = client.post(self.settings.embedding_url + "/api/embed", json={
                    "model": self.settings.embedding_model, "input": inputs, "truncate": False,
                    "keep_alive": "5m", "options": {"num_ctx": 8192},
                })
                response.raise_for_status()
                data: Any = response.json()["embeddings"]
            if not isinstance(data, list) or len(data) != len(inputs):
                raise RetrievalError("embedding_invalid")
            result = []
            for vector in data:
                if (not isinstance(vector, list) or len(vector) != self.settings.embedding_dimensions
                        or any(isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v) for v in vector)):
                    raise RetrievalError("embedding_invalid")
                # Stable norm: squaring a finite but very large value can overflow.
                length = math.hypot(*(float(v) for v in vector))
                if not math.isfinite(length) or length < 1e-12:
                    raise RetrievalError("embedding_invalid")
                result.append([float(v) / length for v in vector])
        except RetrievalError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError):
            raise RetrievalError("embedding_unavailable") from None
        # A locally retagged model must not silently populate a previous embedding space.
        if self.model_digest() != revision(self.settings.embedding_revision):
            raise RetrievalError("embedding_revision_mismatch")
        return result
