"""Outcome-first explanation: what does the best line END with, and what do the natural
alternatives end with? The reason for a move is the difference between those endings
(the reviewer's Rxc6: promoting at once ends with a rook, sacrificing first ends with a queen)."""
from __future__ import annotations

import chess

from .coach import settled_line
from .teach3 import NAME, line_san

ORDER = [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN]


def inventory(b: chess.Board, c: chess.Color) -> dict:
    return {pt: len(b.pieces(pt, c)) for pt in ORDER}


def _list(ps: list[int]) -> str:
    out = []
    for p in ORDER:
        n = ps.count(p)
        if n:
            out.append(f"a {NAME[p]}" if n == 1 else f"{n} {NAME[p]}s")
    return " + ".join(out)


def instead(a: chess.Board, b: chess.Board, us: chess.Color) -> str:
    """'a queen instead of a rook' style wording for our own pieces, plus what they lose."""
    ia, ib = inventory(a, us), inventory(b, us)
    more = [p for p in ORDER for _ in range(max(0, ia[p] - ib[p]))]
    less = [p for p in ORDER for _ in range(max(0, ib[p] - ia[p]))]
    ta, tb = inventory(a, not us), inventory(b, not us)
    their = [p for p in ORDER for _ in range(max(0, tb[p] - ta[p]))]
    bits = []
    if more and less:
        bits.append(f"we end with {_list(more)} instead of {_list(less)}")
    elif more:
        bits.append(f"we end with {_list(more)} more")
    elif less:
        bits.append(f"we end with {_list(less)} less")
    if their:
        bits.append(f"they end with {_list(their)} less")
    return ", and ".join(bits)


def line_goal(eng, board: chess.Board, best: chess.Move, nodes: int = 500_000) -> str | None:
    """What the best line achieves compared with now (material by type, promotion, mate)."""
    us = board.turn
    b1 = board.copy()
    b1.push(best)
    r = eng.search(b1.fen(), nodes=nodes)
    if not r:
        return None
    if r[0].mate is not None and r[0].mate < 0:
        return f"Goal: mate ({line_san(board, [best.uci()] + r[0].pv[:9])})."
    end, line = settled_line(eng, b1, r[0].pv[:5], nodes=nodes // 2, min_plies=4)
    full = [best.uci()] + line
    promos = [chess.Move.from_uci(u) for u in full if len(u) == 5]
    d = instead(end, board, us)
    if not d and not promos:
        return None
    txt = f"Goal of the line {line_san(board, full)}: " + (d if d else "")
    if promos:
        txt += ("; " if d else "") + "it includes a promotion"
    return txt + "."


def describe_diff(a: chess.Board, b: chess.Board, us: chess.Color) -> str:
    """Pieces we have in ending a but not in b (and vice versa), for both sides."""
    parts = []
    for col, who in ((us, "we"), (not us, "they")):
        ia, ib = inventory(a, col), inventory(b, col)
        more = [f"{ia[p] - ib[p]} {NAME[p]}{'s' if ia[p] - ib[p] > 1 else ''}" for p in ORDER if ia[p] > ib[p]]
        less = [f"{ib[p] - ia[p]} {NAME[p]}{'s' if ib[p] - ia[p] > 1 else ''}" for p in ORDER if ib[p] > ia[p]]
        if more or less:
            parts.append(f"{who} " + (f"keep {', '.join(more)} more" if more else "")
                         + (" and " if more and less else "") + (f"{', '.join(less)} fewer" if less else ""))
    return "; ".join(parts)


def natural_alternatives(b: chess.Board, best: chess.Move, k: int = 4) -> list[chess.Move]:
    """Moves a player would consider: promotions, checks, captures of the most valuable unit."""
    cands = []
    for m in b.legal_moves:
        if m == best:
            continue
        if m.promotion and m.promotion != chess.QUEEN:
            continue
        score = 0
        if m.promotion:
            score += 100
        if b.gives_check(m):
            score += 30
        if b.is_capture(m) and b.piece_at(m.to_square):
            score += 10 * {1: 1, 2: 3, 3: 3, 4: 5, 5: 9}.get(b.piece_type_at(m.to_square), 0)
        if b.piece_type_at(m.from_square) == chess.PAWN and chess.square_rank(m.to_square) in (1, 6):
            score += 20
        if score:
            cands.append((score, m))
    cands.sort(key=lambda x: -x[0])
    return [m for _, m in cands[:k]]


def contrast(eng, board: chess.Board, best: chess.Move, nodes: int = 600_000, min_cp: int = 60,
             silly_cp: int = 400, max_out: int = 2) -> list[str]:
    us = board.turn
    b1 = board.copy()
    b1.push(best)
    r = eng.search(b1.fen(), nodes=nodes)
    end_best, line_best = settled_line(eng, b1, r[0].pv[:8] if r else [], nodes=nodes // 2, min_plies=4)
    s_best = eng.search_move(board, best.uci(), nodes)
    out = []
    for alt in natural_alternatives(board, best):
        s_alt = eng.search_move(board, alt.uci(), nodes)
        if s_best - s_alt < min_cp:
            continue
        if s_best - s_alt > silly_cp and not alt.promotion:
            continue   # an obvious blunder (a check that just hangs the piece) teaches nothing
        b2 = board.copy()
        b2.push(alt)
        r2 = eng.search(b2.fen(), nodes=nodes)
        end_alt, line_alt = settled_line(eng, b2, r2[0].pv[:8] if r2 else [], nodes=nodes // 2, min_plies=4)
        d = instead(end_best, end_alt, us)
        out.append(f"Why not {board.san(alt)}? {line_san(board, [alt.uci()] + line_alt)} "
                   f"({s_best - s_alt} cp worse). With {board.san(best)} "
                   + (f"{d}." if d else "the material ends the same; the difference is in the position (activity, king safety, pawns)."))
        if len(out) >= max_out:
            break
    return out
