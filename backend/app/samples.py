"""The prepared sample document set.

A small, fixed set of internal policy and SOP documents for a fictional
company, so a visitor can try Compass in one click without uploading
anything. The files live next to this module in sample_docs/.
"""

from pathlib import Path

_SAMPLE_DIR = Path(__file__).parent / "sample_docs"

# Filenames in display order. These are what a visitor sees in the
# document list and in citations, so we keep them readable.
SAMPLE_FILENAMES = [
    "employee-handbook.md",
    "information-security-policy.md",
    "onboarding-sop.md",
]


def load_samples() -> list[tuple[str, bytes]]:
    """Return (filename, raw bytes) for each sample document."""
    return [
        (name, (_SAMPLE_DIR / name).read_bytes()) for name in SAMPLE_FILENAMES
    ]
