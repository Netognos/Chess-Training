"""Calibrate the 'prevents a threat' tag.

Passing a move almost always costs something (the tempo), so 'eval(best) - eval(pass) >= 75 cp'
fires nearly everywhere. Here we measure the NORMAL cost of passing per game phase, and
define a threat as a pass cost clearly above that normal level:

    excess = T - median_T(phase),   prevents_threat if excess >= max(75, k * MAD(phase))

usage: python scripts/calibrate_threat.py --data DIR --modern PATH [--n 300]
Writes DIR/out/threat_calibration.json (read by VariationAnalyzer via load_threat_calibration).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nnue_explain.engines import MATE_CP, ModernEngine, sf_phase  # noqa: E402
from nnue_explain.variation import phase_band  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--n", type=int, default=300)
ap.add_argument("--nodes", type=int, default=150_000)
ap.add_argument("--k", type=float, default=2.0)
a = ap.parse_args()

eng = ModernEngine(a.modern)
cls = pd.read_csv(os.path.join(a.data, "out", "classification_150000.csv"))
pool = cls[(cls.kind == "complicated")].sample(min(a.n, (cls.kind == "complicated").sum()), random_state=3)
rows = []
for r in pool.itertuples():
    b = chess.Board(r.fen)
    if b.is_check() or abs(r.score) >= 1500:
        continue
    nb = b.copy()
    nb.push(chess.Move.null())
    t = eng.search(nb.fen(), nodes=a.nodes)
    if not t:
        continue
    pass_eval = -max(-MATE_CP, min(MATE_CP, t[0].score_cp_stm))
    rows.append(dict(band=phase_band(sf_phase(b)), T=r.score - pass_eval))
D = pd.DataFrame(rows)
D["T"] = D["T"].clip(-1500, 1500)
cal = {}
for band, g in D.groupby("band"):
    med = float(g["T"].median())
    mad = float((g["T"] - med).abs().median())
    cal[band] = dict(n=len(g), median_pass_cost=med, mad=mad,
                     threshold_excess=max(75.0, a.k * mad),
                     old_rule_fire_rate=round(float((g["T"] >= 75).mean()), 2),
                     new_rule_fire_rate=round(float((g["T"] - med >= max(75.0, a.k * mad)).mean()), 2))
    print(band, cal[band], flush=True)
with open(os.path.join(a.data, "out", "threat_calibration.json"), "w") as fh:
    json.dump(cal, fh, indent=1)
eng.close()
