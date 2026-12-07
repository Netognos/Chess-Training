"""How far does a quick glance (no lookahead) get, compared with the engine's dynamic value?

For N undecided positions: every non-king piece gets
  dynamic  - search value (remove + re-search), relative to its typical value for the material left
  glance   - hand-set static score (static_piece.glance)
  learned  - ridge model on the static features (grouped CV by position) - the best a glance can do
  nnue     - Stockfish's static per-piece values (network, no search)
Reported per method: Spearman with the dynamic value inside each position (median), and how often
it names the same worst and best non-pawn piece.

usage: python scripts/static_vs_dynamic.py --data DIR --modern PATH [--n 150]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402
from sklearn.linear_model import RidgeCV  # noqa: E402
from sklearn.model_selection import GroupKFold  # noqa: E402

from nnue_explain.coach import Curve, _npm  # noqa: E402
from nnue_explain.engines import ModernEngine  # noqa: E402
from nnue_explain.piece_value import dynamic_values  # noqa: E402
from nnue_explain.static_piece import glance, piece_features  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--n", type=int, default=150)
ap.add_argument("--nodes", type=int, default=60_000)
a = ap.parse_args()
eng = ModernEngine(a.modern)
curve = Curve(os.path.join(a.data, "out", "piece_value_curve.csv"))
cls = pd.read_csv(os.path.join(a.data, "out", "classification_150000.csv"))
pool = cls[(cls.kind != "simple:in_check") & (cls.score.abs() < 300)].sample(a.n, random_state=9)
rows = []
for i, r in enumerate(pool.itertuples(), 1):
    b = chess.Board(r.fen)
    nn = eng.piece_values(r.fen)
    npm = _npm(b)
    for v in dynamic_values(eng, r.fen, nodes=a.nodes)[1:]:
        sq = chess.parse_square(v["square"])
        pc = b.piece_at(sq)
        f = piece_features(b, sq)
        sign = 1 if pc.color == chess.WHITE else -1
        rows.append(dict(pos=i, fen=r.fen, square=v["square"], piece=v["piece"], side=v["side"],
                         dynamic=v["value_cp"] / curve.typical(v["piece"].upper(), npm),
                         glance=glance(f), nnue=sign * nn.get(v["square"], 0.0) * 100 / curve.typical(v["piece"].upper(), npm),
                         **f))
    if i % 25 == 0:
        print(f"{i}/{len(pool)}", flush=True)
D = pd.DataFrame(rows)
D.to_csv(os.path.join(a.data, "out", "static_vs_dynamic.csv"), index=False)

feat = ["attacked", "defended", "hanging", "attacked_by_cheaper", "our_move", "pinned", "mobility", "safe_moves",
        "trapped", "centrality", "enemy_half", "hits_king_zone", "defends_own", "attacks_enemy", "outpost",
        "open_file", "own_pawns_same_colour", "passed", "advanced", "blocked"]
X = pd.get_dummies(D[feat + ["piece"]].assign(piece=D.piece.str.upper()), columns=["piece"]).to_numpy(float)
y = D.dynamic.clip(-2, 3).to_numpy()
pred = np.zeros(len(D))
for tr, te in GroupKFold(5).split(X, y, D.pos):
    mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-6
    m = RidgeCV(alphas=np.logspace(-2, 3, 11)).fit((X[tr] - mu) / sd, y[tr])
    pred[te] = m.predict((X[te] - mu) / sd)
D["learned"] = pred

res = {}
for meth in ("glance", "learned", "nnue"):
    sp, worst, best = [], [], []
    for _, g in D[D.side == "ours"].groupby("pos"):
        np_ = g[g.piece.str.upper() != "P"]
        if len(g) >= 4:
            sp.append(spearmanr(g[meth], g.dynamic).statistic)
        if len(np_) >= 3:
            worst.append(np_[meth].idxmin() == np_.dynamic.idxmin())
            best.append(np_[meth].idxmax() == np_.dynamic.idxmax())
    res[meth] = dict(spearman=round(float(np.nanmedian(sp)), 2), same_worst=round(float(np.mean(worst)), 2),
                     same_best=round(float(np.mean(best)), 2))
    print(meth, res[meth])
rnd = []
for _, g in D[(D.side == "ours") & (D.piece.str.upper() != "P")].groupby("pos"):
    if len(g) >= 3:
        rnd.append(1 / len(g))
print("random baseline same_worst/best:", round(float(np.mean(rnd)), 2))
# where the glance is most wrong: lookahead matters
D["miss"] = D.learned - D.dynamic
print("looks bad, is good (lookahead rescues it):")
print(D.nsmallest(5, "miss")[["fen", "square", "piece", "learned", "dynamic", "safe_moves", "hanging"]].to_string(index=False))
print("looks good, is bad (lookahead loses it):")
print(D.nlargest(5, "miss")[["fen", "square", "piece", "learned", "dynamic", "safe_moves", "hanging"]].to_string(index=False))
eng.close()
