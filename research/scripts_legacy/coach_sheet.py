"""Re-run the review positions with the v2 coach explainer; old explanation kept for comparison.

usage: python scripts/coach_sheet.py --modern PATH --sheet OLD_SHEET.md --curve CURVE.csv --out NEW.md
"""
import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nnue_explain.coach import coach, render_coach  # noqa: E402
from nnue_explain.engines import ModernEngine  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--modern", required=True)
ap.add_argument("--sheet", required=True)
ap.add_argument("--curve", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--only", default="")
ap.add_argument("--fsf", default="")
a = ap.parse_args()
old = open(a.sheet).read()
blocks = re.findall(r"## Position (\d+) \((.*?)\)\n\nFEN: `(.*?)`.*?\*\*System explanation:\*\* (.*?)\n", old, re.S)
eng = ModernEngine(a.modern)
fsf = None
if a.fsf:
    from nnue_explain.wall import FSF
    fsf = FSF(a.fsf)
out = ["# Explanation review sheet v2 (router + elimination + shared plan + piece values)", ""]
for num, side, fen, old_expl in blocks:
    if a.only and num not in a.only.split(","):
        continue
    t = time.time()
    r = coach(eng, fen, curve_path=a.curve, fsf=fsf)
    out += [f"## Position {num} ({side})", "", f"FEN: `{fen}`", "",
            f"Board: https://lichess.org/analysis/standard/{fen.replace(' ', '_')}", "",
            f"**Route:** {r['route']}", "", "**New explanation:**", "", "```", render_coach(r), "```", "",
            f"<details><summary>Old explanation</summary>\n\n{old_expl}\n\n</details>", ""]
    print(f"position {num}: {r['route']} ({time.time()-t:.0f}s)", flush=True)
with open(a.out, "w") as fh:
    fh.write("\n".join(out))
eng.close()
