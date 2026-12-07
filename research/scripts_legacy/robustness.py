"""Are engine-verified reasons stable? Compare causal reasons at two search depths.

usage: python scripts/robustness.py --data DIR --modern PATH [--n 30]
"""
import argparse
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd  # noqa: E402

from nnue_explain.causal import causal_reasons  # noqa: E402
from nnue_explain.engines import ModernEngine  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--n", type=int, default=30)
ap.add_argument("--low", type=int, default=40_000)
ap.add_argument("--high", type=int, default=160_000)
a = ap.parse_args()
eng = ModernEngine(a.modern)
cls = pd.read_csv(os.path.join(a.data, "out", "classification_150000.csv"))
pool = cls[(cls.kind == "complicated") & (cls.gap_cp >= 50)]
picked = random.Random(5).sample(list(pool.itertuples()), min(a.n, len(pool)))
rows = []
for r in picked:
    lines = eng.search(r.fen, nodes=150_000, multipv=2)
    if len(lines) < 2:
        continue
    lo = causal_reasons(eng, r.fen, lines[0].move, lines[1].move, nodes=a.low)
    hi = causal_reasons(eng, r.fen, lines[0].move, lines[1].move, nodes=a.high)
    if lo["practically_equal"] or hi["practically_equal"]:
        rows.append(dict(eq=True))
        continue
    kl = [(k["square"], k["relation"]) for k in lo["key_pieces"]]
    kh = [(k["square"], k["relation"]) for k in hi["key_pieces"]]
    rows.append(dict(eq=False, both_empty=not kl and not kh,
                     top_same=bool(kl and kh and kl[0] == kh[0]),
                     top_low_in_high=bool(kl and kl[0] in kh),
                     overlap=len(set(kl) & set(kh)) / max(1, len(set(kl) | set(kh))),
                     square_same=(lo["moved_piece"]["next_best_square"] or {}).get("move")
                     == (hi["moved_piece"]["next_best_square"] or {}).get("move")))
    print(rows[-1], flush=True)
D = pd.DataFrame(rows)
E = D[~D.eq]
res = dict(n=len(D), equal_at_some_depth=round(float(D.eq.mean()), 2),
           top_piece_identical=round(float(E.top_same.mean()), 2),
           top_piece_low_found_at_high=round(float(E.top_low_in_high.mean()), 2),
           mean_jaccard_overlap=round(float(E.overlap.mean()), 2),
           next_best_square_identical=round(float(E.square_same.mean()), 2),
           no_key_piece_both=round(float(E.both_empty.mean()), 2))
print(json.dumps(res, indent=1))
with open(os.path.join(a.data, "out", "robustness.json"), "w") as fh:
    json.dump(res, fh, indent=1)
eng.close()
