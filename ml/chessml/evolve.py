"""Generational search: parents = best configs so far, children = random mutations + hypotheses written by the
researcher between generations (ml/hypotheses/gen_<k>.json, each with a "why").

usage: python -m chessml.evolve --gen 1 --minutes 5 --children 2
Every run is appended to runs/registry.jsonl; the generation summary goes to runs/gen_<k>.json.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import random

from .train import DEFAULT, RUNS, train

HERE = os.path.dirname(os.path.abspath(__file__))
HYP = os.path.join(HERE, "..", "hypotheses")

SPACE = dict(d=[64, 96, 128, 192], layers=[2, 3, 4, 6, 8], heads=[2, 4, 8], dropout=[0.0, 0.1, 0.2],
             lr=[3e-4, 6e-4, 1e-3, 2e-3], batch=[128, 256, 512], w_det=[0.0, 0.25, 0.5, 1.0],
             w_sq=[0.0, 0.25, 0.5, 1.0], w_meta=[0.0, 0.2], mirror=[True, False], label_smooth=[0.0, 0.05],
             e=[8, 16, 24])


def registry() -> list[dict]:
    p = os.path.join(RUNS, "registry.jsonl")
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def full_cfg(r: dict) -> dict:
    return json.load(open(os.path.join(RUNS, r["name"], "result.json")))["cfg"]


def mutate(cfg: dict, rng: random.Random, k: int = 2) -> dict:
    c = copy.deepcopy(cfg)
    keys = [x for x in SPACE if not (c["arch"] == "cnn" and x in ("heads", "dropout", "e"))]
    for key in rng.sample(keys, k):
        c[key] = rng.choice([v for v in SPACE[key] if v != c.get(key)])
    if c["arch"] == "tf" and c["d"] % c["heads"]:
        c["heads"] = 4
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen", type=int, required=True)
    ap.add_argument("--minutes", type=float, default=5)
    ap.add_argument("--parents", type=int, default=2)
    ap.add_argument("--children", type=int, default=1, help="random mutations per parent")
    a = ap.parse_args()
    rng = random.Random(a.gen)
    reg = registry()
    pop = []
    if reg and a.children:
        best = sorted(reg, key=lambda r: -r["fitness"])[:a.parents]
        for r in best:
            for i in range(a.children):
                c = mutate(full_cfg(r), rng)
                c["name"] = f"g{a.gen}_mut{len(pop)}_{r['name']}"[:60]
                c["why"] = f"random mutation of {r['name']} (fitness {r['fitness']:.4f})"
                pop.append(c)
    hp = os.path.join(HYP, f"gen_{a.gen}.json")
    if os.path.exists(hp):
        for h in json.load(open(hp)):
            base = full_cfg(next(r for r in reg if r["name"] == h["base"])) if h.get("base") else dict(DEFAULT)
            c = {**base, **h["cfg"], "name": f"g{a.gen}_{h['tag']}", "why": h["why"]}
            pop.append(c)
    results = []
    for c in pop:
        r = train(c, a.minutes)
        results.append(dict(name=r["name"], why=c.get("why"), fitness=r["fitness"], top1=r["val"]["top1_motif"],
                            top1_nm=r["val"]["top1_motif_nonmate"], f1=r["val"]["macro_f1_motif"], samples=r["samples"],
                            params=r["params"]))
        print(json.dumps(results[-1]), flush=True)
    json.dump(results, open(os.path.join(RUNS, f"gen_{a.gen}.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
