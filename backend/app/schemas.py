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
    # The standalone query we retrieved on, set only when the history-aware
    # rewrite changed the question. The UI shows it so a follow-up's
    # interpretation is visible. Null when the question needed no rewrite.
    interpreted_question: str | None = None


class DocumentSummary(BaseModel):
    filename: str
    chunks: int
