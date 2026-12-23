"""Where a piece is going, and why that square is better: read from the piece-square map (cu/square_map.py).

A quiet piece move is explained when the map and a real search agree that the piece is worth more on its new square, or on a
square it is on its way to - and the piece does go there, in the game or in the engine's line. At a mistake the same is
asked of the better move. The map proposes, `test` decides with the engine, `apply` writes.
"""
from __future__ import annotations

import re

import chess

from .basics import BAD, PN, sn
from . import square_map as SM
from .consequence import _see



def _quiet(b: chess.Board, m: chess.Move) -> bool:
    pt = b.piece_type_at(m.from_square)
    return not (b.is_capture(m) or b.is_castling(m) or b.is_check() or pt == chess.PAWN or (pt == chess.KING and b.queens))


def _goal(b: chess.Board, mp: dict, m: chess.Move, later: list) -> tuple | None:
    """(square, path from the new square): the best square within two more moves that the move brings closer and that the piece
    reaches in `later` (its own later moves, [(from, to), ...])."""
    s, t = m.from_square, m.to_square
    g1 = SM.gain(mp, s, t) or 0.0
    a = b.copy(stack=False)
    a.push(m)
    far, near = SM.reach(b, s, 3), SM.reach(a, t, 2)
    cur, seen = t, []
    for x, y in later:
        if x == cur:
            cur = y
            seen.append(y)
    best = None
    for u, p in near.items():
        g = SM.gain(mp, s, u)
        if g is None or u == s or g < max(g1, 0) + 0.3 or u not in seen[:2] or (u in far and len(far[u]) <= len(p)):
            continue
        if best is None or g > best[0]:
            best = (g, u, p)
    return (best[1], best[2]) if best else None


def find(plies: list) -> list:
    """[{i, who: 'played' | 'better', s, t, u, path}] for the moves worth a test."""
    out = []
    for i, q in enumerate(plies):
        mp = q.get("map")
        e = q.get("eval") or {}
        if not mp or q.get("cls") == "book" or e.get("mate") is not None or abs(e.get("cp") or 0) >= 500:
            continue                                       # in a decided position the square is not the point
        b = chess.Board(q["fen"])
        mvs = [("played", chess.Move.from_uci(q["uci"]))] if q.get("cls") not in BAD and "+" not in q["san"] else []
        al = (q.get("alternatives") or [{}])[0]
        if q.get("cls") in BAD and al.get("uci") and al["uci"] != q["uci"]:
            mvs.append(("better", chess.Move.from_uci(al["uci"])))
        for who, m in mvs:
            if m not in b.legal_moves or not _quiet(b, m) or SM.gain(mp, m.from_square, m.to_square) is None:
                continue
            c = b.turn
            if who == "played":
                game = [chess.Move.from_uci(z["uci"]) for z in plies[i + 2:i + 11:2]]
                line = [chess.Move.from_uci(u) for u in (plies[i + 1].get("pv") or [])[1::2]] if i + 1 < len(plies) else []
                got = _goal(b, mp, m, [(x.from_square, x.to_square) for x in game]) or _goal(b, mp, m, [(x.from_square, x.to_square) for x in line])
            else:
                got = _goal(b, mp, m, [(chess.parse_square(z["uci"][:2]), chess.parse_square(z["uci"][2:4])) for z in (al.get("moves") or [])[2::2]])
            g = SM.gain(mp, m.from_square, m.to_square)
            if got or abs(g) >= 0.2:
                out.append(dict(i=i, who=who, s=sn(m.from_square), t=sn(m.to_square), g=g, u=sn(got[0]) if got else None,
                                path=[sn(z) for z in got[1]] if got else [], gu=SM.gain(mp, m.from_square, got[0]) if got else None, c=c))
    return out


def test(plies: list, pool, nodes: int) -> list:
    """The candidates with cp / cpu: centipawns the piece gains on its new square and on the square it is going to."""
    js = find(plies)
    items = [(chess.Board(plies[j["i"]]["fen"]), chess.parse_square(j["s"]), [chess.parse_square(x) for x in (j["t"], j["u"]) if x]) for j in js]
    for j, g in zip(js, SM.verify(pool, items, nodes)):
        j["cp"] = g.get(chess.parse_square(j["t"]))
        j["cpu"] = g.get(chess.parse_square(j["u"])) if j["u"] else None
    return js


def text(q: dict, j: dict) -> tuple[str, int]:
    """(what the move does for the piece, weight); '' when the engine does not confirm it or the board shows no reason."""
    b, mp = chess.Board(q["fen"]), q["map"]
    s, t = chess.parse_square(j["s"]), chess.parse_square(j["t"])
    p, v = PN[b.piece_type_at(s)], SM.value(mp, s)
    home = chess.square_rank(s) == (0 if b.turn else 7) and q.get("phase") == "opening" and b.piece_type_at(s) in (chess.KNIGHT, chess.BISHOP)
    num = lambda g: ""                                        # noqa: E731  (the worth is measured for the board as it is, cu/worth.py; no number for later)
    if j["u"] and j.get("cpu") is not None and j["cpu"] >= 40 and j["cpu"] >= (j["cp"] or 0) + 25:
        u = chess.parse_square(j["u"])
        w = SM.why(b, s, u, lasting=True)
        if w:
            way = f" via {j['path'][1]}" if len(j["path"]) > 2 else ""
            x = f" ({num(j['gu'])})" if num(j["gu"]) else ""
            return f"the {p} is on its way to {j['u']}{way}, a better square{x}: {w[0][1]}", 5
    if j["cp"] is not None and j["cp"] >= 40 and j["g"] >= 0.2:
        w = [z for z in SM.why(b, s, t, lasting=True) if not (home and z[1].startswith("it has "))]     # more squares than at home: that goes without saying
        if w:
            top = SM.best_square(b, mp, s)
            best = top and top[1] <= j["g"] + 0.1
            x = f" ({num(j['g'])})" if num(j["g"]) else ""
            if home:
                return f"develops the {p}, and from {j['t']} {w[0][1]}", 3
            if _see(b, s, not b.turn) >= 1:                    # it had to go anyway
                return f"the {p} has to leave {j['s']}; on {j['t']} {w[0][1]}", 3
            if j["g"] < 0.066 * SM.NOMINAL.get(b.piece_type_at(s), 3):
                return "", 0                                   # too little to speak of for a rook or a queen
            return f"the {p} gets {'its best square' if best else 'a better square'}{x}: {w[0][1]}", 4 if w[0][0] >= 3 else 3
    return "", 0


# comments on good moves that say little: a reason from the piece-square map may take their place
BLAND = re.compile(r": (it )?(takes the \w+ out of attack|moves the attacked \w+ to safety|saves the attacked \w+|develops the \w+|improves the \w+|brings the king (to \w\d|closer to the action)|"
                   r"to bring it into play|gets more room .*|a king move back .*|activates the king towards the centre|the king comes towards the centre|goes towards the centre.*)\.$")
OPEN = re.compile(r"((?:the pawn move |, )?([NBRQK][a-h1-8]{0,2}[a-h][1-8]\+?) (?:was (?:clearly )?better|was a little more precise|was more precise|, which was clearly better))((?: \([^)]*\))?)(: (?:develops the \w+|improves the \w+|makes the \w+ active|attacks the \w+ on \w\d))?(?=[.;])")


def apply(g: dict, views: list) -> None:
    """Quiet moves get the reason why the piece goes there; at a mistake the better move gets it when it has none."""
    plies, said = g["plies"], set()
    for j in g.get("journeys") or []:
        q = plies[j["i"]]
        t, w = text(q, j)
        if not t:
            continue
        if j["who"] == "played" and q.get("cls") not in BAD:
            k = (j["c"], t.split(": ", 1)[-1], j["u"] or j["t"])
            sh = q.get("short") or f"{q['san']}."
            if k in said or q.get("slip"):
                continue
            if ": " not in sh or BLAND.search(sh):
                q["short"] = f"{q['san']}: {t}."
            elif w >= 5 and len(sh) < 90 and not re.search(r"mate|wins|only good move|forks|pins|traps", sh):
                if re.sub(r"^it ", "", t.split(": ", 1)[-1]) in sh:
                    t = t.split(": ", 1)[0]                    # the reason has been given
                q["short"] = sh.rstrip(".") + f"; {t}."
            else:
                continue
            said.add(k)
        elif j["who"] == "better":
            better = (q.get("alternatives") or [{}])[0].get("san")
            f = lambda x: OPEN.sub(lambda m: f"{m[1]}{m[3]}: {t}" if m[2] == better else m[0], x, count=1)
            q["short"] = f(q.get("short") or "")
            for v in views:
                for m in v["moments"]:
                    if m.get("idx") == j["i"]:
                        m["text"] = f(m["text"])
