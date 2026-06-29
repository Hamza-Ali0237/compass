"""Request and response shapes for the API."""

from pydantic import BaseModel


class UploadResponse(BaseModel):
    filename: str
    pages: int
    chunks: int


class AskRequest(BaseModel):
    question: str


class Citation(BaseModel):
    id: int
    filename: str
    page: int | None
    section: str | None
    snippet: str
    score: float


class AskResponse(BaseModel):
    answer: str
    # True when the answer is backed by retrieved documents. False when
    # we short-circuited because nothing met the score threshold.
    grounded: bool
    citations: list[Citation]


class DocumentSummary(BaseModel):
    filename: str
    chunks: int
