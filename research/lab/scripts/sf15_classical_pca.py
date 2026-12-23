"""Phase 5b: PCA of Stockfish 15.1's HANDCRAFTED evaluation terms.

Question: if the NNUE network is a black box, does the old classical evaluation (named terms: mobility, king safety,
threats, passed pawns, space, ...) give (1) interpretable principal components, (2) a better signal for puzzle themes,
and (3) term CHANGES along the solution that match the theme (e.g. a fork shows up as "Threats")?

Same data, split and labels as representation_experiments.py (research split, 3,000 puzzles, seed 7, 80/20).
usage: python lab/scripts/sf15_classical_pca.py --out ../benchmarks/sf15_classical_pca.json
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.decomposition import PCA  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

from lab.features import board_vector, nnue_vectors  # noqa: E402
from cu.engine import find_stockfish  # noqa: E402

SF15 = "/home/claude/engines/sf15/src/stockfish"
TERMS = ["Material", "Imbalance", "Pawns", "Knights", "Bishops", "Rooks", "Queens",
         "Mobility", "King safety", "Threats", "Passed", "Space", "Winnable"]
MOTIFS = ["fork", "pin", "deflection", "discoveredAttack", "hangingPiece", "quietMove", "sacrifice", "defensiveMove"]


def _vectors(fens):
    from nnue_explain.engines import ClassicalEngine
    eng = ClassicalEngine(SF15)
    out = []
    for fen in fens:
        b = chess.Board(fen)
        tr = eng.trace(fen)
        v = []
        sgn = 1 if b.turn == chess.WHITE else -1
        for t in TERMS:
            d = tr.terms.get(t, {}) if tr.terms else {}
            us = "w" if b.turn == chess.WHITE else "b"
            th = "b" if us == "w" else "w"
            for k in (f"{us}_mg", f"{us}_eg", f"{th}_mg", f"{th}_eg"):   # side-to-move perspective
                x = d.get(k)
                v.append(np.nan if x is None else x)
            for k in ("t_mg", "t_eg"):
                x = d.get(k)
                v.append(np.nan if x is None else sgn * x)
        out.append(v)
    eng.close()
    return out


def names():
    n = []
    for t in TERMS:
        n += [f"{t}|us_mg", f"{t}|us_eg", f"{t}|them_mg", f"{t}|them_eg", f"{t}|net_mg", f"{t}|net_eg"]
    return n


def classical(fens, workers=4):
    chunks = [fens[i::workers] for i in range(workers)]
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_vectors, chunks))
    out = [None] * len(fens)
    for w, r in enumerate(res):
        for j, v in enumerate(r):
            out[w + j * workers] = v
    return np.array(out, dtype=float)


def end_fen(p):
    b = chess.Board(p["fen"])
    for u in p["solution"]:
        b.push(chess.Move.from_uci(u))
    # back to the solver's perspective: if the opponent is to move, evaluate from the solver's side by flipping sign later
    return b.fen()


def auc_table(Z, fit, hold, Y, labels):
    out = {}
    for j, t in enumerate(labels):
        y = Y[:, j]
        if y[fit].sum() < 10 or y[hold].sum() < 5:
            continue
        m = LogisticRegression(max_iter=2000, class_weight="balanced", C=0.5).fit(Z[fit], y[fit])
        out[t] = round(float(roc_auc_score(y[hold], m.predict_proba(Z[hold])[:, 1])), 3)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default=os.path.join(os.path.dirname(__file__), "..", "..", "..", "benchmarks", "puzzles"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    P = [json.loads(l) for l in open(os.path.join(a.puzzles, "research.jsonl"))]
    n = len(P)
    rng = np.random.RandomState(a.seed)
    idx = rng.permutation(n)
    fit, hold = idx[: int(0.8 * n)], idx[int(0.8 * n):]
    fens = [p["fen"] for p in P]
    t0 = time.perf_counter()
    Xc = classical(fens)
    t_c = (time.perf_counter() - t0) / n
    # end of the known solution; flip the end vector to the solver's perspective when the opponent is to move
    ends = [end_fen(p) for p in P]
    Xe = classical(ends)
    flip = np.array([chess.Board(e).turn != chess.Board(f).turn for e, f in zip(ends, fens)])
    nm = names()
    Xe_s = Xe.copy()
    for i in np.where(flip)[0]:
        v = Xe[i].reshape(len(TERMS), 6)
        Xe_s[i] = np.hstack([v[:, 2:4], v[:, 0:2], -v[:, 4:6]]).ravel()
    D = Xe_s - Xc
    Xb = np.array([board_vector(f)[1] for f in fens])
    Xn = nnue_vectors(find_stockfish(), fens)

    def std(X):
        X = np.nan_to_num(X)
        s = StandardScaler().fit(X[fit])
        Z = s.transform(X)
        Z[:, s.scale_ < 1e-9] = 0
        return Z

    Zc, Zd, Zb, Zn = std(Xc), std(D), std(Xb), std(Xn)
    themes = [set(p["gt_themes"]) for p in P]
    counts = {}
    for t in themes:
        for x in t:
            counts[x] = counts.get(x, 0) + 1
    labels = sorted([t for t, c in counts.items() if c >= 60 and t not in {"short", "long", "veryLong", "oneMove"}])
    Y = np.array([[int(t in th) for t in labels] for th in themes])

    # 1 PCA of the classical terms
    pca = PCA().fit(Zc[fit])
    cum = np.cumsum(pca.explained_variance_ratio_)
    # stability: split the fit set in halves, match components by |cos|
    h1, h2 = fit[: len(fit) // 2], fit[len(fit) // 2:]
    A, B = PCA(8).fit(Zc[h1]).components_, PCA(8).fit(Zc[h2]).components_
    from scipy.optimize import linear_sum_assignment
    Cm = np.abs(A @ B.T)
    r, c = linear_sum_assignment(-Cm)
    stab = [round(float(Cm[i, j]), 2) for i, j in zip(r, c)]
    p6 = PCA(6).fit(Zc[fit])
    S = p6.transform(Zc)
    comps = []
    for k in range(6):
        load = p6.components_[k]
        top = np.argsort(-np.abs(load))[:5]
        cors = {t: float(np.corrcoef(S[hold, k], Y[hold, j])[0, 1]) for j, t in enumerate(labels) if Y[hold, j].std() > 0}
        best = sorted(cors.items(), key=lambda x: -abs(x[1]))[:2]
        comps.append(dict(pc=k + 1, var=round(float(p6.explained_variance_ratio_[k]), 3), stability=stab[k],
                          top_loadings=[(nm[i], round(float(load[i]), 2)) for i in top],
                          strongest_theme=[(t, round(v, 2)) for t, v in best]))

    # 2 theme prediction (same protocol as Phase 5)
    reps = {"board (101)": Zb, "sf15 terms static (78)": Zc, "sf15 PCA10": PCA(10).fit(Zc[fit]).transform(Zc),
            "nnue PCA32": PCA(32, random_state=0).fit(Zn[fit]).transform(Zn),
            "sf15 term change along solution (78)": Zd, "board + sf15 static": np.hstack([Zb, Zc])}
    results = {}
    for k, Z in reps.items():
        t = auc_table(Z, fit, hold, Y, labels)
        results[k] = dict(macro_auc=round(float(np.mean(list(t.values()))), 3),
                          motif_auc=round(float(np.mean([t[m] for m in MOTIFS if m in t])), 3), per_theme=t)

    # 3 which single term CHANGE goes with which theme (held-out AUC of the raw net delta, sign chosen on fit)
    net_cols = [i for i, s in enumerate(nm) if "|net_" in s]
    term_theme = {}
    for j, t in enumerate(labels):
        y = Y[:, j]
        if y[hold].sum() < 5:
            continue
        best = []
        for i in net_cols:
            x = np.nan_to_num(D[:, i])
            if x[fit].std() == 0:
                continue
            sgn = 1 if roc_auc_score(y[fit], x[fit]) >= 0.5 else -1
            best.append((nm[i], sgn, round(float(roc_auc_score(y[hold], sgn * x[hold])), 3)))
        best.sort(key=lambda z: -z[2])
        term_theme[t] = [dict(term=b[0], direction="+" if b[1] > 0 else "-", auc=b[2]) for b in best[:2]]

    rep = dict(n=n, fit=len(fit), held_out=len(hold), labels=labels, cost_s_per_position=round(t_c, 4),
               missing_terms_share=round(float(np.isnan(Xc).mean()), 3),
               pca=dict(dims=Zc.shape[1], comps_80=int(np.searchsorted(cum, .8) + 1),
                        comps_90=int(np.searchsorted(cum, .9) + 1), first6=comps, split_half_stability=stab),
               theme_prediction=results, term_change_vs_theme=term_theme)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(rep, open(a.out, "w"), indent=1)
    print(json.dumps({k: (v["macro_auc"], v["motif_auc"]) for k, v in results.items()}, indent=1))
    for c in comps:
        print(c)
    for t, v in term_theme.items():
        print(t, v)


if __name__ == "__main__":
    main()
