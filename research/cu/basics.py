"""Names, values and small board questions that every module needs, in one place."""
from __future__ import annotations

import chess

PN = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
BAD = ("inaccuracy", "mistake", "blunder")
SERIOUS = ("mistake", "blunder")
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
VAL_K = {**VAL, chess.KING: 100}                            # for exchanges, where the king takes last
SIDE = {True: "White", False: "Black", "w": "White", "b": "Black"}
sn, fl = chess.square_name, chess.square_file


def rk(s: int, c: bool) -> int:
    """The rank of a square seen from side c, 1 to 8."""
    return chess.square_rank(s) + 1 if c else 8 - chess.square_rank(s)


def dark(s: int) -> bool:
    """A dark square (a1 is one)."""
    return (fl(s) + chess.square_rank(s)) % 2 == 0


def passed(b: chess.Board, s: int, c: bool | None = None) -> bool:
    """No enemy pawn can stop or take the pawn on s on its way (c: its colour, when the square is empty)."""
    if c is None:
        p = b.piece_at(s)
        if p is None or p.piece_type != chess.PAWN:
            return False
        c = p.color
    f, r = chess.square_file(s), chess.square_rank(s)
    return not any(abs(chess.square_file(p) - f) <= 1 and (chess.square_rank(p) > r if c else chess.square_rank(p) < r) for p in b.pieces(chess.PAWN, not c))


def balance(b: chess.Board, c: bool) -> int:
    """Material of side c minus the opponent's, in pawns."""
    return sum(v * (len(b.pieces(t, c)) - len(b.pieces(t, not c))) for t, v in VAL.items() if v)


def mate_threat(b: chess.Board) -> chess.Move | None:
    """b: the opponent is to move. The mate in one that the side that just moved now threatens."""
    if b.is_check():
        return None
    x = b.copy(stack=False)
    x.push(chess.Move.null())
    for m in x.legal_moves:
        if x.gives_check(m):
            x.push(m)
            if x.is_checkmate():
                return m
            x.pop()
    return None
