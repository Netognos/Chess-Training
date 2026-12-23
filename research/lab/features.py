"""Position feature vectors for the representation research (Phase 5).

board features : 101 hand-written features from nnue_explain.features (material, structure, mobility,
                 space, king safety ... for us / them / difference)
engine features: evaluation, MultiPV gaps, best-move character, search stability between two node counts
nnue           : the 3072 first-layer (accumulator) activations from the patched Stockfish 17.1 (`acts`)
"""
from __future__ import annotations

import math

import chess
import numpy as np

from nnue_explain.features import compute_features

from cu.engine import EnginePool

ENGINE_FEATURES = ["eval_clip", "eval_tanh", "is_mate", "gap12", "gap13", "best_capture", "best_check",
                   "best_promotion", "best_quiet", "best_piece_P", "best_piece_N", "best_piece_B", "best_piece_R",
                   "best_piece_Q", "best_piece_K", "volatility", "stable_best", "legal_moves", "in_check",
                   "captured_value"]
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def board_vector(fen: str) -> tuple[list[str], np.ndarray]:
    f = compute_features(chess.Board(fen))
    names = sorted(f)
    return names, np.array([float(f[k]) for k in names])


def engine_vectors(pool: EnginePool, fens: list[str], nodes_lo: int = 50_000, nodes_hi: int = 200_000) -> np.ndarray:
    lo = pool.analyse(fens, nodes=nodes_lo, multipv=1)
    hi = pool.analyse(fens, nodes=nodes_hi, multipv=3)
    out = []
    for fen, a, b in zip(fens, lo, hi):
        bd = chess.Board(fen)
        if not b.best:
            out.append([0.0] * len(ENGINE_FEATURES))
            continue
        v = b.best.value
        clip = max(-1500, min(1500, v))
        g12 = (v - b.lines[1].value) if len(b.lines) > 1 else 1500
        g13 = (v - b.lines[2].value) if len(b.lines) > 2 else 1500
        m = chess.Move.from_uci(b.best.pv[0])
        pt = bd.piece_type_at(m.from_square)
        cap = bd.is_capture(m)
        chk = bd.gives_check(m)
        row = [clip / 100, math.tanh(v / 400), float(b.best.mate is not None), min(g12, 1500) / 100, min(g13, 1500) / 100,
               float(cap), float(chk), float(m.promotion is not None), float(not cap and not chk and not m.promotion)]
        row += [float(pt == t) for t in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)]
        va = a.best.value if a.best else v
        row += [abs(max(-1500, min(1500, va)) - clip) / 100, float(a.best is not None and a.best.pv[0] == b.best.pv[0]),
                float(bd.legal_moves.count()), float(bd.is_check()),
                float(VAL.get(bd.piece_type_at(m.to_square), 0)) if cap and bd.piece_type_at(m.to_square) else 0.0]
        out.append(row)
    return np.array(out, dtype=float)


def nnue_vectors(engine_path: str, fens: list[str]) -> np.ndarray:
    """First-layer activations (needs the patched binary with the `acts` command)."""
    from nnue_explain.engines import ModernEngine
    e = ModernEngine(engine_path)
    try:
        return np.array([e.activations(f).l1 for f in fens], dtype=np.float32)
    finally:
        e.close()
