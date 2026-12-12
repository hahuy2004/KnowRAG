"""Inspect a preinstalled local model or explicitly initialize the versioned search index."""

import argparse
import json

from backend.retrieval.config import RetrievalError, index_name, space_id, space_metadata
from backend.retrieval.elastic import ElasticIndex
from backend.retrieval.embedding import OllamaEmbedding
from shared.common.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["probe", "init-index"])
    args = parser.parse_args()
    settings = get_settings()
    try:
        if args.action == "probe":
            # Enforce local-only before model inspection, even if digest has not yet been configured.
            probe_settings = settings.model_copy(update={"embedding_revision": "0" * 64})
            space_metadata(probe_settings)
            digest = OllamaEmbedding(settings).model_digest()
            print(json.dumps({"model": settings.embedding_model, "DA_EMBEDDING_REVISION": digest}))
        else:
            space_id(settings)
            vectors = OllamaEmbedding(settings).embed(["Synthetic model compatibility probe."])
            ElasticIndex(settings).initialize()
            print(json.dumps({"index": index_name(settings), "space_id": space_id(settings),
                              "dimensions": len(vectors[0])}))
    except RetrievalError as exc:
        raise SystemExit(exc.code) from None


if __name__ == "__main__":
    main()
