"""Split parsed text into overlapping chunks.

A small recursive splitter. We try to break on the largest natural
boundary that keeps a chunk under the size limit (paragraphs, then
lines, then sentences, then raw characters), then add a character
overlap between neighbours so context is not cut mid-thought.
"""

from dataclasses import dataclass

# Separators tried in order, from coarsest to finest.
_SEPARATORS = ["\n\n", "\n", ". ", " ", ""]


@dataclass
class Chunk:
    text: str
    page: int | None
    index: int


def chunk_pages(
    pages: list[tuple[int | None, str]],
    chunk_size: int,
    chunk_overlap: int,
) -> list[Chunk]:
    """Chunk each page independently so page numbers stay accurate."""
    chunks: list[Chunk] = []
    for page, text in pages:
        for piece in _split(text, chunk_size, chunk_overlap):
            chunks.append(Chunk(text=piece, page=page, index=len(chunks)))
    return chunks


def _split(text: str, size: int, overlap: int) -> list[str]:
    pieces = _recursive_split(text, size, _SEPARATORS)
    return _merge_with_overlap(pieces, size, overlap)


def _recursive_split(text: str, size: int, separators: list[str]) -> list[str]:
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []

    separator = separators[0]
    rest = separators[1:]

    if separator == "":
        # No separator left: hard split on size.
        return [text[i : i + size] for i in range(0, len(text), size)]

    out: list[str] = []
    for part in text.split(separator):
        part = part.strip()
        if not part:
            continue
        if len(part) <= size:
            out.append(part)
        else:
            out.extend(_recursive_split(part, size, rest))
    return out


def _merge_with_overlap(pieces: list[str], size: int, overlap: int) -> list[str]:
    """Greedily pack pieces up to size, carrying an overlap tail forward."""
    merged: list[str] = []
    current = ""
    for piece in pieces:
        candidate = f"{current}\n{piece}".strip() if current else piece
        if len(candidate) <= size:
            current = candidate
            continue
        if current:
            merged.append(current)
        if overlap > 0 and current:
            tail = current[-overlap:]
            current = f"{tail}\n{piece}".strip()
        else:
            current = piece
        # A single piece can still exceed size after a hard split above,
        # so guard against that here.
        while len(current) > size:
            merged.append(current[:size])
            current = current[size - overlap if overlap else size :]
    if current:
        merged.append(current)
    return merged
