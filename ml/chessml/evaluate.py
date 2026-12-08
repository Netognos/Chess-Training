"""Final scoring of a trained model on the held-out split (20k, never used for selection) and on the research
benchmark sets (test2 = the honest one), side by side with the rule detectors, using the same metrics.

Model claims = themes whose probability passes the per-theme threshold chosen on the VALIDATION split.
Also reported: top-1 (the single most likely motif), model+detector combinations.
usage: python -m chessml.evaluate --run runs/<name> --out ../benchmarks/ml/eval_<name>.json
"""
from __future__ import annotations

import argparse
import json
import os
import pickle

import numpy as np
import torch

from .benchsets import detector_theme_sets, understanding
from .model import build
from .train import MOTIFS, load, predict, score, vocab

HERE = os.path.dirname(os.path.abspath(__file__))


def bands(r):
    for lo, hi in ((0, 1200), (1200, 1600), (1600, 2000), (2000, 2400), (2400, 4000)):
        if lo <= r < hi:
            return f"{lo}-{hi}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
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
    Pv = predict(model, va)
    thr = np.array(score(Pv["themes"], va["themes"], voc)["thr"])
    mset = [m for m in MOTIFS if m in voc["themes"]]
    mi = [voc["themes"].index(m) for m in mset]
    rep = dict(run=a.run, cfg=ck["cfg"])
    # held-out split (Lichess's own tags)
    ho = load("hold")
    Ph = predict(model, ho)
    s = score(Ph["themes"], ho["themes"], voc, thr)
    rep["hold"] = {k: v for k, v in s.items() if k != "thr"}
    for name in ("test2", "test"):
        d = pickle.load(open(os.path.join(HERE, "..", "data", f"bench_{name}.pkl"), "rb"))
        P = predict(model, d)["themes"]
        claims = [{voc["themes"][j] for j in mi if P[k, j] >= thr[j]} for k in range(len(P))]
        top1 = [{mset[int(np.argmax(P[k, mi]))]} for k in range(len(P))]
        det = detector_theme_sets(d, voc)
        both = [c & dd for c, dd in zip(claims, det)]
        union = [c | dd for c, dd in zip(claims, det)]
        # hint-then-verify: detector claims, ordered by the model; fall back to the model's top-1 when detectors are silent
        htv = [dd if dd else t for dd, t in zip(det, top1)]
        r = dict(model_claims=understanding(claims, d, voc, MOTIFS), model_top1=understanding(top1, d, voc, MOTIFS),
                 detectors=understanding(det, d, voc, MOTIFS), model_and_detectors=understanding(both, d, voc, MOTIFS),
                 model_or_detectors=understanding(union, d, voc, MOTIFS),
                 detectors_else_model_top1=understanding(htv, d, voc, MOTIFS))
        r["by_band"] = {}
        for bd in ("0-1200", "1200-1600", "1600-2000", "2000-2400", "2400-4000"):
            sel = [k for k in range(len(P)) if bands(d["rating"][k]) == bd]
            sub = {kk: (v[sel] if isinstance(v, np.ndarray) else [v[i] for i in sel]) for kk, v in d.items()}
            r["by_band"][bd] = dict(model_top1=understanding([top1[i] for i in sel], sub, voc, MOTIFS)["hit"],
                                    model_claims=understanding([claims[i] for i in sel], sub, voc, MOTIFS)["hit"],
                                    detectors=understanding([det[i] for i in sel], sub, voc, MOTIFS)["hit"], n=len(sel))
        rep[name] = r
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(rep, open(a.out, "w"), indent=1)
    print(json.dumps({k: rep["test2"][k] for k in rep["test2"] if k != "by_band"}, indent=1))
    print(json.dumps(rep["test2"]["by_band"], indent=1))
    print("hold", {k: round(v, 3) for k, v in rep["hold"].items() if isinstance(v, float)})


if __name__ == "__main__":
    main()
