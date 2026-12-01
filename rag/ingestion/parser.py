"""Canonical text elements and section-aware lexical chunks with source provenance."""

import re
from pathlib import Path
from typing import Any
from uuid import uuid4

import pymupdf
from markdown_it import MarkdownIt

from rag.ingestion.errors import ParseFailure
from shared.documents import Chunk, Document, Element


def lexical_spans(text: str) -> list[re.Match[str]]:
    # Long CJK/no-space words are bounded too; preserve original Unicode text and offsets.
    return list(re.finditer(r"\w{1,48}|[^\w\s]", text, re.UNICODE))


def parse_document(
    path: Path, kind: str, source_id: str, version_id: str, *,
    max_pages: int = 500, max_chars: int = 2_000_000, chunk_tokens: int = 400,
) -> Document:
    elements: list[Element] = []
    count = 0

    def add(text: str, **locator: Any) -> Element | None:
        nonlocal count
        text = text.strip()
        if not text:
            return None
        count += len(text)
        if count > max_chars or len(elements) >= 20_000:
            raise ParseFailure("content_limit")
        element = Element(id=f"e{len(elements) + 1:06d}", text=text, type="text", **locator)
        elements.append(element)
        return element

    if kind == "pdf":
        try:
            pdf_open: Any = pymupdf.open
            with pdf_open(path) as pdf:
                if pdf.needs_pass:
                    raise ParseFailure("encrypted_pdf")
                if len(pdf) > max_pages:
                    raise ParseFailure("page_limit")
                for index, page in enumerate(pdf):
                    blocks = page.get_text("blocks", sort=True)
                    text_blocks = [b for b in blocks if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()]
                    if not text_blocks and page.get_images():
                        raise ParseFailure("needs_ocr")
                    for block in text_blocks:
                        rect = page.rect
                        x0, y0, x1, y1 = (float(v) for v in block[:4])
                        bbox = [max(0.0, min(1.0, x0 / rect.width)),
                                max(0.0, min(1.0, y0 / rect.height)),
                                max(0.0, min(1.0, x1 / rect.width)),
                                max(0.0, min(1.0, y1 / rect.height))]
                        add(str(block[4]), page=index + 1, bbox=bbox)
        except ParseFailure:
            raise
        except Exception:
            raise ParseFailure("invalid_pdf") from None
    elif kind in {"txt", "md"}:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeError:
            raise ParseFailure("invalid_encoding") from None
        if len(text) > max_chars:
            raise ParseFailure("content_limit")
        if kind == "txt":
            line, cursor = 1, 0
            for match in re.finditer(r"\S[\s\S]*?(?=\r?\n[ \t]*\r?\n|\Z)", text):
                line += text.count("\n", cursor, match.start())
                add(match.group(), line_start=line)
                line += text.count("\n", match.start(), match.end())
                cursor = match.end()
        else:
            section: str | None = None
            heading = False
            for item in MarkdownIt("commonmark").parse(text):
                if item.type == "heading_open":
                    heading = True
                elif item.type == "heading_close":
                    heading = False
                elif item.type in {"inline", "fence", "code_block", "html_block"}:
                    if heading:
                        section = item.content.strip()[:255]
                    added = add(item.content, section=section, line_start=(item.map[0] + 1) if item.map else None)
                    if added is not None:
                        added.type = "heading" if heading else "code" if item.type in {"fence", "code_block"} else "text"
    else:
        raise ParseFailure("unsupported_type")
    if not elements or not any(lexical_spans(e.text) for e in elements):
        raise ParseFailure("empty_content")
    chunks: list[Chunk] = []
    for element in elements:
        spans = lexical_spans(element.text)
        for start in range(0, len(spans), chunk_tokens):
            end = min(start + chunk_tokens, len(spans))
            chunks.append(Chunk(
                id=str(uuid4()), ordinal=len(chunks), element_id=element.id,
                section=element.section, page=element.page, bbox=element.bbox,
                text=element.text[spans[start].start():spans[end - 1].end()],
                lexical_tokens=end - start,
            ))
            if len(chunks) > 10_000:
                raise ParseFailure("content_limit")
    return Document(source_id=source_id, version_id=version_id, elements=elements, chunks=chunks)
