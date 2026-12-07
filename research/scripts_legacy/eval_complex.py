"""How well does the translation work on positions that actually need it?

1. Search every stored position (MultiPV 2) and classify it:
     simple      = side to move is in check, the best move mates, or the PV wins
                   >= 2 pawns of material by its quiet end ("direct" tactics)
     complicated = everything else (quiet / positional / defensive choices)
2. Probe R^2 on test games: all positions vs complicated only.
3. Full variation analysis on a sample of complicated (and simple) positions:
     - coverage: share of positions that get at least one concrete,
       evidence-backed reason (sustained concept change or a prevented threat)
     - explained share: cross-validated R^2 of
         (a) the static NNUE eval change along the best line (root -> quiet end)
         (b) the search eval gap best - 2nd move
       from the concept changes, per vocabulary (features / classical / probes / all).
       Grouped CV by position, so no position is in train and test at once.

usage: python scripts/eval_complex.py --data DIR --modern PATH --classical PATH [--sample 80]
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
from sklearn.linear_model import RidgeCV  # noqa: E402
from sklearn.metrics import r2_score  # noqa: E402
from sklearn.model_selection import GroupKFold  # noqa: E402

from nnue_explain import analysis as A  # noqa: E402
from nnue_explain.db import Store  # noqa: E402
from nnue_explain.engines import ClassicalEngine, ModernEngine  # noqa: E402
from nnue_explain.explain import NEGATIVE  # noqa: E402
from nnue_explain.features import VAL  # noqa: E402
from nnue_explain.variation import VariationAnalyzer, quiet_endpoint  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--classical", required=True)
ap.add_argument("--nodes", type=int, default=150_000)
ap.add_argument("--sample", type=int, default=80)
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--min-gap", type=int, default=0, help="only complicated positions with best-2nd >= this (cp)")
a = ap.parse_args()
t0 = time.time()


def log(*x):
    print(f"[{time.time()-t0:5.0f}s]", *x, flush=True)


def material(board, color):
    return sum(VAL[p.piece_type] * (1 if p.color == color else -1) for p in board.piece_map().values())


store = Store(a.data)
modern, classical = ModernEngine(a.modern), ClassicalEngine(a.classical)
mrun = store.con.execute("SELECT max(run_id) FROM engine_runs WHERE role='modern'").fetchone()[0]
crun = store.con.execute("SELECT max(run_id) FROM engine_runs WHERE role='classical'").fetchone()[0]

# ---------------------------------------------------------------- 1. classify
cache = os.path.join(a.data, "out", f"classification_{a.nodes}.csv")
rows = []
for pos_id, fen in ([] if os.path.exists(cache) else store.con.execute("SELECT pos_id, fen FROM positions WHERE origin='game'").fetchall()):
    b = chess.Board(fen)
    lines = modern.search(fen, nodes=a.nodes, multipv=2)
    if not lines:
        continue
    best = lines[0]
    pv = best.pv
    q = quiet_endpoint(b, pv)
    bb = b.copy()
    for u in pv[:q]:
        bb.push(chess.Move.from_uci(u))
    gain = material(bb, b.turn) - material(b, b.turn)
    gap = best.score_cp_stm - lines[1].score_cp_stm if len(lines) > 1 else 0
    if b.is_check():
        kind = "simple:in_check"
    elif best.mate is not None and best.mate > 0:
        kind = "simple:mate"
    elif gain >= 2:
        kind = "simple:wins_material"
    else:
        kind = "complicated"
    rows.append(dict(pos_id=pos_id, fen=fen, kind=kind, best=best.move, score=best.score_cp_stm,
                     gap_cp=gap, material_gain=gain, mate=best.mate))
cls = pd.read_csv(cache).set_index("pos_id") if os.path.exists(cache) else pd.DataFrame(rows).set_index("pos_id")
os.makedirs(os.path.join(a.data, "out"), exist_ok=True)
cls.to_csv(cache)
cls["simple"] = cls["kind"] != "complicated"
log("positions:", len(cls), cls["kind"].value_counts().to_dict())
cplx_all = cls[~cls.simple]
cplx = cplx_all[cplx_all.gap_cp >= a.min_gap]
log(f"complicated with gap >= {a.min_gap} cp:", len(cplx))
log("complicated: median gap best-2nd =", float(cplx_all.gap_cp.median()), "cp;",
    "share with gap >= 50 / 100 cp:", round(float((cplx_all.gap_cp >= 50).mean()), 2),
    round(float((cplx_all.gap_cp >= 100).mean()), 2))

# ---------------------------------------------------------------- 2. probes
df = A.load_table(store, mrun, crun)
d, X = A.activations_for(store, mrun, "l1", df)
concepts = ["mobility_total_diff", "king_zone_attack_weight_diff", "space_diff", "passed_pawns_diff",
            "isolated_pawns_diff", "cls_king_safety", "cls_mobility", "cls_pawns"]
probe_rows, probes, registry = [], [], {}
mask_c = d.index.isin(cplx.index)
te = (d.split == "test").to_numpy()
for c in concepts:
    p = A.train_probe(X, d, c, "l1")
    y = d[c].to_numpy(float)
    pred = p.score(X)
    sel_all, sel_c = te & ~np.isnan(y), te & mask_c & ~np.isnan(y)
    r_all = r2_score(y[sel_all], pred[sel_all])
    r_c = r2_score(y[sel_c], pred[sel_c])
    lo, hi = A._cluster_bootstrap_r2(y[sel_c], pred[sel_c], d["game_id"].to_numpy()[sel_c])
    probe_rows.append(dict(concept=c, r2_all_test=round(r_all, 2), r2_complicated_test=round(r_c, 2),
                           ci95_complicated=[round(lo, 2), round(hi, 2)], n_complicated=int(sel_c.sum())))
    st = A.status_from_metrics(p.metrics)
    registry[c] = st
    if st in ("verified", "probable"):
        probes.append(p)
log("probe R2 (test games): all vs complicated")
for r in probe_rows:
    log(f"   {r['concept']:30s} all {r['r2_all_test']:+.2f}   complicated {r['r2_complicated_test']:+.2f} "
        f"CI {r['ci95_complicated']}  n={r['n_complicated']}")

# ---------------------------------------------------------------- 3. explanations
scale = {("feat:" + k[:-5]): float(d[k].std()) for k in d.columns if k.endswith("_diff")}
scale.update({("cls:" + k[4:]): float(d[k].std()) for k in d.columns if k.startswith("cls_")})
scale.update({("nn:" + p.concept): float(d[p.concept].std()) for p in probes})
va = VariationAnalyzer(modern, classical, probes=probes, nodes=a.nodes, step_nodes=40_000,
                       max_plies=8, concept_scale=scale)
rng = random.Random(a.seed)
pick_c = rng.sample(list(cplx.index), min(a.sample, len(cplx)))
simple_idx = list(cls[cls.simple].index)
pick_s = rng.sample(simple_idx, min(a.sample // 3, len(simple_idx)))

recs, line_rows, pair_rows = [], [], []
for n, pid in enumerate(pick_c + pick_s, 1):
    fen = cls.at[pid, "fen"]
    r = va.analyse(fen, multipv=2)
    if not r["candidates"]:
        continue
    v = r["verdicts"][0]
    best = r["candidates"][0]
    sustained = [c for c in v["key_changes"] if c["sustained"]]
    usable = [c for c in sustained if not c["concept"].startswith("nn:")
              or registry.get(c["concept"][3:]) in ("verified", "probable")]
    has_reason = bool(usable) or bool(v["prevents"]) or v["primary"] in ("mating_attack", "wins_material")
    recs.append(dict(pos_id=pid, kind=cls.at[pid, "kind"], primary=v["primary"], tags=v["tags"],
                     n_sustained=len(usable), n_prevents=len(v["prevents"]), has_reason=has_reason))
    # (a) static eval change along the best line, explained by concept changes
    for cand in r["candidates"]:
        end = cand.quiet_end or len(cand.snapshots) - 1
        s0, se = cand.snapshots[0], cand.snapshots[end]
        row = {"pos_id": pid, "kind": cls.at[pid, "kind"], "y": se.static_cp - s0.static_cp}
        row.update({k: se.concepts.get(k, s0.concepts[k]) - s0.concepts[k] for k in s0.concepts})
        line_rows.append(row)
    # (b) why best beats 2nd: search gap vs concept difference at the quiet ends
    if len(r["candidates"]) > 1:
        c1, c2 = r["candidates"][0], r["candidates"][1]
        e1 = c1.snapshots[c1.quiet_end or len(c1.snapshots) - 1].concepts
        e2 = c2.snapshots[c2.quiet_end or len(c2.snapshots) - 1].concepts
        row = {"pos_id": pid, "kind": cls.at[pid, "kind"], "y": c1.score_cp - c2.score_cp}
        row.update({k: e1.get(k, 0) - e2.get(k, 0) for k in e1})
        pair_rows.append(row)
        # agreement: do the biggest concept differences favour the better move?
        # 'good' direction is fixed a priori (NEGATIVE list), never learned from the eval
        diffs = []
        for k, dv in e1.items():
            if k in ("feat:material", "cls:material", "cls:imbalance") or k not in e2:
                continue
            z = (dv - e2[k]) / scale.get(k, 1.0)
            if abs(z) >= 0.25:
                diffs.append((abs(z), (z > 0) != (k in NEGATIVE)))
        diffs.sort(reverse=True)
        top = diffs[:3]
        recs[-1]["agree_top3"] = (sum(g for _, g in top) / len(top)) if top else float("nan")
        recs[-1]["n_diffs"] = len(diffs)
    if n % 10 == 0:
        log(f"analysed {n}/{len(pick_c) + len(pick_s)}")

R = pd.DataFrame(recs)
L = pd.DataFrame(line_rows).fillna(0)
P = pd.DataFrame(pair_rows).fillna(0)


def cv_r2(T, cols, groups, clip=600):
    T = T[T.y.abs() <= clip]  # drop mate-score rows: they are not 'explainable' by concepts
    if len(T) < 20 or not cols:
        return float("nan"), len(T)
    Xc, y, g = T[cols].to_numpy(float), T.y.to_numpy(float), T[groups].to_numpy()
    pred = np.zeros_like(y)
    for tr, ts in GroupKFold(n_splits=5).split(Xc, y, g):
        mu, sd = Xc[tr].mean(0), Xc[tr].std(0) + 1e-6
        m = RidgeCV(alphas=np.logspace(-2, 4, 13)).fit((Xc[tr] - mu) / sd, y[tr])
        pred[ts] = m.predict((Xc[ts] - mu) / sd)
    return float(r2_score(y, pred)), len(T)


out = {"classification": cls["kind"].value_counts().to_dict(), "probe_r2": probe_rows}
log("--- explanation results ---")
for kind_name, sel in (("complicated", R.kind == "complicated"), ("simple", R.kind != "complicated")):
    S = R[sel]
    if not len(S):
        continue
    cov = float(S.has_reason.mean())
    prim = S.primary.value_counts(normalize=True).round(2).to_dict()
    log(f"{kind_name}: n={len(S)} coverage={cov:.2f} primary={prim} "
        f"avg sustained reasons={S.n_sustained.mean():.1f} prevented-threat share={(S.n_prevents > 0).mean():.2f}")
    out[f"coverage_{kind_name}"] = cov
    if "agree_top3" in S:
        ag = S.agree_top3.dropna()
        lo, hi = np.percentile([ag.sample(len(ag), replace=True, random_state=i).mean() for i in range(1000)], [2.5, 97.5])
        log(f"   best-vs-2nd agreement of top-3 concept differences: {ag.mean():.2f} (95% CI {lo:.2f}-{hi:.2f}, "
            f"chance = 0.50, n={len(ag)}); positions with no clear concept difference: {(S.n_diffs == 0).mean():.2f}")
        out[f"agreement_{kind_name}"] = [float(ag.mean()), float(lo), float(hi)]
    out[f"primary_{kind_name}"] = prim

vocab = {"features": [c for c in L.columns if c.startswith("feat:") and c != "feat:material"],
         "classical": [c for c in L.columns if c.startswith("cls:") and c != "cls:material"],
         "probes": [c for c in L.columns if c.startswith("nn:")]}
vocab["all (no material)"] = vocab["features"] + vocab["classical"] + vocab["probes"]
vocab["all + material"] = vocab["all (no material)"] + [c for c in ("feat:material", "cls:material") if c in L]
for name, T in (("static eval change along line", L), ("search gap best vs 2nd", P)):
    Tc = T[T.kind == "complicated"]
    log(f"explained share (CV R2) of {name}, complicated positions:")
    for vn, cols in vocab.items():
        cols = [c for c in cols if c in Tc.columns]
        r2, nrows = cv_r2(Tc, cols, "pos_id")
        log(f"   {vn:20s} R2={r2:+.2f}  (rows={nrows})")
        out.setdefault(name, {})[vn] = r2

os.makedirs(os.path.join(a.data, "out"), exist_ok=True)
with open(os.path.join(a.data, "out", f"eval_complex_gap{a.min_gap}.json"), "w") as fh:
    json.dump(out, fh, indent=1, default=str)
R.to_csv(os.path.join(a.data, "out", f"eval_complex_gap{a.min_gap}_positions.csv"), index=False)
log("done")
modern.close()
classical.close()
