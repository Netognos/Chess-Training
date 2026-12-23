"""Build the puzzle sets (Phase 6 + Phase 5 data).

Source: Lichess puzzle database (CC0) via the FeXd/puzzle-chess mirror (id, FEN, moves, rating; no themes).
Ground-truth themes are recomputed with Lichess's tagger from the KNOWN solution (cu.groundtruth); the
tagger needs the puzzle's evaluation (mate puzzles use the special value, others an engine eval).

Splits (disjoint, fixed seed, stratified by rating band):
  test     : 50 per band x 6 bands = 300  (never used for tuning)
  dev      : 20 per band x 6 bands = 120  (allowed for developing detectors)
  research : 3000 others               (PCA / representation experiments)

usage: python lab/scripts/prepare_puzzles.py --csv puzzles.csv --out ../benchmarks/puzzles [--nodes 300000]
"""
import argparse
import csv
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402

from cu.engine import EnginePool  # noqa: E402
from lab.groundtruth import MATE_CP, themes  # noqa: E402

BANDS = [(400, 800), (800, 1200), (1200, 1600), (1600, 2000), (2000, 2400), (2400, 3200)]


def band_of(r):
    for lo, hi in BANDS:
        if lo <= r < hi:
            return f"{lo}-{hi}"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--nodes", type=int, default=300_000)
    ap.add_argument("--seed", type=int, default=20261207)
    ap.add_argument("--research", type=int, default=3000)
    a = ap.parse_args()
    rows = [r for r in csv.reader(open(a.csv)) if len(r) >= 4]
    rng = random.Random(a.seed)
    rng.shuffle(rows)
    by_band = {}
    for r in rows:
        b = band_of(int(r[3]))
        if b:
            by_band.setdefault(b, []).append(r)
    test, dev, rest = [], [], []
    for b, rs in by_band.items():
        test += [(x, b) for x in rs[:50]]
        dev += [(x, b) for x in rs[50:70]]
        rest += [(x, b) for x in rs[70:]]
    rng.shuffle(rest)
    research = rest[:a.research]
    os.makedirs(a.out, exist_ok=True)
    allsets = {"test": test, "dev": dev, "research": research}
    # solver positions and evaluation for the tagger
    items = []
    for name, lst in allsets.items():
        for (pid, fen, moves, rating), band in lst:
            mv = moves.split()
            b = chess.Board(fen)
            b.push(chess.Move.from_uci(mv[0]))
            items.append(dict(set=name, id=pid, fen_before=fen, opponent_move=mv[0], fen=b.fen(),
                              solution=mv[1:], rating=int(rating), band=band))
    need_eval = []
    for it in items:
        b = chess.Board(it["fen"])
        for u in it["solution"]:
            b.push(chess.Move.from_uci(u))
        it["mate"] = b.is_checkmate()
        if not it["mate"]:
            need_eval.append(it)
    with EnginePool() as pool:
        res = pool.analyse([it["fen"] for it in need_eval], nodes=a.nodes)
    for it, r in zip(need_eval, res):
        it["cp"] = r.best.value if r.best else 0
    for it in items:
        if it["mate"]:
            it["cp"] = MATE_CP
        it["gt_themes"] = themes(it["id"], it["fen_before"], [it["opponent_move"]] + it["solution"], it["cp"])
    for name in allsets:
        with open(os.path.join(a.out, f"{name}.jsonl"), "w") as fh:
            for it in items:
                if it["set"] == name:
                    fh.write(json.dumps(it) + "\n")
    print({k: len(v) for k, v in allsets.items()})


if __name__ == "__main__":
    main()
