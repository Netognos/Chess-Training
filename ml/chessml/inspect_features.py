"""Show the top puzzles of the network's own features (from analyse.py output), in chess terms, so a human can
name them: the solution in SAN, the pieces that move, and the Lichess themes.
usage: python -m chessml.inspect_features --analysis ../benchmarks/ml/analysis_X.json --features 14 25 --k 6
"""
from __future__ import annotations

import argparse
import csv
import json

import chess

CSV = "/home/claude/data_dl/puz.csv"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--analysis", required=True)
    ap.add_argument("--features", type=int, nargs="+", required=True)
    ap.add_argument("--k", type=int, default=6)
    a = ap.parse_args()
    rep = json.load(open(a.analysis))
    want = {}
    for f in rep["own_features"]:
        if f["feature"] in a.features:
            for u in f["examples"][:a.k]:
                want[u.rsplit("/", 1)[1]] = f["feature"]
    rows = {}
    with open(CSV) as fh:
        r = csv.reader(fh)
        next(r)
        for x in r:
            if x[0] in want:
                rows[x[0]] = x
    for f in a.features:
        meta = next(x for x in rep["own_features"] if x["feature"] == f)
        print(f"\n=== feature {f}: best match {meta['best_match']} ({meta['corr']}), stability {meta['stability']}, "
              f"top themes {meta['top50_themes']}")
        for pid, ff in want.items():
            if ff != f or pid not in rows:
                continue
            x = rows[pid]
            b = chess.Board(x[1])
            mv = x[2].split()
            b.push_uci(mv[0])
            san, y = [], b.copy()
            for u in mv[1:]:
                m = chess.Move.from_uci(u)
                san.append(y.san(m))
                y.push(m)
            side = "White" if b.turn else "Black"
            print(f"  {pid} ({x[3]}) {side}: {' '.join(san)} | themes: {x[7]}")


if __name__ == "__main__":
    main()
