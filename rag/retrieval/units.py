import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Unit:
    id: str
    chunk_id: str
    ordinal: int
    start: int
    end: int
    text: str


def split_units(chunk_id: str, text: str, max_bytes: int = 4096) -> list[Unit]:
    """Bound UTF-8 bytes without cutting code points. Exact spans, not model-token estimates."""
    units: list[Unit] = []
    start, used = 0, 0
    for offset, char in enumerate(text):
        width = len(char.encode("utf-8"))
        if used + width > max_bytes:
            piece = text[start:offset]
            if piece.strip():
                identity = hashlib.sha256(f"{chunk_id}:{start}:{offset}".encode()).hexdigest()
                units.append(Unit(identity, chunk_id, len(units), start, offset, piece))
            start, used = offset, 0
        used += width
    if text[start:].strip():
        identity = hashlib.sha256(f"{chunk_id}:{start}:{len(text)}".encode()).hexdigest()
        units.append(Unit(identity, chunk_id, len(units), start, len(text), text[start:]))
    return units


def fuse(lexical: list[str], dense: list[str], limit: int, k: int = 60) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranking in (lexical, dense):
        for rank, identity in enumerate(dict.fromkeys(ranking), 1):
            scores[identity] = scores.get(identity, 0) + 1 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:limit]
