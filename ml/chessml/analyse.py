"""What did the network learn? Representation analysis of a trained model.

1. Concept probes: is each of OUR concepts linearly readable from the network's summary vector z?
   (rule detectors' concepts, simple board facts). Compared with probes on raw input (one-hot boards) as a control.
2. Where does it look? Gradient saliency of the predicted motif w.r.t. each square, compared with the rule detectors'
   evidence squares (precision@k). Meaningful for models trained WITHOUT the square guideline.
3. Its own concepts: a sparse dictionary (NMF on the non-negative part of z) -> features; for each feature the themes
   of its top puzzles, and whether it matches any known theme/detector concept (max |corr|). Low-match, stable
   features are candidate "new" concepts; their top puzzles are listed for inspection.
4. As a representation: kNN same-primary-theme and KMeans NMI, against the Phase 5 numbers (PCA 0.41, engine 0.48).
usage: python -m chessml.analyse --run runs/<name> --out ../benchmarks/ml/analysis_<name>.json
"""
from __future__ import annotations

import argparse
import json
import os

import numpy as np
import torch
from sklearn.cluster import KMeans
from sklearn.decomposition import NMF
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import normalized_mutual_info_score, roc_auc_score
from sklearn.neighbors import NearestNeighbors

from .model import build
from .train import MOTIFS, batch_tensors, load, predict, vocab

PRIMARY = ["mate", "fork", "pin", "skewer", "discoveredAttack", "deflection", "attraction", "trappedPiece",
           "hangingPiece", "sacrifice", "quietMove", "defensiveMove", "advancedPawn", "intermezzo"]


def primary(row, voc):
    for t in PRIMARY:
        if t in voc["themes"] and row[voc["themes"].index(t)]:
            return t
    return "other"


def probe(X, y, fit, hold):
    if y[fit].sum() < 20 or y[hold].sum() < 5:
        return None
    m = LogisticRegression(max_iter=1000, class_weight="balanced", C=0.5).fit(X[fit], y[fit])
    return round(float(roc_auc_score(y[hold], m.predict_proba(X[hold])[:, 1])), 3)


def saliency(model, d, idx, theme_idx):
    """|d logit / d input-embedding| summed per square (TF: input projection output; CNN: one-hot input)."""
    model.eval()
    b, m, n, *_ = batch_tensors(d, idx)
    if hasattr(model, "inp"):
        acts = {}
        h = model.inp.register_forward_hook(lambda mod, i, o: (o.retain_grad(), acts.__setitem__("x", o)))
        out = model(b, m, n)
        h.remove()
        sel = out["themes"].gather(1, theme_idx[:, None]).sum()
        sel.backward()
        g = (acts["x"].grad * acts["x"]).abs().sum(-1)                # B, 64
    else:
        oh = torch.nn.functional.one_hot(b[:, :model.slots], 13).float().requires_grad_(True)
        B = b.shape[0]
        x = oh.permute(0, 1, 3, 2).reshape(B, -1, 8, 8)
        mf = torch.zeros(B, m.shape[1], 65)
        mt = torch.zeros(B, m.shape[1], 65)
        mf.scatter_(2, m[:, :, :1], 1.0)
        mt.scatter_(2, m[:, :, 1:], 1.0)
        mp = torch.cat([mf[:, :, :64], mt[:, :, :64]], 1).reshape(B, -1, 8, 8)
        h = model.body(model.stem(torch.cat([x, mp], 1)))
        z = torch.cat([h.mean((2, 3)), h.amax((2, 3))], 1)
        if getattr(model, "pool", None) == "attn":
            a_ = torch.softmax(model.att(h).reshape(B, 4, 64), -1)
            z = torch.cat([z, torch.einsum("bkq,bcq->bkc", a_, h.reshape(B, h.shape[1], 64)).reshape(B, -1)], 1)
        sel = model.h_theme(z).gather(1, theme_idx[:, None]).sum()
        sel.backward()
        g = (oh.grad * oh).abs().sum((1, 3))                           # B, 64
    return g.detach().numpy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=20000)
    a = ap.parse_args()
    voc = vocab()
    ck = torch.load(os.path.join(a.run, "ckpt_final.pt"), weights_only=False)
    from .train import OPTS
    OPTS.clear()
    OPTS.update(newdet=ck["cfg"].get("newdet", False), position_only=ck["cfg"].get("position_only", False))
    model = build({**ck["cfg"], "extra_det": 2 if ck["cfg"].get("newdet") else 0}, voc)
    model.load_state_dict(ck["state"], strict=False)
    torch.set_num_threads(2)
    va = load("val")
    N = min(a.n, len(va["nply"]))
    P = predict(model, va, N, reprs=True)
    Z = P["z"]
    Zp = (Z - Z[:N // 2].mean(0)) / (Z[:N // 2].std(0) + 1e-6)
    fit, hold = np.arange(N // 2), np.arange(N // 2, N)
    rep: dict = dict(run=a.run, cfg=ck["cfg"], n=N)

    # 1 probes: our detector concepts and theme labels, from z vs. from raw one-hot of the start board (control)
    raw = np.eye(13, dtype=np.float32)[va["boards"][:N, 1]].reshape(N, -1)
    probes = {}
    for j, c in enumerate(voc["det"]):
        y = va["det"][:N, j]
        probes[c] = dict(from_z=probe(Zp, y, fit, hold), from_raw_board=probe(raw, y, fit, hold), positives=int(y.sum()))
    rep["probes_detector_concepts"] = probes

    # 2 saliency vs detector evidence squares (top-k)
    idx = np.arange(min(3000, N))
    tidx = torch.from_numpy(P["themes"][idx][:, [voc["themes"].index(m) for m in MOTIFS if m in voc["themes"]]]
                            .argmax(1))
    mi = np.array([voc["themes"].index(m) for m in MOTIFS if m in voc["themes"]])
    tidx = torch.from_numpy(mi[tidx.numpy()])
    S = np.concatenate([saliency(model, va, idx[i:i + 250], tidx[i:i + 250]) for i in range(0, len(idx), 250)])
    ev = va["detsq"][idx]
    keep = ev.sum(1) > 0
    k = 3
    top = np.argsort(-S, 1)[:, :k]
    prec = float(np.mean([ev[i, top[i]].mean() for i in np.where(keep)[0]]))
    base = float(np.mean(ev[keep].sum(1) / 64))
    moved = np.zeros_like(ev)
    for i in range(len(idx)):
        for r in range(va["moves"].shape[1]):
            for c in va["moves"][i, r]:
                if c < 64:
                    moved[i, c] = 1
    prec_moved = float(np.mean([moved[i, top[i]].mean() for i in np.where(keep)[0]]))
    rep["saliency"] = dict(k=k, precision_at_k_vs_detector_squares=round(prec, 3), random_baseline=round(base, 3),
                           share_of_top_squares_touched_by_the_line=round(prec_moved, 3), n=int(keep.sum()))

    # 2b attention maps (attn-pooling models): do the learned "where to look" maps hit the evidence squares?
    if getattr(model, "pool", None) == "attn":
        maps = []
        hk = model.att.register_forward_hook(lambda mod, i, o: maps.append(torch.softmax(o.reshape(o.shape[0], 4, 64), -1)))
        with torch.no_grad():
            for i in range(0, len(idx), 500):
                b, m, n_, *_ = batch_tensors(va, idx[i:i + 500])
                model(b, m, n_)
        hk.remove()
        A = torch.cat(maps).numpy()                                   # N, 4, 64
        def near_king(i, sqs, code):
            ks = np.where(va["boards"][idx[i], 1] == code)[0]
            if not len(ks):
                return 0.0
            k = ks[0]
            return float(np.mean([max(abs(q // 8 - k // 8), abs(q % 8 - k % 8)) <= 1 for q in sqs]))
        rnd_near = float(np.mean([near_king(i, np.arange(64), 12) for i in range(len(idx))]))
        att = {"random_share_near_enemy_king": round(rnd_near, 3)}
        for h in range(4):
            top = np.argsort(-A[:, h], 1)[:, :3]
            att[f"map{h}"] = dict(
                precision_at_3_vs_detector_squares=round(float(np.mean([ev[i, top[i]].mean() for i in np.where(keep)[0]])), 3),
                share_on_line_squares=round(float(np.mean([moved[i, top[i]].mean() for i in range(len(idx))])), 3),
                share_on_king_squares=round(float(np.mean([np.isin(va["boards"][idx[i], 1, top[i]], [6, 12]).mean()
                                                           for i in range(len(idx))])), 3),
                share_on_empty_squares=round(float(np.mean([(va["boards"][idx[i], 1, top[i]] == 0).mean()
                                                            for i in range(len(idx))])), 3),
                share_near_enemy_king=round(float(np.mean([near_king(i, top[i], 12) for i in range(len(idx))])), 3),
                share_near_own_king=round(float(np.mean([near_king(i, top[i], 6) for i in range(len(idx))])), 3))
        rep["attention_maps"] = att

    # 3 own concepts: NMF dictionary on the positive part of z
    Zpos = np.maximum(Z, 0)
    nmf = NMF(n_components=32, init="nndsvda", max_iter=400, random_state=0)
    H = nmf.fit_transform(Zpos[fit])
    Hh = nmf.transform(Zpos[hold])
    labs = np.concatenate([va["themes"][hold], va["det"][hold]], 1).astype(float)
    names = voc["themes"] + ["det:" + c for c in voc["det"]]
    feats = []
    ids = open(os.path.join(os.path.dirname(__file__), "..", "data", "val_ids.txt")).read().split("\n")
    for f in range(H.shape[1]):
        x = Hh[:, f]
        if x.std() == 0:
            continue
        cors = [(names[j], float(np.corrcoef(x, labs[:, j])[0, 1])) for j in range(labs.shape[1]) if labs[:, j].std() > 0]
        cors.sort(key=lambda t: -abs(t[1]))
        topk = np.argsort(-x)[:50]
        th = {}
        for i in topk:
            for j, t in enumerate(voc["themes"]):
                if va["themes"][hold][i, j]:
                    th[t] = th.get(t, 0) + 1
        # stability: same feature in an NMF fit on the other half (|cos| of best match)
        feats.append(dict(feature=f, best_match=cors[0][0], corr=round(cors[0][1], 3),
                          second=cors[1][0], corr2=round(cors[1][1], 3),
                          top50_themes=sorted(th.items(), key=lambda t: -t[1])[:5],
                          examples=[f"https://lichess.org/training/{ids[hold[i]]}" for i in topk[:5]]))
    nmf2 = NMF(n_components=32, init="nndsvda", max_iter=400, random_state=0).fit(Zpos[hold])
    A, B = nmf.components_, nmf2.components_
    A = A / (np.linalg.norm(A, axis=1, keepdims=True) + 1e-9)
    B = B / (np.linalg.norm(B, axis=1, keepdims=True) + 1e-9)
    cos = (A @ B.T).max(1)
    for ft in feats:
        ft["stability"] = round(float(cos[ft["feature"]]), 3)
    rep["own_features"] = sorted(feats, key=lambda t: abs(t["corr"]))

    # 4 as a representation
    prim = np.array([primary(r, voc) for r in va["themes"][:N]])
    nn = NearestNeighbors(n_neighbors=11).fit(Zp[fit])
    _, nb = nn.kneighbors(Zp[hold])
    same = float(np.mean([(prim[fit][nb[i, 1:]] == prim[hold][i]).mean() for i in range(len(hold))]))
    rnd = float(np.mean([(prim[fit] == p).mean() for p in prim[hold]]))
    km = KMeans(12, n_init=4, random_state=0).fit(Zp[fit])
    nmi = float(normalized_mutual_info_score(prim[hold], km.predict(Zp[hold])))
    rep["representation"] = dict(knn10_same_primary=round(same, 3), random=round(rnd, 3), kmeans12_nmi=round(nmi, 3))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(rep, open(a.out, "w"), indent=1)
    print(json.dumps({k: rep[k] for k in ("saliency", "representation", "attention_maps") if k in rep}, indent=1))
    print({c: v["from_z"] for c, v in probes.items()})
    for f in rep["own_features"][:8]:
        print(f)


if __name__ == "__main__":
    main()
