"""Isolated parser child. Only safe error codes are emitted; document text is never logged."""

import argparse
import json
import sys
from pathlib import Path

from rag.ingestion.errors import ParseFailure
from rag.ingestion.parser import parse_document


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kind", choices=["pdf", "txt", "md"], required=True)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--version-id", required=True)
    parser.add_argument("--max-pages", type=int, required=True)
    parser.add_argument("--max-chars", type=int, required=True)
    parser.add_argument("--chunk-tokens", type=int, required=True)
    args = parser.parse_args()
    if sys.platform != "win32":
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
        resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024 * 1024, 1024 * 1024 * 1024))
    try:
        document = parse_document(
            args.input, args.kind, args.source_id, args.version_id,
            max_pages=args.max_pages, max_chars=args.max_chars, chunk_tokens=args.chunk_tokens,
        )
        result = document.model_dump_json()
    except ParseFailure as exc:
        result = json.dumps({"error_code": exc.code})
    except Exception:
        result = json.dumps({"error_code": "parse_failed"})
    args.output.write_text(result, encoding="utf-8")


if __name__ == "__main__":
    main()
