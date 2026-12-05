"""Check that every evidence quote exists in the documents, using only the
parser and chunker (no embeddings, no retrieval). Run from backend/:

    python eval/check_questions.py

This validates the labels. It says nothing about how well the system does.
"""

import json
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent))

from app.config import settings  # noqa: E402
from app.rag.chunking import chunk_pages  # noqa: E402
from app.rag.parsing import parse  # noqa: E402


def norm(text: str) -> str:
    return " ".join(text.split())


def main() -> None:
    chunks: dict[str, list[str]] = {}
    sources = sorted((EVAL_DIR / "docs").iterdir()) + sorted(
        (EVAL_DIR.parent / "app" / "sample_docs").iterdir()
    )
    for path in sources:
        pages = parse(path.name, path.read_bytes())
        chunks[path.name] = [
            norm(c.text)
            for c in chunk_pages(pages, settings.chunk_size, settings.chunk_overlap)
        ]
    questions = json.loads((EVAL_DIR / "questions.json").read_text())
    questions += json.loads((EVAL_DIR / "questions_stress.json").read_text())
    questions += json.loads((EVAL_DIR / "questions_stress_samples.json").read_text())
    bad = [
        f"{q['id']} [{ev['doc']}]: {ev['quote'][:80]}"
        for q in questions
        for ev in q["evidence"]
        if not any(norm(ev["quote"]) in c for c in chunks.get(ev["doc"], []))
    ]
    if bad:
        sys.exit("Quotes not found in any chunk:\n" + "\n".join(bad))
    print(f"OK: {len(questions)} questions, all evidence quotes found.")


if __name__ == "__main__":
    main()
