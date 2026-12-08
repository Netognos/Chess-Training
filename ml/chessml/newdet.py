"""Two new rule detectors written from features the network discovered (docs/ml/lab-notebook.md, gens 5 and 8).

second_recapture   "counting on one square": the solver captures on X, the opponent recaptures on X, and the solver
                   takes again on X with another piece, ending up ahead in material on that square.
                   Network feature: Bxf7+ Rxf7 Qxf7+, Ne7+ Rxe7 Rxe7.
guard_then_target  "take the guard, then take what it guarded": the solver captures a unit G that defended a target T;
                   after the recapture the solver captures T (on another square).
                   Network feature: Nxd5 cxd5 Qxc7, Bxf3 Qxf3 Bxg5.
Both run on the solution line only (no engine). Evidence squares: X, or G's and T's squares.
usage: python -m chessml.newdet   (writes data/newdet_<split>.npz aligned with <split>_ids.txt)
"""
from __future__ import annotations

import csv
import os
from multiprocessing import Pool

import chess
import numpy as np

from .encode import squares_mask

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
CSV = "/home/claude/data_dl/puz.csv"
V = {None: 1, chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
NAMES = ["second-recapture", "guard-then-target"]


def detect(start: chess.Board, sol: list[str]) -> tuple[list[int], list[str]]:
    hits, sqs = [0, 0], []
    b = start.copy()
    boards, moves = [b.copy()], []
    for u in sol:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        moves.append(m)
        b.push(m)
        boards.append(b.copy())
    for k in range(0, len(moves) - 2, 2):
        m0, m1, m2 = moves[k], moves[k + 1], moves[k + 2]
        b0, b1, b2 = boards[k], boards[k + 1], boards[k + 2]
        if not (b0.is_capture(m0) and b1.is_capture(m1) and b2.is_capture(m2)):
            continue
        # A: three captures on the same square, the last by a different solver unit, solver ahead afterwards
        if m0.to_square == m1.to_square == m2.to_square and m2.from_square != m0.to_square:
            got = V[b0.piece_type_at(m0.to_square)] + V[b2.piece_type_at(m2.to_square)]
            lost = V[b1.piece_type_at(m1.to_square)]
            if got > lost:
                hits[0] = 1
                sqs.append(chess.square_name(m0.to_square))
        # B: m0 takes a guard G; G defended target T (on another square) that m2 then takes
        g_sq = m0.to_square
        g = b0.piece_at(g_sq)
        t_sq = m2.to_square
        if g and t_sq != g_sq and t_sq != m1.to_square and b0.piece_at(t_sq) and b0.color_at(t_sq) == g.color:
            if t_sq in b0.attacks(g_sq) and V[b0.piece_type_at(t_sq)] >= 1:
                # T was not simply loose before: it was defended only through G (or G was one of its defenders)
                hits[1] = 1
                sqs += [chess.square_name(g_sq), chess.square_name(t_sq)]
    return hits, sqs


def work(rows):
    out = []
    for fen, moves in rows:
        b = chess.Board(fen)
        mv = moves.split()
        b.push_uci(mv[0])
        h, s = detect(b, mv[1:9])
        out.append((h, squares_mask(s, b.turn)))
    return out


def main():
    want = {}
    for split in ("train", "val", "hold"):
        for i, pid in enumerate(open(os.path.join(DATA, f"{split}_ids.txt")).read().split("\n")):
            want[pid] = (split, i)
    rows = {s: {} for s in ("train", "val", "hold")}
    with open(CSV) as f:
        r = csv.reader(f)
        next(r)
        for x in r:
            if x[0] in want:
                s, i = want[x[0]]
                rows[s][i] = (x[1], x[2])
    for s, d in rows.items():
        n = len(d)
        items = [d[i] for i in range(n)]
        chunks = [items[i:i + 5000] for i in range(0, n, 5000)]
        with Pool(2) as p:
            res = [r for part in p.map(work, chunks) for r in part]
        np.savez(os.path.join(DATA, f"newdet_{s}.npz"), det=np.array([r[0] for r in res], dtype=np.uint8),
                 detsq=np.array([r[1] for r in res], dtype=np.uint8))
        print(s, n, np.array([r[0] for r in res]).mean(0), flush=True)


if __name__ == "__main__":
    main()
