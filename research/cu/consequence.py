"""Why the opponent's reply hurts, when 'it allows X' alone would only name the reply.

Every answer is a fact that holds on the board right after the reply (or, for lost castling, inside the first moves
of the shown line) and that the better move avoids. No fact found: '' (the review then says nothing extra).
"""
from __future__ import annotations

import chess

from .positional import PN, VAL, safe_squares


def _see(b: chess.Board, sq: int, col: chess.Color) -> int:
    from .tactic_words import see_square
    return see_square(b, sq, col)


def _play(b: chess.Board, line: list, n: int) -> list:
    """Boards after each of the first n legal moves of the line (b itself is not changed)."""
    x, out = b.copy(stack=False), []
    for u in line[:n]:
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            break
        x.push(m)
        out.append(x.copy(stack=False))
    return out


def _loses_castling(b: chess.Board, line: list, us: chess.Color) -> str:
    """The king move of `us` in the line that gives up castling (and is not castling itself)."""
    x = b.copy(stack=False)
    for u in line[:8]:
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            return ""
        if x.turn == us and x.is_castling(m):
            return ""
        if x.turn == us and x.piece_type_at(m.from_square) == chess.KING and x.has_castling_rights(us):
            return x.san(m)
        x.push(m)
    return ""


def why_reply(fen: str, line: list, best: list | None = None) -> str:
    """fen: before the move played; line: [move played, reply, ...]; best: the engine's line instead (UCI moves)."""
    if len(line) < 2:
        return ""
    b0 = chess.Board(fen)
    us = b0.turn
    mv, rep = chess.Move.from_uci(line[0]), chess.Move.from_uci(line[1])
    bs = _play(b0, line, 2)
    if len(bs) < 2:
        return ""
    b1, b2 = bs                                       # after the move, after the reply (we are to move)
    recapture = b0.is_capture(mv) and rep.to_square == mv.to_square
    lead = "it takes back and " if recapture else "it "
    # 1. the reply attacks a piece that was not in danger before: a tempo
    hits = [s for s in b2.pieces(chess.QUEEN, us) | b2.pieces(chess.ROOK, us) | b2.pieces(chess.BISHOP, us) | b2.pieces(chess.KNIGHT, us)
            if _see(b2, s, not us) > 0 and _see(b1, s, not us) <= 0]
    if hits and not b2.is_check():
        hits.sort(key=lambda s: -VAL[b2.piece_type_at(s)])
        nm = " and ".join(f"the {PN[b2.piece_type_at(s)]} on {chess.square_name(s)}" for s in hits[:2])
        return f"{lead}attacks {nm}" + (" at the same time" if len(hits) > 1 else "")
    # 2. the king can no longer castle, and with the better move it could
    k = _loses_castling(b0, line, us)
    if k and not _loses_castling(b0, best or [], us):
        return f"later {k} is needed, and the king can no longer castle"
    # 3. the move played took a piece that was pinned: the pin is gone
    if recapture:
        for a in b0.pieces(chess.BISHOP, us) | b0.pieces(chess.ROOK, us) | b0.pieces(chess.QUEEN, us):
            if a == mv.from_square or mv.to_square not in b0.attacks(a):
                continue
            x = b0.copy(stack=False)
            x.remove_piece_at(mv.to_square)
            for t in x.attacks(a) - b0.attacks(a):
                if x.color_at(t) == (not us) and x.piece_type_at(t) in (chess.KING, chess.QUEEN) and \
                        VAL[b0.piece_type_at(a)] < 9 and t not in b2.attacks(a):
                    return (f"it takes back, and the pin on the {PN[b0.piece_type_at(mv.to_square)]} "
                            f"by the {PN[b0.piece_type_at(a)]} on {chess.square_name(a)} is gone")
    # 4. the reply takes the last good squares of a piece
    for s in b2.pieces(chess.QUEEN, us) | b2.pieces(chess.ROOK, us) | b2.pieces(chess.BISHOP, us) | b2.pieces(chess.KNIGHT, us):
        n1, n2 = len(safe_squares(b1, s)), len(safe_squares(b2, s))
        if n2 <= 1 and n1 >= 3 and s not in (chess.A1, chess.H1, chess.A8, chess.H8):
            return f"{lead}leaves the {PN[b2.piece_type_at(s)]} on {chess.square_name(s)} with {n2 or 'no'} safe square{'s' if n2 != 1 else ''}"
    # 5. a rook that gets in: the 7th rank with something to attack, or an open file
    if b1.piece_type_at(rep.from_square) == chess.ROOK and not b1.is_capture(rep):
        r = chess.square_rank(rep.to_square)
        if r == (6 if not us == chess.WHITE else 1) and _see(b2, rep.to_square, us) <= 0:
            t = [s for s in b2.attacks(rep.to_square) if b2.color_at(s) == us and chess.square_rank(s) == r and b2.piece_type_at(s) != chess.KING]
            return "the rook reaches the 7th rank" + (f" and attacks the {PN[b2.piece_type_at(t[0])]} on {chess.square_name(t[0])}" if t else "")
    return ""
