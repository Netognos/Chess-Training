"""Mate by checks only: a short search of the engine misses a mate in three or four when it starts with a sacrifice. Following
nothing but the checks is exact for this one question and takes about two milliseconds."""
from __future__ import annotations

import chess


def by_checks(b: chess.Board, most: int = 4, budget: int = 250) -> list | None:
    """The side to move mates with checks in at most `most` moves whatever is answered: the line with the longest defence, else None.
    budget: positions looked at; without an answer in that time, None."""
    left = [budget]

    def attack(n: int) -> list | None:
        ms = []
        k = b.king(not b.turn)
        near = [chess.BB_KNIGHT_ATTACKS[k], chess.BB_DIAG_ATTACKS[k][0] | chess.BB_FILE_ATTACKS[k][0] | chess.BB_RANK_ATTACKS[k][0]]      # squares that see the king on an empty board
        for m in b.legal_moves:
            # a check comes from the square of arrival, or a line is opened: everything else is skipped without looking
            to = chess.BB_SQUARES[m.to_square]
            if not (to & (near[0] | near[1]) or m.promotion or chess.BB_SQUARES[m.from_square] & near[1]):
                continue
            if b.gives_check(m):
                b.push(m)
                left[0] -= 1
                r = list(b.legal_moves)
                b.pop()
                if not r:
                    return [m]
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
        z = attack(n)
        if z or left[0] < 0:
            return z
    return None
