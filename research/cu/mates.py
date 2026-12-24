"""Mate by checks only: a short search of the engine misses a mate in three or four when it starts with a sacrifice. Following
nothing but the checks is exact for this one question and takes about two milliseconds."""
from __future__ import annotations

from itertools import chain, islice

import chess


def by_checks(b: chess.Board, most: int = 4, budget: int = 250) -> list | None:
    """The side to move mates with checks in at most `most` moves whatever is answered: the line with the longest defence, else None.
    budget: positions looked at; without an answer in that time, None."""
    left, top = [budget], [0]

    def attack(n: int) -> list | None:
        ms = []
        k = b.king(not b.turn)
        # a check comes from the square of arrival (it sees the king on an empty board), or a line is opened, or a pawn promotes
        line = chess.BB_DIAG_ATTACKS[k][0] | chess.BB_FILE_ATTACKS[k][0] | chess.BB_RANK_ATTACKS[k][0]
        near = chess.BB_KNIGHT_ATTACKS[k] | line | chess.BB_RANK_1 | chess.BB_RANK_8
        most_r = 4 if n == top[0] else 3                       # with more ways out it is no mate by checks alone (measured: none lost)
        for m in chain(b.generate_legal_moves(chess.BB_ALL, near), b.generate_legal_moves(line, chess.BB_ALL & ~near)):
            if b.gives_check(m):
                b.push(m)
                left[0] -= 1
                r = list(islice(b.generate_legal_moves(), most_r + 1))
                b.pop()
                if not r:
                    return [m]
                if len(r) <= most_r:
                    ms.append((len(r), m.uci(), m, r))
            if left[0] < 0:
                return None
        if n == 1:
            return None
        for _, _, m, r in sorted(ms, key=lambda x: x[:2]):
            b.push(m)
            worst: list | None = []
            for a in r:
                b.push(a)
                left[0] -= 1
                z = attack(n - 1) if left[0] > 0 else None
                b.pop()
                if z is None:
                    worst = None
                    break
                if len(z) + 2 > len(worst):
                    worst = [m, a, *z]
            b.pop()
            if worst:
                return worst
            if left[0] < 0:
                return None
        return None

    b = b.copy(stack=False)
    for n in (2, most):
        top[0] = n
        z = attack(n)
        if z or left[0] < 0:
            return z
    return None


def suspects(y: chess.Board) -> set | None:
    """Which moves of the side to move can allow a mate by checks at all. None: every one, because the mate is a threat already.
    Otherwise the other side has no mate now, so a move only allows one when it takes something away from the defence: a guard of a
    square around the king or of a square from which a check comes, a man that stood in a line towards the king, a flight square,
    or the king's own place."""
    c, k = y.turn, y.king(y.turn)
    x = y.copy(stack=False)
    x.turn, x.ep_square = not c, None
    if x.is_valid() is False or by_checks(x):
        return None
    ring = chess.BB_KING_ATTACKS[k] | chess.BB_SQUARES[k]
    zone = ring
    for m in x.legal_moves:                                    # where the checks come from
        if x.gives_check(m):
            zone |= chess.BB_SQUARES[m.to_square] | chess.SquareSet.between(m.to_square, k).mask
    lines = 0
    for a in chess.SquareSet(x.occupied_co[not c] & (x.queens | x.rooks | x.bishops)):      # own men in the way of a long piece towards the king
        for t in chess.SquareSet(ring):
            if chess.ray(a, t):
                lines |= chess.between(a, t)
    out = set()
    for m in y.legal_moves:
        a, t = chess.BB_SQUARES[m.from_square], chess.BB_SQUARES[m.to_square]
        if m.from_square == k or a & (lines | ring) or t & ring or y.attacks_mask(m.from_square) & zone or m.promotion:
            out.add(m)
    return out
