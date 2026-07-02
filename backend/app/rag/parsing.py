"""Pull plain text out of uploaded documents.

We support PDF, plain text, and Markdown. Each parser returns a list of
(page_number, text) pairs so page citations survive into retrieval. Text
formats have no pages, so they report page None.
"""

import io

from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".markdown"}


class UnsupportedFileType(Exception):
    pass


def is_supported(filename: str) -> bool:
    """Whether we can parse this filename, by extension. Checked before a
    file is read so an unsupported upload is rejected up front."""
    return filename.lower().endswith(tuple(SUPPORTED_EXTENSIONS))


def parse(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return _parse_pdf(data)
    if lower.endswith((".txt", ".md", ".markdown")):
        return _parse_text(data)
    raise UnsupportedFileType(
        f"We support PDF, TXT, and Markdown. Got: {filename}"
    )


def _parse_pdf(data: bytes) -> list[tuple[int | None, str]]:
    reader = PdfReader(io.BytesIO(data))
    pages: list[tuple[int | None, str]] = []
    for index, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((index, text))
    return pages


def _parse_text(data: bytes) -> list[tuple[int | None, str]]:
    text = data.decode("utf-8", errors="replace").strip()
    return [(None, text)] if text else []
