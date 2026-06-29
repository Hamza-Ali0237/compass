"""Split parsed text into overlapping chunks.

A small recursive splitter. We try to break on the largest natural
boundary that keeps a chunk under the size limit (paragraphs, then
lines, then sentences, then raw characters), then add a character
overlap between neighbours so context is not cut mid-thought.
"""

import re
from dataclasses import dataclass

# Separators tried in order, from coarsest to finest.
_SEPARATORS = ["\n\n", "\n", ". ", " ", ""]

# A Markdown heading line, for example "## Paid Time Off". We capture the
# heading text so a chunk can name the section it came from. Trailing
# closing hashes (an optional Markdown style) are stripped.
_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*$")


@dataclass
class Chunk:
    text: str
    page: int | None
    # The nearest Markdown heading the chunk sits under, when the source
    # has headings. None for plain text or content before the first one.
    section: str | None
    index: int


def chunk_pages(
    pages: list[tuple[int | None, str]],
    chunk_size: int,
    chunk_overlap: int,
) -> list[Chunk]:
    """Chunk each page independently so page numbers stay accurate, and
    each section independently so a chunk never straddles two headings and
    can carry the heading it belongs to."""
    chunks: list[Chunk] = []
    for page, text in pages:
        for section, body in _sections(text):
            for piece in _split(body, chunk_size, chunk_overlap):
                chunks.append(
                    Chunk(text=piece, page=page, section=section, index=len(chunks))
                )
    return chunks


def _sections(text: str) -> list[tuple[str | None, str]]:
    """Split text into (heading, body) sections on Markdown headings. Text
    with no headings (plain text, most PDFs) returns a single section with
    heading None, so behaviour there is unchanged."""
    sections: list[tuple[str | None, str]] = []
    heading: str | None = None
    body: list[str] = []

    def flush() -> None:
        joined = "\n".join(body).strip()
        if joined:
            sections.append((heading, joined))

    for line in text.splitlines():
        match = _HEADING.match(line.strip())
        if match:
            flush()
            heading = match.group(1).strip()
            body = []
        else:
            body.append(line)
    flush()
    return sections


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
