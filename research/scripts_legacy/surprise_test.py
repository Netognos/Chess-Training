"""Do the engine's best lines revolve around 'surprise' pieces (dynamic value far from static value)?

For each position: our non-king pieces, involvement in the best line (moved / captured / freed / restricted
within 8 plies). Compare the involvement rate of the top-|surprise| piece with: a random piece, the
piece with the highest static value, the highest dynamic value, the worst static value.
usage: python scripts/surprise_test.py --data DIR --modern PATH [--n 120]
"""
import argparse
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from nnue_explain.engines import ModernEngine  # noqa: E402
from nnue_explain.surprise import involvement, static_vs_dynamic, value_change_involvement  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--n", type=int, default=120)
ap.add_argument("--nodes", type=int, default=80_000)
a = ap.parse_args()
eng = ModernEngine(a.modern)
cls = pd.read_csv(os.path.join(a.data, "out", "classification_150000.csv"))
pool = cls[(cls.kind == "complicated") & (cls.score.abs() < 600)].sample(a.n, random_state=9)
rng = random.Random(1)
rows, raw = [], []
for i, r in enumerate(pool.itertuples(), 1):
    b = chess.Board(r.fen)
    pieces = [p for p in static_vs_dynamic(eng, r.fen, nodes=a.nodes, tempo_check=True) if p["side"] == "ours"]
    if len(pieces) < 4:
        continue
    pv = eng.search(r.fen, nodes=300_000)[0].pv
    vc = value_change_involvement(eng, b, pv)
    inv = {p["square"]: (involvement(b, pv, chess.parse_square(p["square"])) is not None) or p["square"] in vc
           for p in pieces}
    for p in pieces:
        raw.append(dict(pos=i, **p, involved=inv[p["square"]]))
    pick = {
        "top |surprise|": max(pieces, key=lambda p: abs(p["surprise"])),
        "top positive surprise": max(pieces, key=lambda p: p["surprise"]),
        "top negative surprise": min(pieces, key=lambda p: p["surprise"]),
        "highest static value": max(pieces, key=lambda p: p["static_cp"]),
        "highest engine value": max(pieces, key=lambda p: p["dynamic_cp"]),
        "worst static (non-pawn)": min([p for p in pieces if p["piece"].upper() != "P"] or pieces,
                                       key=lambda p: p["static_cp"]),
        "random piece": rng.choice(pieces),
    }
    row = {k: inv[v["square"]] for k, v in pick.items()}
    row["base rate (any piece)"] = float(np.mean(list(inv.values())))
    rows.append(row)
    if i % 20 == 0:
        print(f"{i}/{len(pool)}", flush=True)
D = pd.DataFrame(rows)
rs = np.random.default_rng(0)
res = {}
for c in D.columns:
    v = D[c].astype(float).to_numpy()
    boot = [rs.choice(v, len(v)).mean() for _ in range(2000)]
    res[c] = [round(float(v.mean()), 2), round(float(np.percentile(boot, 2.5)), 2), round(float(np.percentile(boot, 97.5)), 2)]
    print(f"{c:28s} involved in best line: {res[c][0]:.2f}  (95% CI {res[c][1]:.2f}-{res[c][2]:.2f})")
res["n_positions"] = len(D)
pd.DataFrame(raw).to_csv(os.path.join(a.data, "out", "surprise_pieces_v2.csv"), index=False)
with open(os.path.join(a.data, "out", "surprise_test_v2.json"), "w") as fh:
    json.dump(res, fh, indent=1)
eng.close()
