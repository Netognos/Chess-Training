"""Dynamic piece values: what is each piece worth HERE, by the engine's own search?

value(piece) = result(position) - result(position without that piece), both searched.
Two scales:
  cp  - Stockfish centipawns (normalised winning chances; fine for ranking in one position)
  es  - expected score from Stockfish's WDL model: (win + draw/2) / 1000, 0..1.
        Bounded, so it doesn't explode in won positions (K+Q vs K: queen = 0.5, win -> draw).
Activity index = cp value / nominal value of that piece type (P 100, N/B 300, R 500, Q 900):
  > 1 the piece does more than its material, < 1 it is passive.
Limitation: when the position is won either way, es saturates (every piece ~0); use cp then.
"""
from __future__ import annotations

import chess
import chess.engine

from .engines import MATE_CP, ModernEngine

NOMINAL = {chess.PAWN: 100, chess.KNIGHT: 300, chess.BISHOP: 300, chess.ROOK: 500, chess.QUEEN: 900}


def _eval(engine: ModernEngine, board: chess.Board, pov: chess.Color, nodes: int):
    info = engine.uci.analyse(board, chess.engine.Limit(nodes=nodes), game=object())
    sc = info["score"].pov(pov)
    cp = max(-MATE_CP, min(MATE_CP, sc.score(mate_score=MATE_CP)))
    wdl = info.get("wdl")
    es = wdl.pov(pov).expectation() if wdl is not None else None
    return cp, es


def _flip(board: chess.Board) -> chess.Board | None:
    """Same position, other side to move (a 'pass'); None if that is illegal (side not to move in check)."""
    b = board.copy(stack=False)
    b.turn = not b.turn
    b.ep_square = None
    b.clear_stack()
    return b if b.is_valid() else None


def dynamic_values(engine: ModernEngine, fen: str, nodes: int = 300_000, tempo_check: bool = False) -> list[dict]:
    """tempo_check: also measure every removal with the OPPONENT to move (root likewise), so a
    piece whose removal only matters because of a one-move threat (e.g. a pawn blocking Rxf5)
    is exposed: value_reply ~ 0 while value_cp is large -> tempo artefact."""
    engine.uci.configure({"UCI_ShowWDL": True})
    board = chess.Board(fen)
    pov = board.turn
    cp0, es0 = _eval(engine, board, pov, nodes)
    fb = _flip(board) if tempo_check else None
    cp0r = _eval(engine, fb, pov, nodes)[0] if fb is not None else None
    out = []
    for sq, pc in board.piece_map().items():
        if pc.piece_type == chess.KING:
            continue
        b = board.copy(stack=False)
        b.remove_piece_at(sq)
        b.castling_rights = b.clean_castling_rights()   # a removed rook takes its castling right with it
        b.clear_stack()
        if not b.is_valid():
            continue
        cp, es = _eval(engine, b, pov, nodes)
        sign = 1 if pc.color == pov else -1          # value to its OWN side
        v_cp = sign * (cp0 - cp)
        row = dict(square=chess.square_name(sq), piece=pc.symbol(), side="ours" if pc.color == pov else "theirs",
                   value_cp=int(v_cp), value_es=round(sign * (es0 - es), 3) if es is not None else None,
                   nominal=NOMINAL[pc.piece_type], activity=round(v_cp / NOMINAL[pc.piece_type], 2))
        if cp0r is not None:
            fr = _flip(b)
            if fr is not None:
                v_r = sign * (cp0r - _eval(engine, fr, pov, nodes)[0])
                row["value_reply_cp"] = int(v_r)
                # robust value: what survives when the other side may move first
                row["robust_cp"] = int(min(v_cp, v_r, key=abs)) if (v_cp > 0) == (v_r > 0) else 0
                # artefact = the value (mostly) VANISHES once the opponent may move first
                row["tempo_artefact"] = abs(v_r) < 0.5 * abs(v_cp) and abs(v_cp) - abs(v_r) >= 100
        out.append(row)
    out.sort(key=lambda r: (r["side"], -r["activity"]))
    return [dict(root_cp=cp0, root_es=es0)] + out


def square_values(engine: ModernEngine, fen: str, from_sq: str, nodes: int = 600_000) -> list[dict]:
    """Value of ONE piece on each square it can move to: play the move, then compare the
    position with and without that piece (same side to move). A piece that is lost on a square
    anyway is worth ~0 there; a safe, active square keeps (or raises) its full value."""
    engine.uci.configure({"UCI_ShowWDL": True})
    board = chess.Board(fen)
    pov, src = board.turn, chess.parse_square(from_sq)
    out = []
    for m in [m for m in board.legal_moves if m.from_square == src]:
        b = board.copy()
        b.push(m)
        cp, _ = _eval(engine, b, pov, nodes)
        nb = b.copy(stack=False)
        nb.remove_piece_at(m.to_square)
        nb.clear_stack()
        if not nb.is_valid():
            continue
        cp2, _ = _eval(engine, nb, pov, nodes)
        out.append(dict(move=board.san(m), square=chess.square_name(m.to_square), eval_cp=cp, worth_cp=cp - cp2))
    out.sort(key=lambda r: -r["eval_cp"])
    return out
