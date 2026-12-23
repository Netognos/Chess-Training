"""Where the middlegame and the endgame start, by the rule Lichess uses.

Port of scalachess `Divider.scala` (MIT licence, (c) Thibault Duplessis; https://github.com/lichess-org/scalachess), the same
rule as `divide()` in analysis.js:

- the middlegame starts at the first position where the pieces are out (fewer than four white men left on the first rank, or
  fewer than four black men on the last), or the two armies are mixed (white and black men close together all over the
  board), or at most ten queens, rooks, bishops and knights are left;
- the endgame starts at the first position with at most six queens, rooks, bishops and knights.

No move number is used anywhere. Once a phase has started it does not go back, also when a pawn queens.
"""
from __future__ import annotations

import chess

MIXED = 150
_REGIONS = [(0x0303 << (x + 8 * y), y + 1) for y in range(7) for x in range(7)]


def _score(y: int, w: int, b: int) -> int:
    if w == 0:
        return {1: 1 + y, 2: 2 + (6 - y) if y < 6 else 0, 3: 3 + (7 - y) if y < 7 else 0, 4: 3 + (7 - y) if y < 7 else 0}.get(b, 0)
    if w == 1:
        return {0: 1 + (8 - y), 1: 5 + abs(4 - y), 2: 4 + (7 - y), 3: 5 + (7 - y)}.get(b, 0)
    if w == 2:
        return {0: 2 + (y - 2) if y > 2 else 0, 1: 4 + (y - 1), 2: 7}.get(b, 0)
    if w == 3:
        return {0: 3 + (y - 1) if y > 1 else 0, 1: 5 + (y - 1)}.get(b, 0)
    return (3 + (y - 1) if y > 1 else 0) if w == 4 and b == 0 else 0


def mixedness(b: chess.Board) -> int:
    w, k = b.occupied_co[chess.WHITE], b.occupied_co[chess.BLACK]
    return sum(_score(y, (w & m).bit_count(), (k & m).bit_count()) for m, y in _REGIONS)


def pieces(b: chess.Board) -> int:
    """Queens, rooks, bishops and knights of both sides."""
    return (b.occupied & ~(b.kings | b.pawns)).bit_count()


def _home(b: chess.Board, c: chess.Color) -> int:
    return (b.occupied_co[c] & (chess.BB_RANK_1 if c else chess.BB_RANK_8)).bit_count()


def middle_reason(b: chess.Board) -> str | None:
    """Why this position counts as a middlegame (None: it does not yet)."""
    if pieces(b) <= 10:
        return "few"
    out = [c for c in (chess.WHITE, chess.BLACK) if _home(b, c) < 4]
    if out:
        return "both out" if len(out) == 2 else "white out" if out[0] else "black out"
    return "mixed" if mixedness(b) > MIXED else None


def divide(boards: list) -> tuple[int | None, int | None]:
    """(start of the middlegame, start of the endgame) as an index in boards (boards[i] = before move i), None if never."""
    mid = next((i for i, b in enumerate(boards) if middle_reason(b)), None)
    end = next((i for i, b in enumerate(boards) if pieces(b) <= 6), None) if mid is not None else None
    return (None if mid is None or (end is not None and mid >= end) else mid), end


def names(boards: list) -> list:
    """The phase of every position."""
    mid, end = divide(boards)
    return ["endgame" if end is not None and i >= end else "middlegame" if mid is not None and i >= mid else "opening"
            for i in range(len(boards))]


def phase(b: chess.Board) -> str:
    """The same rule for one position on its own."""
    return "endgame" if pieces(b) <= 6 else "middlegame" if middle_reason(b) else "opening"
