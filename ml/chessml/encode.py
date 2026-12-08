"""Puzzle -> compact arrays, always from the solver's point of view (board mirrored and colours swapped for Black).

boards : uint8 [NB, 64]  piece code per square; 0 empty, 1..6 solver P N B R Q K, 7..12 opponent
         slot 0 = before the opponent's last move, slot 1 = puzzle start, slot 1+k = after solution ply k
moves  : uint8 [NM, 2]   from/to square of the opponent's last move (row 0) and solution plies (rows 1..); 64 = none
nply   : number of solution plies kept (<= MAXPLY)
"""
from __future__ import annotations

import chess
import numpy as np

MAXPLY = 8
NB = MAXPLY + 2
NM = MAXPLY + 1
NONE = 64


def _sq(sq: int, flip: bool) -> int:
    return chess.square_mirror(sq) if flip else sq


def board_codes(b: chess.Board, solver: chess.Color) -> np.ndarray:
    flip = solver == chess.BLACK
    out = np.zeros(64, dtype=np.uint8)
    for sq, p in b.piece_map().items():
        out[_sq(sq, flip)] = p.piece_type + (0 if p.color == solver else 6)
    return out


def encode(fen: str, moves: list[str]) -> tuple[np.ndarray, np.ndarray, int, chess.Board, list[str]]:
    """fen = position BEFORE the opponent's move; moves[0] = opponent's move, moves[1:] = solution."""
    b = chess.Board(fen)
    pre = b.copy()
    b.push_uci(moves[0])
    solver = b.turn
    flip = solver == chess.BLACK
    sol = moves[1:1 + MAXPLY]
    boards = np.zeros((NB, 64), dtype=np.uint8)
    mv = np.full((NM, 2), NONE, dtype=np.uint8)
    boards[0] = board_codes(pre, solver)
    m0 = chess.Move.from_uci(moves[0])
    mv[0] = (_sq(m0.from_square, flip), _sq(m0.to_square, flip))
    start = b.copy()
    boards[1] = board_codes(b, solver)
    for k, u in enumerate(sol):
        m = chess.Move.from_uci(u)
        mv[k + 1] = (_sq(m.from_square, flip), _sq(m.to_square, flip))
        b.push(m)
        boards[k + 2] = board_codes(b, solver)
    for k in range(len(sol) + 2, NB):          # pad with the last board
        boards[k] = boards[len(sol) + 1]
    return boards, mv, len(sol), start, sol


def squares_mask(names: list[str], solver: chess.Color) -> np.ndarray:
    m = np.zeros(64, dtype=np.uint8)
    for n in names:
        try:
            m[_sq(chess.parse_square(n), solver == chess.BLACK)] = 1
        except ValueError:
            pass
    return m


def encode_from_start(fen: str, sol: list[str]):
    """Like encode(), when the opponent's last move is unknown: slot 0 = the start position, no last move."""
    b = chess.Board(fen)
    solver = b.turn
    flip = solver == chess.BLACK
    sol = sol[:MAXPLY]
    boards = np.zeros((NB, 64), dtype=np.uint8)
    mv = np.full((NM, 2), NONE, dtype=np.uint8)
    boards[0] = boards[1] = board_codes(b, solver)
    for k, u in enumerate(sol):
        m = chess.Move.from_uci(u)
        mv[k + 1] = (_sq(m.from_square, flip), _sq(m.to_square, flip))
        b.push(m)
        boards[k + 2] = board_codes(b, solver)
    for k in range(len(sol) + 2, NB):
        boards[k] = boards[len(sol) + 1]
    return boards, mv, len(sol)
