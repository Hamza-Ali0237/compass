"""Build the README hero and the Upwork portfolio cover, in 16:9 and 4:3.

    python docs/images/build_covers.py

Writes the HTML pages and renders them to PNG with the render-visual skill
(headless Chrome, theme "blueprint", which is the closest match to the app's
navy and steel-blue palette). The only picture is a real screenshot
(02-cited-answer.png, made by capture-screenshots.mjs). Every number on a cover
is read from backend/eval/results.json here, never typed.

Needs the skill installed at ~/.claude/skills/render-visual (or set
RENDER_VISUAL), and the screenshots already captured.
"""

import json
import os
import subprocess
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SKILL = Path(os.environ.get("RENDER_VISUAL", Path.home() / ".claude/skills/render-visual"))
THEME = "blueprint"
SCREENSHOT = "02-cited-answer.png"

SIZES = {"16x9": (1920, 1080), "4x3": (1600, 1200)}
COPY = {
    "readme-hero": {
        "kicker": "Compass · Grounded document Q&amp;A",
        "h1": 'Ask your documents.<br>Get answers you <span class="accent">can check</span>.',
        "sub": "Upload PDF, text or Markdown. Every answer cites its passage, and when the documents "
               "do not cover a question, Compass is built to say so.",
    },
    "upwork-cover": {
        "kicker": "RAG chatbot · built on your documents",
        "h1": 'A chatbot that answers from <span class="accent">your documents</span>.',
        "sub": "Cited answers, honest refusals, and the evaluation to back them, measured on held-out questions.",
    },
}


def numbers() -> dict:
    res = json.loads((ROOT / "backend/eval/results.json").read_text())
    ho = res["retrieval"]["heldout"]
    best, dense = ho["hybrid_rerank"]["recall@5"], ho["dense"]["recall@5"]
    return {
        "best": f"{best['k']}/{best['n']}",
        "dense": f"{dense['k']}/{dense['n']}",
        "docs": len(res["corpus"]["documents"]),
        "questions": res["split"]["dev"] + res["split"]["heldout"],
    }


def page(kind: str, ratio: str, n: dict) -> str:
    w, h = SIZES[ratio]
    c = COPY[kind]
    wide = ratio == "16x9"
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {{ width: {w}px; height: {h}px; overflow: hidden; position: relative;
    background: var(--ground); color: var(--ink); font-family: var(--font-display); margin: 0; }}
  * {{ box-sizing: border-box; }}
  .glow {{ position: absolute; border-radius: 999px; filter: blur(160px); opacity: var(--glow-opacity); }}
  .g1 {{ width: 760px; height: 760px; top: -320px; left: -160px; background: var(--glow1); }}
  .g2 {{ width: 700px; height: 700px; bottom: -360px; right: -180px; background: var(--glow2); }}
  .dots {{ position: absolute; inset: 0; background-image: radial-gradient(circle at 1px 1px, var(--dot) 1px, transparent 0);
    background-size: 34px 34px; -webkit-mask-image: radial-gradient(ellipse 80% 75% at 45% 40%, #000 40%, transparent 100%); }}
  .wrap {{ position: relative; height: 100%; padding: {"84px 100px" if wide else "76px 90px"};
    display: flex; flex-direction: {"row" if wide else "column"}; gap: {"70px" if wide else "44px"}; }}
  .text {{ {"width: 760px; flex: none;" if wide else ""} display: flex; flex-direction: column; }}
  .kicker {{ font: 500 {"21px" if wide else "22px"} var(--font-mono); color: var(--ink-faint); letter-spacing: 0.06em; text-transform: uppercase; }}
  h1 {{ margin: {"34px 0 0" if wide else "26px 0 0"}; font-size: {"84px" if wide else "78px"}; line-height: 1.04;
    font-weight: 600; letter-spacing: -0.03em; }}
  h1 .accent {{ background: var(--grad); -webkit-background-clip: text; background-clip: text; color: transparent; }}
  .sub {{ margin-top: 30px; font-size: {"29px" if wide else "28px"}; line-height: 1.4; color: var(--ink-dim); max-width: {"700px" if wide else "1300px"}; }}
  .chips {{ margin-top: {"auto" if wide else "28px"}; display: flex; flex-wrap: wrap; gap: 14px; }}
  .chip {{ border: 1px solid var(--line); background: var(--surface); border-radius: 14px; padding: 14px 20px;
    font: 500 {"21px" if wide else "22px"} var(--font-mono); color: var(--ink-dim); }}
  .chip b {{ color: var(--a1); font-weight: 600; }}
  .shot {{ {"flex: 1; min-height: 0;" if wide else "flex: 1; min-height: 0;"} border: 1px solid var(--line);
    border-radius: 22px; overflow: hidden; background: var(--surface); display: flex; flex-direction: column;
    box-shadow: var(--shadow); }}
  .bar {{ flex: none; height: 46px; display: flex; align-items: center; gap: 10px; padding: 0 20px;
    border-bottom: 1px solid var(--line); }}
  .bar i {{ width: 13px; height: 13px; border-radius: 50%; background: var(--line); }}
  .view {{ flex: 1; min-height: 0; overflow: hidden; }}
  .view img {{ width: 100%; display: block; }}
  .foot {{ position: absolute; left: {"100px" if wide else "90px"}; right: {"100px" if wide else "90px"}; bottom: 34px;
    display: flex; justify-content: space-between; font: 500 19px var(--font-mono); color: var(--ink-faint); }}
</style>
<link rel="stylesheet" href="./{THEME}.css" />
</head>
<body>
  <div class="glow g1"></div><div class="glow g2"></div><div class="dots"></div>
  <div class="wrap">
    <div class="text">
      <div class="kicker">{c["kicker"]}</div>
      <h1>{c["h1"]}</h1>
      <div class="sub">{escape(c["sub"], quote=False)}</div>
      <div class="chips">
        <div class="chip"><b>{n["best"]}</b> recall@5, held-out</div>
        <div class="chip"><b>{n["dense"]}</b> for dense search alone</div>
        <div class="chip"><b>{n["docs"]}</b> public documents, <b>{n["questions"]}</b> questions</div>
      </div>
    </div>
    <div class="shot">
      <div class="bar"><i></i><i></i><i></i></div>
      <div class="view"><img src="./{SCREENSHOT}" alt="A cited answer in Compass" /></div>
    </div>
  </div>
  <div class="foot"><span>Humza Ali · Struoware</span><span>Figures: backend/eval/results.json</span></div>
</body>
</html>
"""


def main() -> None:
    if not (HERE / SCREENSHOT).exists():
        sys.exit(f"{SCREENSHOT} is missing. Capture the screenshots first.")
    n = numbers()
    for kind in COPY:
        for ratio in SIZES:
            html = HERE / f"{kind}-{ratio}.html"
            png = HERE / f"{kind}-{ratio}.png"
            html.write_text(page(kind, ratio, n))
            out = subprocess.run(
                ["node", str(SKILL / "scripts/render.mjs"), str(html), str(png),
                 "--theme", THEME, "--scale", "1"],
                capture_output=True, text=True,
            )
            print(out.stdout.strip() or out.stderr.strip())
            if out.returncode:
                sys.exit(out.returncode)


if __name__ == "__main__":
    main()
