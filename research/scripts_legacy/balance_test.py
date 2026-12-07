"""(1) Do per-side piece-value sums follow the engine eval? (2) Can 'best balance after the move'
pick the engine's move among its top 5?

usage: python scripts/balance_test.py --data DIR --modern PATH [--n 60] [--m 40]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import pearsonr, spearmanr  # noqa: E402

from nnue_explain.balance import balance_sheet  # noqa: E402
from nnue_explain.engines import ModernEngine  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--n", type=int, default=60)
ap.add_argument("--m", type=int, default=40)
a = ap.parse_args()
eng = ModernEngine(a.modern)
cls = pd.read_csv(os.path.join(a.data, "out", "classification_150000.csv"))
pool = cls[(cls.kind != "simple:in_check") & (cls.score.abs() < 1500)].sample(frac=1, random_state=21)

rows = []
for i, r in enumerate(pool.head(a.n).itertuples(), 1):
    s = balance_sheet(eng, r.fen, nodes=60_000)
    rows.append(dict(eval=s["eval"], pending=s["pending_tactic"],
                     **{k: s[f"sum_{k}"]["diff"] for k in ("nominal", "static", "stm", "robust", "corrected")}))
    if i % 15 == 0:
        print(f"sums {i}/{a.n}", flush=True)
D = pd.DataFrame(rows)
out = {"sums_vs_eval": {}}
print("--- do the sums follow the engine eval? (n=%d)" % len(D))
for k in ("nominal", "static", "stm", "robust", "corrected"):
    rp, rs = pearsonr(D[k], D["eval"]).statistic, spearmanr(D[k], D["eval"]).statistic
    slope = float(np.polyfit(D[k], D["eval"], 1)[0])
    out["sums_vs_eval"][k] = dict(pearson=round(rp, 2), spearman=round(rs, 2), slope=round(slope, 2))
    print(f"  {k:10s} pearson {rp:+.2f}  spearman {rs:+.2f}  eval ~ {slope:.2f} x sum")

print("--- move choice by balance")
hits, ranks, rnd = [], [], []
for i, r in enumerate(pool.iloc[a.n:a.n + a.m].itertuples(), 1):
    b = chess.Board(r.fen)
    cands = eng.search(r.fen, nodes=600_000, multipv=5)
    if len(cands) < 3:
        continue
    bal = []
    for c in cands:
        bb = b.copy()
        bb.push(chess.Move.from_uci(c.move))
        if len(c.pv) > 1 and chess.Move.from_uci(c.pv[1]) in bb.legal_moves:
            bb.push(chess.Move.from_uci(c.pv[1]))        # after the opponent's best reply: our move again
        s = balance_sheet(eng, bb.fen(), nodes=40_000, check_vacancy=False)
        bal.append(s["sum_stm"]["diff"] if bb.turn == b.turn else -s["sum_stm"]["diff"])
    eng_scores = [c.score_cp_stm for c in cands]
    hits.append(int(np.argmax(bal) == 0))
    ranks.append(spearmanr(bal, eng_scores).statistic)
    rnd.append(1 / len(cands))
    if i % 10 == 0:
        print(f"moves {i}/{a.m}", flush=True)
out["move_choice"] = dict(n=len(hits), top1_agreement=round(float(np.mean(hits)), 2),
                          random_baseline=round(float(np.mean(rnd)), 2),
                          rank_corr=round(float(np.nanmean(ranks)), 2))
print(f"  balance picks the engine's move: {np.mean(hits):.2f} (random {np.mean(rnd):.2f}); "
      f"rank correlation with engine order {np.nanmean(ranks):+.2f}  n={len(hits)}")
with open(os.path.join(a.data, "out", "balance_test.json"), "w") as fh:
    json.dump(out, fh, indent=1)
eng.close()
