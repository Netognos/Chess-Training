"""Piece-level attribution (vocabulary fix).

Whole-board counts ("mobility +3") can't say *which* piece makes a move good.
Stockfish's own `eval` prints "NNUE derived piece values": for every piece,
how much the network's evaluation drops if that piece is removed. These are
the network's own valuations of individual pieces, on concrete squares.

Here every piece gets an identity at the root (its starting square), which is
followed through each line, so we can say:
  "after Nd5 ... (best line) the white knight from f4 is worth +1.3 more than
   after the 2nd-best line, and Black's bishop from c8 is worth 0.6 less."

Claims made this way name concrete pieces and squares, so they can be tested
causally by the engine (see scripts/faithfulness.py).
"""
from __future__ import annotations

from dataclasses import dataclass

import chess

from .engines import ModernEngine


def track(board: chess.Board, moves: list[str]) -> tuple[chess.Board, dict[int, int]]:
    """Play `moves` from `board`. Returns the final board and {root_square: current_square}
    for every root piece still on the board (captured pieces are dropped)."""
    b = board.copy()
    where = {sq: sq for sq in b.piece_map()}           # root id -> current square
    at = {sq: sq for sq in b.piece_map()}              # current square -> root id
    for u in moves:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        if b.is_en_passant(mv):
            cap_sq = mv.to_square + (-8 if b.turn == chess.WHITE else 8)
        else:
            cap_sq = mv.to_square if b.piece_at(mv.to_square) else None
        if cap_sq is not None and cap_sq in at:
            where.pop(at.pop(cap_sq), None)
        if b.is_castling(mv):
            rank = chess.square_rank(mv.from_square)
            kingside = chess.square_file(mv.to_square) > chess.square_file(mv.from_square)
            r_from = chess.square(7 if kingside else 0, rank)
            r_to = chess.square(5 if kingside else 3, rank)
            # python-chess may encode castling as king-takes-rook in chess960 style; standard here
            if r_from in at:
                rid = at.pop(r_from)
                at[r_to], where[rid] = rid, r_to
        pid = at.pop(mv.from_square, None)
        if pid is not None:
            at[mv.to_square], where[pid] = pid, mv.to_square
        b.push(mv)
    return b, where


@dataclass
class PieceDelta:
    root_square: str
    piece: str            # e.g. 'N' (white knight) / 'b' (black bishop)
    ours: bool            # belongs to the root side to move
    sq_best: str | None   # where it stands at the quiet end of the best line
    sq_alt: str | None    # ... of the alternative line
    value_best: float     # its NNUE value there, root perspective, pawns (0 = captured)
    value_alt: float
    delta: float          # value_best - value_alt (root perspective)


def piece_deltas(engine: ModernEngine, root: chess.Board, line_best: list[str],
                 line_alt: list[str]) -> list[PieceDelta]:
    """Per-piece value difference between the quiet ends of two lines."""
    rt = root.turn
    sign = 1 if rt == chess.WHITE else -1            # piece values are White-relative
    b1, w1 = track(root, line_best)
    b2, w2 = track(root, line_alt)
    v1, v2 = engine.piece_values(b1.fen()), engine.piece_values(b2.fen())
    out = []
    for sq, pc in root.piece_map().items():
        if pc.piece_type == chess.KING:
            continue
        s1, s2 = w1.get(sq), w2.get(sq)
        a = sign * v1.get(chess.square_name(s1), 0.0) if s1 is not None else 0.0
        c = sign * v2.get(chess.square_name(s2), 0.0) if s2 is not None else 0.0
        out.append(PieceDelta(chess.square_name(sq), pc.symbol(), pc.color == rt,
                              chess.square_name(s1) if s1 is not None else None,
                              chess.square_name(s2) if s2 is not None else None, a, c, a - c))
    out.sort(key=lambda p: -abs(p.delta))
    return out


def describe(p: PieceDelta) -> str:
    names = {"p": "pawn", "n": "knight", "b": "bishop", "r": "rook", "q": "queen"}
    who = "our" if p.ours else "the opponent's"
    where = f"on {p.sq_best}" if p.sq_best else "(captured)"
    trend = "more" if p.delta > 0 else "less"
    if not p.ours:
        trend = "less" if p.delta > 0 else "more"   # for opponent pieces root-perspective flips
    return (f"{who} {names[p.piece.lower()]} from {p.root_square} ends {where} and is worth "
            f"{abs(p.delta):.2f} pawns {trend} than in the alternative line")
