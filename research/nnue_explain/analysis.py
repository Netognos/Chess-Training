"""Statistical analysis of NNUE representations (WP4-WP6).

Main ideas
----------
* PCA is used for *exploration* (what varies most), not as the final concept axes.
* Concept *probes* (ridge regression from activations -> concept value) give one
  direction per concept. Projecting any position onto that direction gives a
  clean, single-meaning "concept score" that can be tracked along a variation.
* Every claim gets numbers: holdout R^2, cluster-bootstrap CI (resampling GAMES),
  increment over a control model (material/phase), and counterfactual agreement.
* All targets are side-to-move relative, because the NNUE accumulator is.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

import chess
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.cross_decomposition import CCA
from sklearn.decomposition import PCA, MiniBatchDictionaryLearning
from sklearn.feature_selection import mutual_info_regression
from sklearn.linear_model import LinearRegression, RidgeCV
from sklearn.metrics import r2_score

from .db import Store

CONTROLS = ["material_diff", "piece_count"]


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------
def load_table(store: Store, modern_run: int, classical_run: int, feature_version: str = "f1.0") -> pd.DataFrame:
    con = store.con
    pos = pd.read_sql("SELECT p.pos_id, p.game_id, p.stm, p.nnue_bucket, p.phase, p.in_check, p.split "
                      "FROM positions p", con)
    f = pd.read_sql("SELECT pos_id, name, value FROM features WHERE version=?", con, params=(feature_version,))
    fw = f.pivot(index="pos_id", columns="name", values="value")
    c = pd.read_sql("SELECT pos_id, term, blended_white FROM classical_terms WHERE run_id=?", con,
                    params=(classical_run,))
    cw = c.pivot(index="pos_id", columns="term", values="blended_white")
    cw.columns = ["cls_" + t.lower().replace(" ", "_") for t in cw.columns]
    e = pd.read_sql("SELECT pos_id, nnue_cp_stm FROM static_evals WHERE run_id=?", con, params=(modern_run,))
    df = pos.merge(fw, on="pos_id", how="inner").merge(e, on="pos_id", how="inner")
    df = df.merge(cw, left_on="pos_id", right_index=True, how="left")
    # classical terms are White-relative -> make them side-to-move relative
    sign = np.where(df["stm"] == "w", 1.0, -1.0)
    for col in [c for c in df.columns if c.startswith("cls_")]:
        df[col] = df[col] * sign
    return df.set_index("pos_id")


def activations_for(store: Store, run_id: int, layer: str, df: pd.DataFrame):
    ids, X = store.load_activations(run_id, layer, list(df.index))
    return df.loc[ids], X.astype(np.float32)


# ---------------------------------------------------------------------------
# PCA + stability
# ---------------------------------------------------------------------------
@dataclass
class PCAResult:
    pca: PCA
    explained: np.ndarray
    stability: np.ndarray  # |cosine| between matched components of two independent halves


def pca_with_stability(X: np.ndarray, groups: np.ndarray, n: int = 20, seed: int = 0) -> PCAResult:
    """Fit PCA on all data, then refit on two disjoint halves of GAMES and match
    components (Hungarian on |cos|). Components that do not reappear (< ~0.8)
    are not stable enough to interpret."""
    n = min(n, X.shape[1], X.shape[0] - 1)
    pca = PCA(n_components=n, random_state=seed).fit(X)
    rng = np.random.default_rng(seed)
    ug = np.unique(groups)
    half = set(rng.choice(ug, size=len(ug) // 2, replace=False))
    m = np.array([g in half for g in groups])
    a = PCA(n_components=n, random_state=seed).fit(X[m]).components_
    b = PCA(n_components=n, random_state=seed).fit(X[~m]).components_
    sim = np.abs(a @ b.T)
    r, c = linear_sum_assignment(-sim)
    stab_half = sim[r, c]
    # map half-A components to the full fit to report per full component
    full_to_a = np.abs(pca.components_ @ a.T).argmax(1)
    return PCAResult(pca, pca.explained_variance_ratio_, stab_half[full_to_a])


def partial_corr(x: np.ndarray, y: np.ndarray, Z: np.ndarray) -> float:
    """Correlation of x and y after removing what the controls Z explain in each."""
    if Z.size:
        rx = x - LinearRegression().fit(Z, x).predict(Z)
        ry = y - LinearRegression().fit(Z, y).predict(Z)
    else:
        rx, ry = x, y
    if rx.std() < 1e-9 or ry.std() < 1e-9:
        return 0.0
    return float(np.corrcoef(rx, ry)[0, 1])


def component_concept_table(scores: np.ndarray, df: pd.DataFrame, concepts: list[str],
                            controls: list[str] = CONTROLS) -> pd.DataFrame:
    """For each PC: plain correlation, partial correlation (controls removed) and
    mutual information with every concept. Sorted by |partial|."""
    Z = df[controls].to_numpy(float)
    rows = []
    for k in range(scores.shape[1]):
        s = scores[:, k]
        for c in concepts:
            y = df[c].to_numpy(float)
            if np.nanstd(y) < 1e-9:
                continue
            ok = ~np.isnan(y)
            rows.append(dict(component=k, concept=c,
                             r=float(np.corrcoef(s[ok], y[ok])[0, 1]),
                             partial_r=partial_corr(s[ok], y[ok], Z[ok]),
                             mi=float(mutual_info_regression(s[ok, None], y[ok], random_state=0)[0])))
    t = pd.DataFrame(rows)
    return t.reindex(t.partial_r.abs().sort_values(ascending=False).index)


# ---------------------------------------------------------------------------
# Concept probes -> concept directions
# ---------------------------------------------------------------------------
@dataclass
class Probe:
    concept: str
    layer: str
    bucket: int | None
    mean: np.ndarray
    scale: np.ndarray
    coef: np.ndarray
    intercept: float
    metrics: dict

    def score(self, X: np.ndarray) -> np.ndarray:
        X = np.atleast_2d(np.asarray(X, np.float32))
        return ((X - self.mean) / self.scale) @ self.coef + self.intercept

    def save(self, path: str) -> None:
        np.savez(path, mean=self.mean, scale=self.scale, coef=self.coef,
                 intercept=self.intercept, meta=json.dumps(dict(
                     concept=self.concept, layer=self.layer, bucket=self.bucket, metrics=self.metrics)))

    @staticmethod
    def load(path: str) -> "Probe":
        z = np.load(path, allow_pickle=False)
        meta = json.loads(str(z["meta"]))
        return Probe(meta["concept"], meta["layer"], meta["bucket"], z["mean"], z["scale"],
                     z["coef"], float(z["intercept"]), meta["metrics"])


def _cluster_bootstrap_r2(y, p, groups, n_boot=300, seed=0):
    rng = np.random.default_rng(seed)
    ug = np.unique(groups)
    idx_by_g = {g: np.where(groups == g)[0] for g in ug}
    vals = []
    for _ in range(n_boot):
        pick = rng.choice(ug, size=len(ug), replace=True)
        ii = np.concatenate([idx_by_g[g] for g in pick])
        if np.std(y[ii]) > 1e-9:
            vals.append(r2_score(y[ii], p[ii]))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def train_probe(X: np.ndarray, df: pd.DataFrame, concept: str, layer: str,
                bucket: int | None = None, controls: list[str] = CONTROLS, seed: int = 0) -> Probe:
    """Ridge probe trained on 'train' (+'val' for alpha via CV), scored on 'test'.

    Reported:
      r2_test         - how well activations predict the concept on unseen games
      ci95            - cluster bootstrap over games
      r2_controls     - same target predicted from controls only (material, piece count)
      r2_increment    - r2(acts + controls) - r2(controls): what the network adds
      r2_shuffled     - probe on shuffled labels (should be ~0 or negative)
    """
    controls = [c for c in controls if c != concept]   # never control for the target itself
    y = df[concept].to_numpy(float)
    ok = ~np.isnan(y)
    X, y, d = X[ok], y[ok], df[ok]
    tr = d["split"].isin(["train", "val"]).to_numpy()
    te = (d["split"] == "test").to_numpy()
    mean = X[tr].mean(0)
    scale = X[tr].std(0) + 1e-6
    Xs = (X - mean) / scale
    alphas = np.logspace(-1, 5, 13)
    m = RidgeCV(alphas=alphas).fit(Xs[tr], y[tr])
    p = m.predict(Xs[te])
    r2 = r2_score(y[te], p)
    lo, hi = _cluster_bootstrap_r2(y[te], p, d["game_id"].to_numpy()[te], seed=seed)

    Z = d[controls].to_numpy(float)
    mc = LinearRegression().fit(Z[tr], y[tr])
    r2c = r2_score(y[te], mc.predict(Z[te]))
    XZ = np.hstack([Xs, (Z - Z[tr].mean(0)) / (Z[tr].std(0) + 1e-6)])
    mxz = RidgeCV(alphas=alphas).fit(XZ[tr], y[tr])
    r2xz = r2_score(y[te], mxz.predict(XZ[te]))

    rng = np.random.default_rng(seed)
    ys = y[tr].copy()
    rng.shuffle(ys)
    r2s = r2_score(y[te], RidgeCV(alphas=alphas).fit(Xs[tr], ys).predict(Xs[te]))

    metrics = dict(n_train=int(tr.sum()), n_test=int(te.sum()), alpha=float(m.alpha_),
                   r2_test=float(r2), ci95=[lo, hi], r2_controls=float(r2c),
                   r2_increment=float(r2xz - r2c), r2_shuffled=float(r2s))
    return Probe(concept, layer, bucket, mean, scale, m.coef_.astype(np.float32),
                 float(m.intercept_), metrics)


def status_from_metrics(m: dict) -> str:
    """Evidence levels (see MATH.md section 6). Counterfactual agreement is
    required for 'verified'; without it the best possible label is 'probable'."""
    lo = m["ci95"][0]
    cf = m.get("cf_agreement")
    if m["r2_test"] >= 0.5 and lo >= 0.4 and m["r2_increment"] >= 0.05 and cf is not None and cf >= 0.8:
        return "verified"
    if m["r2_test"] >= 0.25 and lo >= 0.15:
        return "probable"
    if m["r2_test"] >= 0.1:
        return "weak"
    return "rejected"


def register_concept(store: Store, probe: Probe, source: str, interpretation: str = "") -> int:
    path = os.path.join(store.root, "concepts",
                        f"{probe.concept}_{probe.layer}_b{probe.bucket}_{int(time.time())}.npz")
    probe.save(path)
    status = status_from_metrics(probe.metrics)
    cur = store.con.execute(
        "INSERT INTO concepts(name,source,layer,bucket,method,direction,metrics,status,interpretation,created)"
        " VALUES(?,?,?,?,?,?,?,?,?,?)",
        (probe.concept, source, probe.layer, probe.bucket, "ridge_probe", path,
         json.dumps(probe.metrics), status, interpretation, time.time()))
    store.commit()
    return cur.lastrowid


# ---------------------------------------------------------------------------
# Classical <-> neural mapping (WP5)
# ---------------------------------------------------------------------------
def cca_classical_vs_neural(X: np.ndarray, df: pd.DataFrame, n_pcs: int = 50, n_comp: int = 6) -> dict:
    """CCA between classical term vector and PCA-reduced activations.
    Fit on train, report canonical correlations on test (in-sample CCA is
    always optimistic)."""
    terms = [c for c in df.columns if c.startswith("cls_") and c not in ("cls_total",)]
    C = df[terms].fillna(0).to_numpy(float)
    keep = C.std(0) > 1e-9
    C, terms = C[:, keep], [t for t, k in zip(terms, keep) if k]
    tr = df["split"].isin(["train", "val"]).to_numpy()
    te = ~tr
    pca = PCA(n_components=min(n_pcs, X.shape[1], tr.sum() - 1)).fit(X[tr])
    Xp = pca.transform(X)
    n_comp = min(n_comp, C.shape[1], Xp.shape[1])
    cca = CCA(n_components=n_comp, max_iter=2000).fit(Xp[tr], C[tr])
    U, V = cca.transform(Xp[te], C[te])
    rho = [float(np.corrcoef(U[:, i], V[:, i])[0, 1]) for i in range(n_comp)]
    loadings = pd.DataFrame(cca.y_weights_, index=terms,
                            columns=[f"cc{i}" for i in range(n_comp)])
    return dict(test_canonical_corr=rho, classical_loadings=loadings)


# ---------------------------------------------------------------------------
# Discovery of unfamiliar patterns (section 4B)
# ---------------------------------------------------------------------------
def sparse_dictionary(X: np.ndarray, n_atoms: int = 64, alpha: float = 1.0, seed: int = 0):
    """CPU-friendly stand-in for a sparse autoencoder: each position becomes a
    sparse combination of 'atoms'. Atoms are candidate features to investigate.
    (A real SAE in PyTorch scales better - see roadmap WP6.)"""
    dl = MiniBatchDictionaryLearning(n_components=n_atoms, alpha=alpha, batch_size=256,
                                     random_state=seed, max_iter=50)
    codes = dl.fit_transform((X - X.mean(0)) / (X.std(0) + 1e-6))
    return dl, codes


def top_activating(values: np.ndarray, df: pd.DataFrame, k: int = 25) -> pd.DataFrame:
    """Positions where a component / atom / neuron fires most (step 1 of the
    discovery protocol). One position per game to avoid near-duplicates."""
    order = np.argsort(-values)
    seen, rows = set(), []
    for i in order:
        g = df["game_id"].iat[i]
        if g in seen:
            continue
        seen.add(g)
        rows.append(i)
        if len(rows) >= k:
            break
    out = df.iloc[rows].copy()
    out["value"] = values[rows]
    return out


def contrast_features(values: np.ndarray, df: pd.DataFrame, feature_cols: list[str], q: float = 0.1) -> pd.DataFrame:
    """Step 2-3: compare board features of top-q vs bottom-q positions (effect size)."""
    hi = values >= np.quantile(values, 1 - q)
    lo = values <= np.quantile(values, q)
    rows = []
    for c in feature_cols:
        a, b = df[c].to_numpy(float)[hi], df[c].to_numpy(float)[lo]
        sd = np.sqrt((a.var() + b.var()) / 2) + 1e-9
        rows.append(dict(feature=c, top_mean=a.mean(), bottom_mean=b.mean(), cohens_d=(a.mean() - b.mean()) / sd))
    t = pd.DataFrame(rows)
    return t.reindex(t.cohens_d.abs().sort_values(ascending=False).index)


# ---------------------------------------------------------------------------
# Counterfactual testing (causal check)
# ---------------------------------------------------------------------------
def counterfactuals(board: chess.Board, max_n: int = 12):
    """Generate legal 'edited' positions: remove one non-king piece at a time.
    (Extend with: move a pawn one square, swap a piece to another square.)"""
    out = []
    for sq, pc in board.piece_map().items():
        if pc.piece_type == chess.KING:
            continue
        b = board.copy(stack=False)
        b.remove_piece_at(sq)
        b.clear_stack()
        if b.is_valid() and not b.was_into_check():
            out.append((f"remove {pc.symbol()}{chess.square_name(sq)}", b))
        if len(out) >= max_n:
            break
    return out


def counterfactual_agreement(probe: Probe, modern, fens: list[str], feature_fn, layer: str,
                             min_feature_change: float = 0.5) -> float:
    """Fraction of edits where the probe moves in the same direction as the
    independently measured feature. High agreement = the direction tracks the
    concept causally, not just through a correlated side-effect."""
    agree = total = 0
    for fen in fens:
        base = chess.Board(fen)
        a0 = np.array(getattr(modern.activations(fen), layer), np.float32)
        s0, f0 = probe.score(a0)[0], feature_fn(base)
        for _, b in counterfactuals(base):
            f1 = feature_fn(b)
            if abs(f1 - f0) < min_feature_change:
                continue
            s1 = probe.score(np.array(getattr(modern.activations(b.fen()), layer), np.float32))[0]
            total += 1
            agree += int(np.sign(s1 - s0) == np.sign(f1 - f0))
    return agree / total if total else float("nan")
