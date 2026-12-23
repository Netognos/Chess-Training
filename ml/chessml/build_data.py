"""Build the training / validation / held-out arrays from the full Lichess puzzle CSV.

Excludes every puzzle id used anywhere in the research benchmarks (test, test2, dev, research, recognizer training)
so the old numbers stay comparable and test2 stays untouched.
usage: python -m chessml.build_data --csv /path/lichess_db_puzzle.csv --out data --train 1200000 --val 20000 --hold 20000
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import sys
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "research"))
from lab import concepts as C  # noqa: E402

from .encode import NB, NM, encode, squares_mask  # noqa: E402

META = {"short", "long", "veryLong", "oneMove", "master", "masterVsMaster", "superGM", "opening", "middlegame",
        "endgame", "advantage", "crushing", "equality"}


def excluded_ids() -> set[str]:
    ids = set()
    root = os.path.join(HERE, "..", "..", "benchmarks")
    for f in glob.glob(os.path.join(root, "puzzles", "*.jsonl")) + [os.path.join(root, "recognizer", "train_labels.jsonl")]:
        if os.path.exists(f):
            for l in open(f):
                try:
                    ids.add(json.loads(l)["id"])
                except Exception:  # noqa: BLE001
                    pass
    return ids


def work(rows):
    out = []
    for pid, fen, moves, rating, themes in rows:
        try:
            mv = moves.split()
            boards, mvs, n, start, sol = encode(fen, mv)
            ev = C.detect_tactics(start, sol)
            det = sorted({e.concept for e in ev})
            sq = squares_mask([s for e in ev for s in (e.squares or [])], start.turn)
            out.append((pid, boards, mvs, n, int(rating), themes.split(), det, sq))
        except Exception:  # noqa: BLE001
            continue
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--train", type=int, default=1_200_000)
    ap.add_argument("--val", type=int, default=20_000)
    ap.add_argument("--hold", type=int, default=20_000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    ex = excluded_ids()
    rows = []
    with open(a.csv) as f:
        r = csv.reader(f)
        next(r)
        for x in r:
            if x[0] not in ex:
                rows.append((x[0], x[1], x[2], x[3], x[7]))
    rng = np.random.RandomState(a.seed)
    idx = rng.permutation(len(rows))
    need = a.val + a.hold + a.train
    rows = [rows[i] for i in idx[:need]]
    chunks = [rows[i:i + 5000] for i in range(0, len(rows), 5000)]
    res = []
    with Pool(a.workers) as p:
        for k, part in enumerate(p.imap(work, chunks)):
            res += part
            if k % 20 == 0:
                print(f"{len(res)}/{need}", flush=True)
    theme_vocab = sorted({t for r in res for t in r[5] if t not in META})
    meta_vocab = sorted(META)
    det_vocab = sorted({d for r in res for d in r[6]})
    os.makedirs(a.out, exist_ok=True)
    splits = {"val": res[:a.val], "hold": res[a.val:a.val + a.hold], "train": res[a.val + a.hold:]}
    for name, rs in splits.items():
        n = len(rs)
        T = np.zeros((n, len(theme_vocab)), dtype=np.uint8)
        M = np.zeros((n, len(meta_vocab)), dtype=np.uint8)
        D = np.zeros((n, len(det_vocab)), dtype=np.uint8)
        ti, mi, di = ({t: i for i, t in enumerate(v)} for v in (theme_vocab, meta_vocab, det_vocab))
        for j, r in enumerate(rs):
            for t in r[5]:
                if t in ti:
                    T[j, ti[t]] = 1
                elif t in mi:
                    M[j, mi[t]] = 1
            for d in r[6]:
                D[j, di[d]] = 1
        np.savez(os.path.join(a.out, f"{name}.npz"),
                 boards=np.stack([r[1] for r in rs]), moves=np.stack([r[2] for r in rs]),
                 nply=np.array([r[3] for r in rs], dtype=np.uint8), rating=np.array([r[4] for r in rs], dtype=np.int16),
                 themes=T, meta=M, det=D, detsq=np.stack([r[7] for r in rs]))
        with open(os.path.join(a.out, f"{name}_ids.txt"), "w") as f:
            f.write("\n".join(r[0] for r in rs))
    json.dump(dict(themes=theme_vocab, meta=meta_vocab, det=det_vocab, nb=NB, nm=NM, excluded=len(ex),
                   sizes={k: len(v) for k, v in splits.items()}), open(os.path.join(a.out, "vocab.json"), "w"), indent=1)
    print("done", {k: len(v) for k, v in splits.items()}, len(theme_vocab), len(det_vocab))


if __name__ == "__main__":
    main()
