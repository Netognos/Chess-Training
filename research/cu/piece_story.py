"""What holds a piece down, measured.

For every piece on the map the enemy men that stand in its way, and the enemy pawns that take its squares, are taken off the
board one at a time, and its worth is measured again with the same method (cu/square_map): "without the pawn on d4 it would be
worth 0.9 more". Only these two are told: scripts/story_check.py compares with real searches, which agree on the direction in
about 85%. Other relations (own men in the way: 32%, targets and attackers: 60%) are not measured well enough and get no number;
the viewer (piece_story.js) tells what the board itself shows about them.
"""
from __future__ import annotations

import chess

from .square_map import K, TYPICAL, _Side, _unit, points


def partners(b: chess.Board, s: int) -> dict:
    """{square: kind}. a: an enemy man the piece runs into, p: an enemy pawn that takes two or more of its squares."""
    c = b.color_at(s)
    att = b.attacks(s)
    out = {t: "a" for t in att if b.color_at(t) == (not c) and b.piece_type_at(t) != K}
    for p in b.pieces(chess.PAWN, not c):
        if len(b.attacks(p) & att) >= 2:
            out[p] = "p"
    return out


def factors(pool, boards: list, maps: list, least: int = 3) -> None:
    """Adds mp["f"] = {square: [[square of a man, tenths of a point, kind], ...]}: what the piece loses because that man is there."""
    fens, index, jobs = [], {}, []

    def ask(f):
        if f not in index:
            index[f] = len(fens)
            fens.append(f)
        return index[f]

    for n, (b, mp) in enumerate(zip(boards, maps)):
        if not mp or "k" not in mp:
            continue
        for name in mp["m"]:
            s = chess.parse_square(name)
            c, pt = b.color_at(s), b.piece_type_at(s)
            if pt == K or name not in mp["v"]:
                continue
            own = bool(mp.get("d")) and c == b.turn
            for t, kind in partners(b, s).items():
                x = b.copy(stack=False)
                x.remove_piece_at(t)
                sd = _Side(x, c)
                if not sd.ok or own and x.attackers_mask(c, x.king(not c)):
                    continue
                f = sd.without(s, own)
                if f:
                    y = x.copy(stack=False)
                    y.remove_piece_at(s)
                    jobs.append((n, name, t, kind, ask(sd.base(own)), ask(f), _unit(x), _unit(y)))
    got = [max(-1200, min(1200, v)) for v in pool.quick(fens)] if fens else []
    for mp in maps:
        if mp:
            mp["f"] = {}
    for n, name, t, kind, i, j, u, w in jobs:
        b, mp = boards[n], maps[n]
        s = chess.parse_square(name)
        c, pt = b.color_at(s), b.piece_type_at(s)
        r = (1 if c else -1) * (got[i] * u - got[j] * w) / TYPICAL[pt] / mp["k"][0 if c else 1]
        d = round(10 * (mp["v"][name] - points(pt, r)))
        if not least or d <= -least:
            mp["f"].setdefault(name, []).append([chess.square_name(t), d, kind])
    for mp in maps:
        if mp:
            for v in mp["f"].values():
                v.sort(key=lambda z: -abs(z[1]))
                if least:
                    del v[3:]
