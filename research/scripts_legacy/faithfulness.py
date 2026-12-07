"""Counterfactual faithfulness test - the engine, not an LLM, decides if a reason is real.

For complicated positions where one move (M1) is clearly better than the 2nd (M2):
  ground truth: remove each piece (one at a time, legal positions only), re-search
                M1 and M2 from a cleared hash, and measure how much M1's advantage
                changes:  importance_i = gap_original - gap_without_piece_i
  claims:       each method ranks the pieces by how much they matter for "M1 > M2".
                  * explainer   - |NNUE piece value at end of best line - end of 2nd line|
                  * material    - |NNUE piece value at the root| (big pieces matter)
                  * proximity   - closeness to M1's destination square
                  * random
Scores (per method, with bootstrap 95% CI over positions):
  precision@1 - the method's #1 piece really matters (|importance| >= threshold)
  hit@3       - the truly most important piece is in the method's top 3
  spearman    - rank correlation between claimed and true importance

The moving pieces of M1 and M2 cannot be removed (the move would vanish), so they
are excluded from the test - claims about them need a different test (see roadmap).

usage: python scripts/faithfulness.py --data DIR --modern PATH [--n 80] [--nodes 80000]
"""
import argparse
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402

from nnue_explain.attribution import piece_deltas  # noqa: E402
from nnue_explain.engines import ModernEngine  # noqa: E402
from nnue_explain.variation import quiet_endpoint  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--n", type=int, default=80)
ap.add_argument("--nodes", type=int, default=80_000)
ap.add_argument("--min-gap", type=int, default=50)
ap.add_argument("--seed", type=int, default=11)
a = ap.parse_args()
t0 = time.time()
CLIP = 1500


def log(*x):
    print(f"[{time.time()-t0:5.0f}s]", *x, flush=True)


eng = ModernEngine(a.modern)
cls = pd.read_csv(os.path.join(a.data, "out", "classification_150000.csv"))
pool = cls[(cls.kind == "complicated") & (cls.gap_cp >= a.min_gap)]
rng = random.Random(a.seed)
picked = rng.sample(list(pool.itertuples()), min(a.n, len(pool)))
log(f"{len(picked)} positions (complicated, best beats 2nd by >= {a.min_gap} cp)")


def gap(board, m1, m2, nodes):
    s1 = max(-CLIP, min(CLIP, eng.search_move(board, m1, nodes)))
    s2 = max(-CLIP, min(CLIP, eng.search_move(board, m2, nodes)))
    return s1 - s2


rows, per_pos = [], []
for k, r in enumerate(picked, 1):
    root = chess.Board(r.fen)
    lines = eng.search(r.fen, nodes=150_000, multipv=2)
    if len(lines) < 2:
        continue
    m1, m2 = lines[0].move, lines[1].move
    g0 = gap(root, m1, m2, a.nodes)
    noise = abs(g0 - gap(root, m1, m2, a.nodes + 7919))   # node-count perturbation = search noise
    if g0 < a.min_gap / 2:
        continue
    # explainer claims (piece value deltas between the quiet ends of the two lines)
    l1 = lines[0].pv[:quiet_endpoint(root, lines[0].pv)]
    l2 = lines[1].pv[:quiet_endpoint(root, lines[1].pv)]
    deltas = {p.root_square: p for p in piece_deltas(eng, root, l1, l2)}
    root_vals = eng.piece_values(r.fen)
    mv1, mv2 = chess.Move.from_uci(m1), chess.Move.from_uci(m2)
    excluded = {mv1.from_square, mv2.from_square}
    for sq, pc in root.piece_map().items():
        if pc.piece_type == chess.KING or sq in excluded:
            continue
        b = root.copy(stack=False)
        b.remove_piece_at(sq)
        b.castling_rights = b.clean_castling_rights()   # a removed rook takes its castling right with it
        b.clear_stack()
        if not b.is_valid() or mv1 not in b.legal_moves or mv2 not in b.legal_moves:
            continue
        gi = gap(b, m1, m2, a.nodes)
        name = chess.square_name(sq)
        d = deltas.get(name)
        rows.append(dict(
            pos=k, fen=r.fen, m1=m1, m2=m2, gap0=g0, noise=noise, square=name, piece=pc.symbol(),
            ours=pc.color == root.turn, importance=g0 - gi,
            explainer=abs(d.delta) if d else 0.0,
            material=abs(root_vals.get(name, 0.0)),
            proximity=-chess.square_distance(sq, mv1.to_square),
        ))
    if k % 10 == 0:
        log(f"{k}/{len(picked)} positions, {len(rows)} piece removals")

D = pd.DataFrame(rows)
os.makedirs(os.path.join(a.data, "out"), exist_ok=True)
D.to_csv(os.path.join(a.data, "out", "faithfulness_rows.csv"), index=False)
noise_floor = float(D.groupby("pos").noise.first().median())
THR = max(30.0, 2 * noise_floor)
log(f"median search noise {noise_floor:.0f} cp -> 'really matters' threshold = {THR:.0f} cp")

rs = np.random.default_rng(a.seed)
methods = ["explainer", "material", "proximity", "random"]
res = {m: dict(p1=[], h3=[], sp=[]) for m in methods}
keyshare = []
for pos, g in D.groupby("pos"):
    if len(g) < 4:
        continue
    keyshare.append(float((g.importance.abs() >= np.maximum(THR, 0.5 * g.gap0)).mean()))
    imp = g.importance.abs().to_numpy()
    # a real reason: removing the piece wipes out at least half of M1's advantage
    real = imp >= np.maximum(THR, 0.5 * g.gap0.to_numpy())
    true_top = int(np.argmax(imp))
    for m in methods:
        s = rs.random(len(g)) if m == "random" else g[m].to_numpy(float) + rs.random(len(g)) * 1e-9
        order = np.argsort(-s)
        res[m]["p1"].append(float(real[order[0]]))
        if real.any():
            res[m]["h3"].append(float(true_top in order[:3]))
        if np.std(s) > 0 and np.std(imp) > 0:
            res[m]["sp"].append(spearmanr(s, imp).statistic)


def ci(v):
    v = np.array(v, float)
    b = [rs.choice(v, len(v)).mean() for _ in range(2000)]
    return round(float(v.mean()), 2), [round(float(np.percentile(b, 2.5)), 2), round(float(np.percentile(b, 97.5)), 2)]


summary = {"positions": int(D.pos.nunique()), "removals": len(D), "threshold_cp": THR,
           "share_of_pieces_that_really_matter": round(float(np.mean(keyshare)), 2)}
log(f"positions={summary['positions']} removals={summary['removals']} "
    f"share of pieces that really matter={summary['share_of_pieces_that_really_matter']}")
for m in methods:
    summary[m] = {k: ci(v) for k, v in res[m].items()}
    s = summary[m]
    log(f"{m:10s} precision@1 {s['p1'][0]:.2f} {s['p1'][1]}   hit@3 {s['h3'][0]:.2f} {s['h3'][1]}   "
        f"spearman {s['sp'][0]:+.2f} {s['sp'][1]}")
summary["note"] = "moving pieces excluded; importance = gap drop when the piece is removed"
with open(os.path.join(a.data, "out", "faithfulness.json"), "w") as fh:
    json.dump(summary, fh, indent=1)
log("done")
eng.close()
