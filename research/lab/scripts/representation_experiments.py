"""Phase 5: PCA and alternative representations, evaluated against an external label set.

Question: do PCA (or other reduced) representations of position features capture recurring tactical /
positional patterns better than the raw features, as measured by the Lichess themes of puzzles (labels
recomputed with Lichess's tagger, so they were not designed by us)?

Data: benchmarks/puzzles/research.jsonl (3,000 puzzles, disjoint from the benchmark test set).
      80% fit / 20% held out (fixed seed). The puzzle test set is NOT used here.

Representations (all standardised on the fit part only):
  board      101 board features          engine   20 engine features
  raw        board + engine (121)         pca10 / pca20 / pca90   PCA of raw (10, 20 comps, 90% variance)
  nnue_pca32 PCA(32) of 3072 NNUE first-layer activations
  ae16       16-unit bottleneck of an MLP autoencoder on raw
  umap10     UMAP(10) of raw (if umap-learn is installed)
  raw+nnue   raw concatenated with nnue_pca32

Evaluations:
  1. theme classification: one-vs-rest logistic regression per theme (themes with >= 60 positives), ROC-AUC and
     F1 on the held-out part; macro averages
  2. clustering: KMeans(12) on the held-out part, NMI/ARI vs the primary motif theme, silhouette
  3. kNN purity: share of the 10 nearest fit-neighbours with the same primary theme (held-out queries)
  4. redundancy: correlated feature pairs (|r| > 0.9) in raw; components needed for 80/90/95% variance
  5. interpretability: top loadings of PC1..PC5 and their strongest theme correlations (point-biserial)
  6. cost: seconds per position for each feature family

usage: python lab/scripts/representation_experiments.py --puzzles ../benchmarks/puzzles --out ../benchmarks/representations.json
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import numpy as np  # noqa: E402
from sklearn.cluster import KMeans  # noqa: E402
from sklearn.decomposition import PCA  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import (adjusted_rand_score, f1_score, normalized_mutual_info_score, roc_auc_score,  # noqa: E402
                             silhouette_score)
from sklearn.neighbors import NearestNeighbors  # noqa: E402
from sklearn.neural_network import MLPRegressor  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

from cu.engine import EnginePool, find_stockfish  # noqa: E402
from lab.evaluator import NON_MOTIF  # noqa: E402
from lab.features import ENGINE_FEATURES, board_vector, engine_vectors, nnue_vectors  # noqa: E402

PRIMARY_ORDER = ["mate", "fork", "pin", "skewer", "discoveredAttack", "deflection", "attraction", "trappedPiece",
                 "hangingPiece", "sacrifice", "promotion", "advancedPawn", "quietMove", "defensiveMove",
                 "capturingDefender", "xRayAttack", "intermezzo", "clearance", "interference"]


def primary(themes):
    for t in PRIMARY_ORDER:
        if t in themes:
            return t
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=None)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rng = np.random.RandomState(a.seed)
    P = [json.loads(l) for l in open(os.path.join(a.puzzles, "research.jsonl"))]
    fens = [p["fen"] for p in P]
    n = len(P)
    t0 = time.perf_counter()
    names, _ = board_vector(fens[0])
    Xb = np.array([board_vector(f)[1] for f in fens])
    t_board = (time.perf_counter() - t0) / n
    t0 = time.perf_counter()
    with EnginePool(cache_path=a.cache) as pool:
        Xe = engine_vectors(pool, fens)
    t_engine = (time.perf_counter() - t0) / n
    t0 = time.perf_counter()
    Xn = nnue_vectors(find_stockfish(), fens)
    t_nnue = (time.perf_counter() - t0) / n
    idx = rng.permutation(n)
    fit, hold = idx[: int(0.8 * n)], idx[int(0.8 * n):]
    raw = np.hstack([Xb, Xe])
    raw_names = names + ENGINE_FEATURES

    def std(X):
        s = StandardScaler().fit(X[fit])
        Z = s.transform(X)
        Z[:, s.scale_ < 1e-9] = 0
        return np.nan_to_num(Z)

    Zb, Ze, Zr, Zn = std(Xb), std(Xe), std(raw), std(Xn)
    reps = {"board": Zb, "engine": Ze, "raw": Zr}
    pca_full = PCA().fit(Zr[fit])
    cum = np.cumsum(pca_full.explained_variance_ratio_)
    k90 = int(np.searchsorted(cum, 0.90) + 1)
    for k in (10, 20, k90):
        p = PCA(k, random_state=0).fit(Zr[fit])
        reps[f"pca{k}" if k != k90 else "pca90"] = p.transform(Zr)
    pn = PCA(32, random_state=0).fit(Zn[fit])
    reps["nnue_pca32"] = pn.transform(Zn)
    reps["raw+nnue"] = np.hstack([Zr, reps["nnue_pca32"]])
    t0 = time.perf_counter()
    ae = MLPRegressor(hidden_layer_sizes=(64, 16, 64), max_iter=400, random_state=0, early_stopping=True).fit(Zr[fit], Zr[fit])
    W, B = ae.coefs_, ae.intercepts_
    h = np.maximum(0, Zr @ W[0] + B[0])
    reps["ae16"] = np.maximum(0, h @ W[1] + B[1])
    t_ae = time.perf_counter() - t0
    try:
        import umap  # noqa: F401
        u = umap.UMAP(n_components=10, random_state=0).fit(Zr[fit])
        reps["umap10"] = u.transform(Zr)
    except Exception as e:  # noqa: BLE001
        reps_note = f"umap unavailable: {e}"
    else:
        reps_note = "umap ok"
    # labels
    themes = [set(p["gt_themes"]) for p in P]
    counts = {}
    for t in themes:
        for x in t:
            counts[x] = counts.get(x, 0) + 1
    label_themes = sorted([t for t, c in counts.items() if c >= 60 and t not in {"short", "long", "veryLong", "oneMove"}])
    prim = np.array([primary(t) for t in themes])
    report = dict(n=n, fit=len(fit), held_out=len(hold), label_themes=label_themes,
                  theme_counts={t: counts[t] for t in label_themes}, notes=[reps_note],
                  cost_s_per_position=dict(board=round(t_board, 4), engine=round(t_engine, 4), nnue=round(t_nnue, 4),
                                           autoencoder_train_s=round(t_ae, 1)),
                  redundancy={}, interpretability={}, results={})
    # redundancy
    C = np.corrcoef(Zr[fit].T)
    C = np.nan_to_num(C)
    pairs = [(raw_names[i], raw_names[j], round(float(C[i, j]), 3)) for i in range(len(raw_names))
             for j in range(i + 1, len(raw_names)) if abs(C[i, j]) > 0.9]
    report["redundancy"] = dict(pairs_abs_r_gt_0_9=len(pairs), examples=pairs[:15], dims=len(raw_names),
                                comps_80=int(np.searchsorted(cum, 0.8) + 1), comps_90=k90,
                                comps_95=int(np.searchsorted(cum, 0.95) + 1),
                                first10_var=[round(float(x), 3) for x in pca_full.explained_variance_ratio_[:10]])
    # interpretability of PC1..5
    p5 = PCA(5, random_state=0).fit(Zr[fit])
    S = p5.transform(Zr)
    interp = []
    for k in range(5):
        load = p5.components_[k]
        top = np.argsort(-np.abs(load))[:6]
        cors = []
        for t in label_themes:
            y = np.array([t in th for th in themes], dtype=float)
            r = np.corrcoef(S[hold, k], y[hold])[0, 1]
            cors.append((t, round(float(r), 3)))
        cors.sort(key=lambda x: -abs(x[1]))
        interp.append(dict(pc=k + 1, var=round(float(p5.explained_variance_ratio_[k]), 3),
                           top_loadings=[(raw_names[i], round(float(load[i]), 3)) for i in top],
                           strongest_theme_corr_heldout=cors[:3]))
    report["interpretability"] = interp
    # evaluations
    for name, X in reps.items():
        res = {"dims": int(X.shape[1])}
        aucs, f1s, per = [], [], {}
        for t in label_themes:
            y = np.array([t in th for th in themes], dtype=int)
            if y[fit].sum() < 20 or y[hold].sum() < 5:
                continue
            clf = LogisticRegression(max_iter=2000, class_weight="balanced", C=0.5).fit(X[fit], y[fit])
            pr = clf.predict_proba(X[hold])[:, 1]
            auc = roc_auc_score(y[hold], pr)
            f1 = f1_score(y[hold], pr >= 0.5)
            aucs.append(auc)
            f1s.append(f1)
            per[t] = round(float(auc), 3)
        res["macro_auc"] = round(float(np.mean(aucs)), 3)
        res["macro_f1"] = round(float(np.mean(f1s)), 3)
        res["auc_per_theme"] = per
        km = KMeans(12, n_init=5, random_state=0).fit(X[fit])
        lab = km.predict(X[hold])
        res["nmi_primary"] = round(float(normalized_mutual_info_score(prim[hold], lab)), 3)
        res["ari_primary"] = round(float(adjusted_rand_score(prim[hold], lab)), 3)
        res["silhouette"] = round(float(silhouette_score(X[hold], lab)), 3) if len(set(lab)) > 1 else None
        nn = NearestNeighbors(n_neighbors=10).fit(X[fit])
        _, nb = nn.kneighbors(X[hold])
        purity = np.mean([np.mean(prim[fit][row] == prim[q]) for row, q in zip(nb, hold)])
        res["knn10_same_primary"] = round(float(purity), 3)
        report["results"][name] = res
        print(name, {k: v for k, v in res.items() if k != "auc_per_theme"}, flush=True)
    base = np.mean([np.mean(prim[fit] == prim[q]) for q in hold])
    report["knn_baseline_random"] = round(float(base), 3)
    json.dump(report, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
