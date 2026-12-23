"""What kind of ending is on the board, and the rule of endgame play a move follows (rook behind the passed pawn, active king ...)."""
from __future__ import annotations

import chess

from .basics import balance as material



def _pieces(b, col):
    return {pt: len(b.pieces(pt, col)) for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)}


def kind(b: chess.Board) -> str:
    w, k = _pieces(b, chess.WHITE), _pieces(b, chess.BLACK)
    tot = {pt: w[pt] + k[pt] for pt in w}
    if not any(tot.values()):
        return "pawn ending"
    if tot[chess.QUEEN] and not (tot[chess.ROOK] or tot[chess.BISHOP] or tot[chess.KNIGHT]):
        return "queen ending"
    if tot[chess.ROOK] and not (tot[chess.QUEEN] or tot[chess.BISHOP] or tot[chess.KNIGHT]):
        return "rook ending"
    if not tot[chess.QUEEN] and not tot[chess.ROOK]:
        if w[chess.BISHOP] == 1 and k[chess.BISHOP] == 1 and not tot[chess.KNIGHT]:
            wb, bb = next(iter(b.pieces(chess.BISHOP, chess.WHITE))), next(iter(b.pieces(chess.BISHOP, chess.BLACK)))
            same = (chess.square_file(wb) + chess.square_rank(wb)) % 2 == (chess.square_file(bb) + chess.square_rank(bb)) % 2
            return "same-coloured bishops" if same else "opposite-coloured bishops"
        return "minor-piece ending"
    if tot[chess.ROOK] and (tot[chess.BISHOP] or tot[chess.KNIGHT]) and not tot[chess.QUEEN]:
        return "rook and minor piece ending"
    return "ending"


def _passers(b, col):
    out = []
    for p in b.pieces(chess.PAWN, col):
        f, r = chess.square_file(p), chess.square_rank(p)
        ahead = range(r + 1, 8) if col == chess.WHITE else range(r - 1, -1, -1)
        if not any(b.piece_at(chess.square(ff, rr)) == chess.Piece(chess.PAWN, not col)
                   for ff in (f - 1, f, f + 1) if 0 <= ff <= 7 for rr in ahead):
            out.append(p)
    return out


def _front(sq, col, n=1):
    r = chess.square_rank(sq) + (n if col == chess.WHITE else -n)
    return chess.square(chess.square_file(sq), r) if 0 <= r <= 7 else None


def _rook_behind(b, pawn, col):
    """Is a rook of `col` on the pawn's file behind it (from the pawn owner's side) with nothing in between?"""
    owner = b.color_at(pawn)
    step = -1 if owner == chess.WHITE else 1
    r = chess.square_rank(pawn) + step
    while 0 <= r <= 7:
        p = b.piece_at(chess.square(chess.square_file(pawn), r))
        if p is not None:
            return p == chess.Piece(chess.ROOK, col)
        r += step
    return False


def move_reason(b: chess.Board, m: chess.Move) -> str | None:
    """Why a move is good in endgame terms, if it follows one of the rules."""
    us = b.turn
    pt = b.piece_type_at(m.from_square)
    a = b.copy(stack=False)
    a.push(m)
    if b.gives_check(m):
        return "it gains a tempo with check"
    if pt == chess.PAWN and m.from_square in _passers(b, us):
        return "it pushes the passed pawn"
    if pt == chess.ROOK:
        for p in _passers(a, us) + _passers(a, not us):
            if _rook_behind(a, p, us) and not _rook_behind(b, p, us):
                return f"it puts the rook behind the passed pawn on {chess.square_name(p)}"
        if b.king(not us) is not None:
            ek = b.king(not us)
            f_ = chess.square_file(m.to_square)
            if f_ != chess.square_file(m.from_square) and abs(f_ - chess.square_file(ek)) == 1 and \
                    not any(a.piece_type_at(chess.square(f_, r)) == chess.PAWN for r in range(8)):
                return "it cuts the enemy king off along the file"
    if pt == chess.KING and not b.pieces(chess.QUEEN, not us):     # with the enemy queen still on, a king walk is no "activation"
        ps = _passers(b, us) + _passers(b, not us)
        if ps:
            p = min(ps, key=lambda s: chess.square_distance(m.to_square, s))
            if chess.square_distance(m.to_square, p) < chess.square_distance(m.from_square, p):
                return f"it brings the king closer to the passed pawn on {chess.square_name(p)}"
        c = chess.square_distance(m.to_square, chess.E4) + chess.square_distance(m.to_square, chess.D5)
        if c < chess.square_distance(m.from_square, chess.E4) + chess.square_distance(m.from_square, chess.D5) and \
                2 <= chess.square_file(m.to_square) <= 5 and 2 <= chess.square_rank(m.to_square) <= 5:
            return "it activates the king towards the centre"
    if b.is_capture(m) and b.piece_type_at(m.to_square) not in (None, chess.PAWN) and material(b, us) >= 2:
        return "it trades pieces while ahead in material"
    for p in _passers(b, not us):
        f = _front(p, not us)
        if f == m.to_square:
            return f"it blockades the passed pawn on {chess.square_name(p)}"
    return None
