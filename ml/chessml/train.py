"""Train one configuration for a fixed time budget and score it on the validation split.

usage: python -m chessml.train --cfg '{"name":"g0_tf","arch":"tf","d":128,"layers":4,"heads":4}' --minutes 8
Fitness = macro average precision over the motif themes on the validation split (threshold-free).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time

import numpy as np
import torch
import torch.nn.functional as F
from sklearn.metrics import average_precision_score, f1_score

from .model import build

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
RUNS = os.path.join(HERE, "..", "runs")
MOTIFS = ["fork", "pin", "skewer", "discoveredAttack", "deflection", "attraction", "hangingPiece", "sacrifice",
          "quietMove", "defensiveMove", "trappedPiece", "backRankMate", "mate", "advancedPawn", "intermezzo",
          "capturingDefender", "doubleCheck", "xRayAttack", "clearance", "interference"]
DEFAULT = dict(arch="tf", d=128, layers=4, heads=4, ff=2, dropout=0.1, e=16, lr=1e-3, wd=0.01, batch=256,
               w_det=0.5, w_sq=0.5, w_meta=0.2, mirror=True, slots=10, label_smooth=0.0, warmup=300, seed=0,
               loss="bce", gamma=2.0, pos_power=0.0, w_mat=0.0, pool="meanmax", init_from=None,
               newdet=False, oversample=0.0, position_only=False)
VAL = np.array([0, 1, 3, 3, 5, 9, 0, 1, 3, 3, 5, 9, 0], dtype=np.float32)   # code -> value (own 1..6, opp 7..12)
SIGN = np.array([0, 1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1], dtype=np.float32)

_cache: dict = {}


def load(split: str) -> dict:
    if split not in _cache:
        z = np.load(os.path.join(DATA, f"{split}.npz"))
        _cache[split] = {k: z[k] for k in z.files}
        nd = os.path.join(DATA, f"newdet_{split}.npz")
        if os.path.exists(nd):
            y = np.load(nd)
            _cache[split]["det_new"], _cache[split]["detsq_new"] = y["det"], y["detsq"]
    return _cache[split]


def vocab() -> dict:
    return json.load(open(os.path.join(DATA, "vocab.json")))


FLIP = np.array([(s ^ 7) for s in range(64)] + [64])


OPTS: dict = {}     # experiment switches set by train(): newdet, position_only


def batch_tensors(d: dict, idx: np.ndarray, mirror: bool = False, rng=None):
    boards = d["boards"][idx].astype(np.int64)
    moves = d["moves"][idx].astype(np.int64)
    detsq = d["detsq"][idx].astype(np.float32)
    det = d["det"][idx].astype(np.float32)
    if OPTS.get("newdet") and "det_new" in d:
        det = np.concatenate([det, d["det_new"][idx].astype(np.float32)], 1)
        detsq = np.maximum(detsq, d["detsq_new"][idx].astype(np.float32))
    if OPTS.get("position_only"):            # only the position and the opponent's last move: no solution
        moves[:, 1:] = 64
        boards[:, 2:] = boards[:, 1:2]
    if mirror:
        m = rng.rand(len(idx)) < 0.5
        if m.any():
            boards[m] = boards[m][:, :, FLIP[:64]]
            moves[m] = FLIP[moves[m]]
            detsq[m] = detsq[m][:, FLIP[:64]]
    t = lambda x: torch.from_numpy(x)  # noqa: E731
    bal = (VAL[boards] * SIGN[boards]).sum(-1)                                   # B, NB material balance
    last = bal[np.arange(len(idx)), d["nply"][idx].astype(np.int64) + 1]
    mat = ((last - bal[:, 1]) / 10.0).astype(np.float32)                         # material won along the line
    return (t(boards), t(moves), t(d["nply"][idx].astype(np.int64)), t(d["themes"][idx].astype(np.float32)),
            t(d["meta"][idx].astype(np.float32)), t(det), t(detsq), t(mat))


@torch.no_grad()
def predict(model, d: dict, n: int | None = None, bs: int = 1024, reprs: bool = False):
    model.eval()
    N = len(d["nply"]) if n is None else min(n, len(d["nply"]))
    outs = {"themes": [], "det": [], "detsq": [], "z": []}
    for i in range(0, N, bs):
        idx = np.arange(i, min(N, i + bs))
        b, m, n_, *_ = batch_tensors(d, idx)  # noqa
        o = model(b, m, n_, return_repr=reprs)
        outs["themes"].append(torch.sigmoid(o["themes"]).numpy())
        outs["det"].append(torch.sigmoid(o["det"]).numpy())
        outs["detsq"].append(torch.sigmoid(o["detsq"]).numpy())
        if reprs:
            outs["z"].append(o["z"].numpy())
    return {k: np.concatenate(v) for k, v in outs.items() if v}


def motif_idx(voc):
    return [voc["themes"].index(m) for m in MOTIFS if m in voc["themes"]]


def score(P: np.ndarray, Y: np.ndarray, voc: dict, thr: np.ndarray | None = None) -> dict:
    mi = motif_idx(voc)
    ap = {}
    for j in mi:
        if Y[:, j].sum() >= 5:
            ap[voc["themes"][j]] = float(average_precision_score(Y[:, j], P[:, j]))
    allap = [float(average_precision_score(Y[:, j], P[:, j])) for j in range(Y.shape[1]) if Y[:, j].sum() >= 5]
    if thr is None:       # choose per-theme thresholds by F1 on this split
        thr = np.full(Y.shape[1], 0.5)
        for j in range(Y.shape[1]):
            if Y[:, j].sum() >= 5:
                best = max(np.linspace(0.05, 0.9, 18), key=lambda t: f1_score(Y[:, j], P[:, j] >= t, zero_division=0))
                thr[j] = best
    pred = P >= thr
    f1 = {voc["themes"][j]: float(f1_score(Y[:, j], pred[:, j], zero_division=0)) for j in mi if Y[:, j].sum() >= 5}
    # puzzle-level "understanding": top motif guess is one of the true motifs (puzzles that have a motif)
    has = Y[:, mi].sum(1) > 0
    top = np.array(mi)[P[:, mi].argmax(1)]
    top1 = float(Y[np.arange(len(Y)), top][has].mean())
    nonmate = has & (Y[:, voc["themes"].index("mate")] == 0)
    top1_nm = float(Y[np.arange(len(Y)), top][nonmate].mean())
    return dict(macro_ap_motif=float(np.mean(list(ap.values()))), macro_ap_all=float(np.mean(allap)),
                macro_f1_motif=float(np.mean(list(f1.values()))), top1_motif=top1, top1_motif_nonmate=top1_nm,
                ap=ap, f1=f1, thr=thr.tolist())


def train(cfg: dict, minutes: float, eval_n: int = 20000, max_samples: int | None = None) -> dict:
    c = {**DEFAULT, **cfg}
    torch.manual_seed(c["seed"])
    rng = np.random.RandomState(c["seed"])
    torch.set_num_threads(int(os.environ.get("THREADS", "2")))
    voc = vocab()
    tr, va = load("train"), load("val")
    OPTS.clear()
    OPTS.update(newdet=c["newdet"], position_only=c["position_only"])
    model = build({**c, "extra_det": 2 if c["newdet"] else 0}, voc)
    if c.get("init_from"):
        ck = torch.load(os.path.join(RUNS, c["init_from"], "ckpt_final.pt"), weights_only=False)
        missing = model.load_state_dict(ck["state"], strict=False)
        print("warm start from", c["init_from"], "missing:", missing.missing_keys, flush=True)
    freq = tr["themes"][:200000].mean(0) + 1e-4
    posw = torch.from_numpy(((1 - freq) / freq) ** c["pos_power"]).float() if c["pos_power"] else None
    nparam = sum(p.numel() for p in model.parameters())
    opt = torch.optim.AdamW(model.parameters(), lr=c["lr"], weight_decay=c["wd"])
    budget = minutes * 60
    t0 = time.time()
    step, seen = 0, 0
    N = len(tr["nply"])
    perm = rng.permutation(N)
    pos = 0
    est_steps = None
    losses = []
    model.train()
    if max_samples:
        est_steps = max_samples // c["batch"]
    if c["oversample"]:
        fr = tr["themes"].mean(0) + 1e-4
        wt = np.ones(N)
        for j in range(tr["themes"].shape[1]):
            wt = np.maximum(wt, tr["themes"][:, j] * (fr.max() / fr[j]) ** c["oversample"])
        prob = wt / wt.sum()
    while time.time() - t0 < budget and (not max_samples or seen < max_samples):
        if c["oversample"]:
            idx = np.sort(rng.choice(N, c["batch"], p=prob))
        else:
            if pos + c["batch"] > N:
                perm, pos = rng.permutation(N), 0
            idx = np.sort(perm[pos:pos + c["batch"]])
            pos += c["batch"]
        b, m, n, yt, ym, yd, ys, ymat = batch_tensors(tr, idx, c["mirror"], rng)
        if c["label_smooth"]:
            yt = yt * (1 - c["label_smooth"]) + 0.5 * c["label_smooth"]
        o = model(b, m, n)
        if c["loss"] == "focal":
            p = torch.sigmoid(o["themes"])
            ce = F.binary_cross_entropy_with_logits(o["themes"], yt, reduction="none")
            pt = p * yt + (1 - p) * (1 - yt)
            loss = (ce * (1 - pt) ** c["gamma"]).mean() * 4.0
        else:
            loss = F.binary_cross_entropy_with_logits(o["themes"], yt, pos_weight=posw)
        if c["w_mat"] and "mat" in o:
            loss = loss + c["w_mat"] * F.smooth_l1_loss(o["mat"], ymat)
        if c["w_meta"]:
            loss = loss + c["w_meta"] * F.binary_cross_entropy_with_logits(o["meta"], ym)
        if c["w_det"]:
            loss = loss + c["w_det"] * F.binary_cross_entropy_with_logits(o["det"], yd)
        if c["w_sq"]:
            loss = loss + c["w_sq"] * F.binary_cross_entropy_with_logits(o["detsq"], ys)
        # schedule: warmup then cosine over the (time-estimated) number of steps
        if step == 200 and not max_samples:
            est_steps = int(budget / ((time.time() - t0) / 200))
        total = est_steps or 10 ** 9
        lr = c["lr"] * min(1.0, (step + 1) / c["warmup"]) * (0.5 * (1 + math.cos(math.pi * min(1.0, step / total))) if est_steps else 1.0)
        for g in opt.param_groups:
            g["lr"] = lr
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        losses.append(loss.item())
        step += 1
        seen += len(idx)
    train_s = time.time() - t0
    P = predict(model, va, eval_n)
    Y = va["themes"][:len(P["themes"])]
    s = score(P["themes"], Y, voc)
    Dv = np.concatenate([va["det"], va["det_new"]], 1) if c["newdet"] else va["det"]
    det_ap = float(np.mean([average_precision_score(Dv[:len(Y), j], P["det"][:, j])
                            for j in range(Dv.shape[1]) if Dv[:len(Y), j].sum() >= 5]))
    res = dict(name=c.get("name", "run"), cfg=c, params=nparam, steps=step, samples=seen, epochs=seen / N,
               train_s=round(train_s), samples_per_s=round(seen / train_s), final_loss=float(np.mean(losses[-200:])),
               fitness=s["macro_ap_motif"], val=s, det_ap=det_ap)
    out = os.path.join(RUNS, res["name"])
    os.makedirs(out, exist_ok=True)
    json.dump(res, open(os.path.join(out, "result.json"), "w"), indent=1)
    torch.save(dict(cfg=c, state=model.state_dict()), os.path.join(out, "ckpt_final.pt"))
    with open(os.path.join(RUNS, "registry.jsonl"), "a") as f:
        f.write(json.dumps({k: res[k] for k in ("name", "params", "samples", "epochs", "samples_per_s", "fitness")}
                           | dict(top1=s["top1_motif"], top1_nm=s["top1_motif_nonmate"], f1=s["macro_f1_motif"],
                                  det_ap=det_ap, cfg={k: v for k, v in c.items() if DEFAULT.get(k) != v})) + "\n")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", required=True)
    ap.add_argument("--minutes", type=float, default=8)
    ap.add_argument("--samples", type=int, default=None)
    a = ap.parse_args()
    r = train(json.loads(a.cfg), a.minutes, max_samples=a.samples)
    print(json.dumps({k: r[k] for k in ("name", "params", "samples", "epochs", "samples_per_s", "fitness")}
                     | {k: round(r["val"][k], 4) for k in ("top1_motif", "top1_motif_nonmate", "macro_f1_motif")}))


if __name__ == "__main__":
    main()
