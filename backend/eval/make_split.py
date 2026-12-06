"""Split questions.json into dev and held-out, stratified by question type.

    python eval/make_split.py

The split is fixed by SEED and committed as eval/split.json. It is made
before any result on the expanded set exists. Held-out questions are never
used to choose a setting.
"""

import json
import math
import random
from pathlib import Path

SEED = 20260206
EVAL_DIR = Path(__file__).resolve().parent


def main() -> None:
    questions = json.loads((EVAL_DIR / "questions.json").read_text())
    strata: dict[tuple, list[str]] = {}
    for q in questions:
        strata.setdefault((q["answerable"], q["kind"]), []).append(q["id"])
    rng = random.Random(SEED)
    dev: list[str] = []
    held: list[str] = []
    for key in sorted(strata, key=str):
        ids = sorted(strata[key])
        rng.shuffle(ids)
        cut = math.ceil(len(ids) / 2)
        dev += ids[:cut]
        held += ids[cut:]
    out = {"seed": SEED, "dev": sorted(dev), "heldout": sorted(held)}
    (EVAL_DIR / "split.json").write_text(json.dumps(out, indent=2))
    print(f"dev {len(dev)}, held-out {len(held)}")


if __name__ == "__main__":
    main()
