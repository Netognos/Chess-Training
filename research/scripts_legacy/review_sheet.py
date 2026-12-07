"""Make a blind-review sheet: N complicated positions with the system's explanation,
a Lichess analysis link per position and a rating line for the human reviewer.

usage: python scripts/review_sheet.py --data DIR --modern PATH --classical PATH [--n 6] [--out review.md]
"""
import argparse
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd  # noqa: E402

from nnue_explain.engines import ClassicalEngine, ModernEngine  # noqa: E402
from nnue_explain.explain import evidence_packet, template_explanation  # noqa: E402
from nnue_explain.variation import VariationAnalyzer, load_threat_calibration  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--classical", required=True)
ap.add_argument("--n", type=int, default=6)
ap.add_argument("--seed", type=int, default=21)
ap.add_argument("--out", default="review.md")
a = ap.parse_args()

cls = pd.read_csv(os.path.join(a.data, "out", "classification_150000.csv"))
pool = cls[(cls.kind == "complicated") & (cls.gap_cp >= 60)]
picked = random.Random(a.seed).sample(list(pool.itertuples()), min(a.n, len(pool)))
cal_path = os.path.join(a.data, "out", "threat_calibration.json")
modern, classical = ModernEngine(a.modern), ClassicalEngine(a.classical)
va = VariationAnalyzer(modern, classical, nodes=300_000,
                       threat_calibration=load_threat_calibration(cal_path) if os.path.exists(cal_path) else None)
out = ["# Explanation review sheet", "",
       "For each position: open the board, decide for yourself why the move is good, then rate the explanation.",
       "Ratings: **correct?** (yes / partly / no) and **useful?** (1-5). Note what is wrong or missing.", ""]
for i, r in enumerate(picked, 1):
    res = va.analyse(r.fen, multipv=3)
    pk = evidence_packet(res)
    side = "White" if " w " in r.fen else "Black"
    out += [f"## Position {i} ({side} to move)", "",
            f"FEN: `{r.fen}`", "",
            f"Board: https://lichess.org/analysis/standard/{r.fen.replace(' ', '_')}", "",
            f"**System explanation:** {template_explanation(pk)}", "",
            "- Correct? ____  Useful (1-5)? ____  Comment: ______________________", ""]
    print(f"position {i} done", flush=True)
with open(a.out, "w") as fh:
    fh.write("\n".join(out))
modern.close()
classical.close()
