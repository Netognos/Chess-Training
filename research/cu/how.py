"""How a plan is carried out: the target, what is needed for it, the first moves, and how the other side holds it.

`targets` finds what a side can play for (a passed pawn, a real pawn majority, a weak pawn, the king, a file), the best first.
`attack` explains one of them for the side that plays for it, `defend` for the side that has to stop it. Everything that is counted
(attackers, defenders, pawns, steps) is counted on the board; a first move is only named when the costs of the review say that it
loses nothing, and a move that fails now is named with the reply that shows why. No engine call of its own."""
from __future__ import annotations

import chess

from .basics import PN, SIDE, fl, rk as _rk, sn
from . import route as RT
from . import structures as ST
from .positional import _passed
from .tactic_words import see_square

P, N, B, R, Q, K = chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING
NUM = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight"]
OK = 3                                                         # a move may cost this much (tenths of a pawn) and still be recommended


def _step(c: bool) -> int:
    return 8 if c else -8


def _cost(mp: dict | None, a: int, t: int) -> tuple:
    """(cost in tenths of a pawn, first reply) of a move of either side; (None, "") when it is not legal or not known."""
    for z in ((mp or {}).get("mv") or {}).get(sn(a), []):
        if z[0] == sn(t):
            return z[1], (z[2].split() or [""])[0] if len(z) > 2 else ""
    return None, ""


def _names(ps, c=None) -> str:
    ps = [sn(p) for p in ps]
    return " and ".join(ps) if len(ps) < 3 else ", ".join(ps[:-1]) + " and " + ps[-1]


def _men(b: chess.Board, ss) -> str:
    """'the rook on d8 and the king on e7'"""
    x = [f"the {PN[b.piece_type_at(s)]} on {sn(s)}" for s in ss]
    return " and ".join(x) if len(x) < 3 else ", ".join(x[:-1]) + " and " + x[-1]


def _safe(b: chess.Board, a: int, t: int, c: bool) -> bool:
    """May the man on a stand on t: no smaller man attacks it, and it does not lose to a trade there."""
    x = b.copy(stack=False)
    pc = x.remove_piece_at(a)
    if x.piece_at(t) or pc is None:
        return False
    x.set_piece_at(t, pc)
    foes = x.attackers(not c, t)
    if pc.piece_type == K:
        return not foes
    return not foes or (all(ST_VAL[x.piece_type_at(q)] >= ST_VAL[pc.piece_type] for q in foes) and bool(x.attackers(c, t)))


ST_VAL = {P: 1, N: 3, B: 3, R: 5, Q: 9, K: 100}


def _bare(b: chess.Board) -> bool:
    """Only kings and pawns."""
    return not (b.occupied & ~(b.kings | b.pawns))


def key_squares(p: int, c: bool) -> list:
    """King and one pawn against king: with its king on one of these squares the pawn's side wins, whoever is to move."""
    f, r = fl(p), _rk(p, c)
    at = lambda x, y: chess.square(x, y - 1 if c else 8 - y)
    if f in (0, 7):
        g = 1 if f == 0 else 6
        return [at(g, 7), at(g, 8)]
    return [at(x, y) for y in ([r + 2] if r < 5 else [y for y in (r + 1, r + 2) if y <= 8]) for x in (f - 1, f, f + 1)]


def _race(b: chess.Board, p: int, c: bool) -> bool | None:
    """Can the enemy king still catch the pawn on its way (nobody helps)? None: something stands in its way."""
    n = 8 - _rk(p, c)
    if any(b.piece_at(p + _step(c) * i) for i in range(1, n + 1)):
        return None
    n -= _rk(p, c) == 2
    last = chess.square(fl(p), 7 if c else 0)
    return chess.square_distance(b.king(not c), last) <= n + (b.turn != c)


def _via(b: chess.Board, rt: list, goal: int) -> tuple | None:
    """The piece that the best line brings to `goal`, and its way."""
    for e in rt:
        a, t = e["path"][0], e["path"][-1]
        if e["piece"] == P or e["castle"] or e["cap"] or e["path"][1] not in b.attacks(a) or b.piece_at(t) or b.piece_type_at(a) != e["piece"] or b.color_at(a) != e["side"] or goal in b.attacks(a):
            continue
        x = b.copy(stack=False)
        x.set_piece_at(t, x.remove_piece_at(a))
        if goal in x.attacks(t) and t != goal:
            return a, e["path"]
    return None


def _helper(b: chess.Board, mp: dict | None, c: bool, goal: int, king: bool, own: tuple = ()) -> tuple | None:
    """(piece, [squares]) that can aim at `goal` as one more, in one or two moves, the first of them free of charge."""
    best = None
    for a in chess.SquareSet(b.occupied_co[c]):
        pt = b.piece_type_at(a)
        if pt == P or pt == K and not king or goal in b.attacks(a) or a in own:
            continue
        for t in b.attacks(a):
            k = _cost(mp, a, t)[0]
            if b.piece_at(t) or k is None or k > OK or not _safe(b, a, t, c):
                continue
            x = b.copy(stack=False)
            x.set_piece_at(t, x.remove_piece_at(a))
            if goal in x.attacks(t):
                z = (1, k, -ST_VAL[pt] if pt == K else ST_VAL[pt], a, [a, t])
            else:
                two = next((u for u in x.attacks(t) if u != a and not x.piece_at(u) and _safe(x, t, u, c) and goal in _from(x, t, u)), None)
                if two is None:
                    continue
                if two in b.attacks(a):
                    continue                                   # it could go there in one move, and that does not work
                z = (2, k, ST_VAL[pt], a, [a, t, two])
            if best is None or z[:3] < best[:3]:
                best = z
    return (best[3], best[4]) if best else None


def _from(b: chess.Board, a: int, t: int) -> chess.SquareSet:
    x = b.copy(stack=False)
    x.set_piece_at(t, x.remove_piece_at(a))
    return x.attacks(t)


def _about(r: str, t: int, c: bool) -> bool:
    """Is the reply r aimed at the pawn that has come to t: it takes it, or stands on its file or the next one in front of it or behind it."""
    q = r.rstrip("+#").split("=")[0][-2:]
    return q in chess.SQUARE_NAMES and (q == sn(t) or abs(fl(chess.parse_square(q)) - fl(t)) <= 1)


def _way(b: chess.Board, path: list) -> str:
    return {N: "N", B: "B", R: "R", Q: "Q", K: "K"}.get(b.piece_type_at(path[0]), "") + "-".join(sn(s) for s in path)


# ------------------------------------------------------------------------------------------------ what to play for
def targets(b: chess.Board, c: bool, end: bool, king: bool = False, seqs: list | None = None) -> list:
    """[(weight, kind, square or dict)] for side c, the best first. king: the plan of this side aims at the enemy king."""
    out = []
    for p in b.pieces(P, c):
        if _passed(b, p):
            out.append(((2.6 + 0.5 * _rk(p, c) if end else 0.6 * _rk(p, c)) + (3 if _rk(p, c) >= 6 else 0), "passed", p))
    if end:
        for m in ST.majorities(b, c):
            if m["opp"] and m["candidate"] is not None and not any(k == "passed" and m["files"][0] <= fl(s) <= m["files"][1] for _, k, s in out):      # the passed pawn is there already
                out.append((3.4, "majority", m))
    for p, kind in _weak(b, not c):
        n = len(b.attackers(c, p))
        if not end and (not n or fl(p) in (0, 7)):
            continue                                           # far away from everything: no target yet
        out.append((2.2 + 0.5 * n - (0.8 if fl(p) in (0, 7) else 0), "weak", (p, kind)))
    for p, k in RT.hits(b, seqs, c).items() if seqs else []:   # strong play aims at it, whatever it is called
        if k >= 0.5 and not any(z[1] == "weak" and z[2][0] == p for z in out):
            out.append((3.4 if _passed(b, p) else 2.6, "weak", (p, "passed" if _passed(b, p) else "")))
    if b.pieces(Q, c):
        k = b.king(not c)
        n = len({a for q in chess.SquareSet(chess.BB_KING_ATTACKS[k]) for a in b.attackers(c, q) if b.piece_type_at(a) not in (P, K)})
        if n >= 2 and (king or n >= 3 or not end):
            out.append((4.0 if king else 1.6 + 0.4 * n, "king", k))
    if not end:
        out += _half(b, c)
    f = _file(b, c)
    if f:
        out.append((1.6, "file", f))
    return sorted(out, key=lambda z: -z[0])


def _weak(b: chess.Board, c: bool) -> list:
    from .briefing import weak_pawns
    return [(p, k) for p, k in weak_pawns(b, c) if k != "doubled"]


def _half(b: chess.Board, c: bool) -> list:
    """The enemy pawn at the end of a half-open file, when no pawn protects it: that is what the rooks on such a file are for."""
    out, d = [], _step(c)
    if not b.pieces(R, c):
        return out
    weak = {p for p, _ in _weak(b, not c)}
    for f in range(8):
        if any(fl(p) == f for p in b.pieces(P, c)):
            continue
        ps = [p for p in b.pieces(P, not c) if fl(p) == f]
        if ps:
            p = min(ps, key=lambda q: _rk(q, c))
            if p not in weak and not any(b.piece_type_at(a) == P for a in b.attackers(not c, p)):
                n = len(b.attackers(c, p))
                out.append((1.6 + 0.4 * n, "half", (p, "half-open")))
    return sorted(out, key=lambda z: -z[0])[:1]


def _file(b: chess.Board, c: bool) -> tuple | None:
    """(file, entry square) of an open file with a rook to use it: the entry is the square on the 7th rank (or the 6th)."""
    if not b.pieces(R, c):
        return None
    for f in range(8):
        if any(fl(p) == f for p in b.pieces(P, True) | b.pieces(P, False)):
            continue
        for r in (6, 5):
            e = chess.square(f, r if c else 7 - r)
            if fl(b.king(c)) == f or b.piece_at(e):
                break                                          # the file is a danger for its own king, or a piece stands on the entry square
            if any(b.piece_at(q) and not (b.color_at(q) == c and b.piece_type_at(q) in (R, Q)) for q in chess.SquareSet.between(chess.square(f, 0 if c else 7), e)):
                continue                                       # something stands on the file before that square
            if any(fl(q) == f and _rk(q, c) >= 6 for q in b.pieces(R, c)) or b.piece_type_at(e) == K:
                break                                          # it is in already, or the king stands on the square itself
            if not any(b.piece_type_at(q) == P for q in b.attackers(not c, e)) and not (b.piece_at(e) and b.color_at(e) == c):
                return f, e
    return None


# ------------------------------------------------------------------------------------------------ the side that plays for it
def attack(b: chess.Board, mp: dict | None, c: bool, z: tuple, end: bool, more: tuple | None = None, rt: list | None = None, falls: float = 0.0) -> tuple:
    """(sentences, arrows) for side c and one of its targets; more: a second target, for the side that can switch."""
    kind, x, foe, d = z[1], z[2], not c, _step(c)
    s, ar = [], []
    if more and kind in ("weak", "half") and more[1] in ("weak", "half") and more[2][0] == x[0]:
        more = None
    helper = lambda b, mp, c, goal, king, own=(): _via(b, rt, goal) if rt is not None else _helper(b, mp, c, goal, king, own)      # noqa: E731
    if kind == "majority":
        p = x["candidate"]
        way = [p]
        while 0 <= way[-1] + 2 * d < 64 and len(way) < 3 and b.piece_at(way[-1] + d) is None:
            way.append(way[-1] + d)
        mates = [q for q in b.pieces(P, c) if abs(fl(q) - fl(p)) == 1 and 0 <= _rk(p, c) - _rk(q, c) <= 2 or abs(fl(q) - fl(p)) == 1 and _rk(q, c) > _rk(p, c)]
        s.append(f"{NUM[x['own']]} pawns against {NUM[x['opp']]} on the {x['wing']}: make a passed pawn there" if x["wing"] != "centre" else f"{NUM[x['own']]} pawns against {NUM[x['opp']]} in the centre: make a passed pawn there")
        t = f"the {chess.FILE_NAMES[fl(p)]}-pawn goes first, because no {SIDE[foe].lower()} pawn stands on the file in front of it"
        if len(way) > 1:
            t += f" ({'-'.join(sn(q) for q in way)})"
            ar += list(zip(way, way[1:]))
        else:
            t += f"; its own {PN[b.piece_type_at(p + d)]} on {sn(p + d)} has to make room first" if b.color_at(p + d) == c else f"; {_men(b, [p + d])} blocks it and has to be driven away first"
        s.append(t + (f", with the {chess.FILE_NAMES[fl(mates[0])]}-pawn next to it to take back" if mates else ""))
        far = max((q for q in way[1:]), key=lambda q: _rk(q, c), default=None)
        costs = [(_cost(mp, p, q), q) for q in way[1:]]
        good = [q for (k, _), q in costs if k is not None and k <= OK]
        bad = next((((k, r), q) for (k, r), q in costs if k is not None and k > OK and r), None)
        if rt is not None and not any(e_["path"][0] == p for e_ in rt):
            pass                                               # the shown moves do something else first
        elif good:
            s.append(f"{sn(good[-1])} can be played at once")
        elif bad:
            r = bad[0][1]
            s.append((f"not yet: now {sn(bad[1])} is answered by {r}, so prepare it first" if _about(r, bad[1], c) else f"but first deal with {r}" if "x" in r or "+" in r else "it does not have to hurry") + (f" with {_way(b, h[1])}" if far is not None and (h := helper(b, mp, c, bad[1], end)) else ""))
        s.append(f"the passed pawn then ties down a {SIDE[foe].lower()} piece: use that on the other wing" if end else "trades of pieces help this plan, trades of the pawns on that side do not")
    elif kind == "passed":
        n = 8 - _rk(x, c)
        stop = x + d
        s.append(f"the passed pawn on {sn(x)}, {n} step{'s' if n > 1 else ''} from promotion")
        if _bare(b):
            return s + _king_and_pawn(b, mp, x, c), ar
        pc = b.piece_at(stop)
        if pc and pc.color == foe:
            hit = b.attackers(c, stop)
            s.append(f"{_men(b, [stop])} blocks it: " + (f"it is attacked by {_men(b, hit)} and has to be driven away or traded" if hit else "attack that piece or trade it, then the pawn runs"))
            h = helper(b, mp, c, stop, end) if not hit else None
        elif pc:
            s.append(f"its own {PN[pc.piece_type]} on {sn(stop)} has to make room")
            h = None
        else:
            f_, o_ = b.attackers(foe, stop), b.attackers(c, stop)
            k, r = _cost(mp, x, stop)
            if k is not None and k <= OK:
                if rt is None or any(e_["path"][0] == x for e_ in rt):
                    s.append(f"it can go on at once: {sn(stop)}")
                    ar.append((x, stop))
            elif f_:
                s.append(f"{SIDE[foe]} covers {sn(stop)} with {_men(b, list(f_)[:2])}, {SIDE[c]} with {_men(b, list(o_)[:2]) if o_ else 'nothing yet'}")
            elif k is not None and r:
                s.append(f"{sn(stop)} is too early: {r} is the answer" if _about(r, stop, c) else f"but first deal with {r}" if "x" in r or "+" in r else "it does not have to hurry")
            h = helper(b, mp, c, stop, end) if (k is None or k > OK) else None
        if h:
            s.append(f"bring one more helper: {_way(b, h[1])}")
            ar += list(zip(h[1], h[1][1:]))
        rs = [q for q in b.pieces(R, c)]
        if rs and end and not any(fl(q) == fl(x) and _rk(q, c) < _rk(x, c) for q in rs):
            t = next((q for q in rs for y in b.attacks(q) if fl(y) == fl(x) and _rk(y, c) < _rk(x, c) and not b.piece_at(y) and (_cost(mp, q, y)[0] or 0) <= OK and _cost(mp, q, y)[0] is not None and _clear(b, y, x)), None)
            if t is not None:
                y = next(y for y in b.attacks(t) if fl(y) == fl(x) and _rk(y, c) < _rk(x, c) and not b.piece_at(y) and _cost(mp, t, y)[0] is not None and _cost(mp, t, y)[0] <= OK and _clear(b, y, x))
                s.append(f"a rook works best behind it: {_way(b, [t, y])}")
                ar.append((t, y))
        elif end and not rs and not b.pieces(Q, c) and chess.square_distance(b.king(c), x) > 2:
            s.append(f"the king has to walk with it: from {sn(b.king(c))} towards {sn(x)}")
    elif kind in ("weak", "half"):
        p, k0 = x
        at, df = list(b.attackers(c, p)), list(b.attackers(foe, p))
        s.append(f"{f'the half-open {chess.FILE_NAMES[fl(p)]}-file, with a target on it: ' if kind == 'half' else f'the {k0} ' if k0 else 'the '}pawn on {sn(p)}: it is attacked by {_men(b, at) if at else 'nothing yet'} and guarded by {_men(b, df) if df else 'nothing'}")
        take = next((a for a in at if (k := _cost(mp, a, p)[0]) is not None and k <= OK), None)
        if take is not None:
            s.append(f"it can be taken now: {_way(b, [take, p]).replace('-', 'x')}")
            ar.append((take, p))
            return s, ar
        stop = p - d
        free = 0 <= stop < 64 and b.piece_at(stop) is None
        k, r = _cost(mp, p, stop) if free else (None, "")
        if free and k is not None and k <= OK:
            h = next((q for q in b.attackers(c, stop)), None)
            s.append(f"it can still go to {sn(stop)}, so control that square first" + (f" ({_men(b, [h])} looks at it)" if h is not None else ""))
        h = helper(b, mp, c, p, end)
        if h:
            s.append(f"bring an attacker: {_way(b, h[1])}" if not at else f"bring one more attacker: {_way(b, h[1])}" if len(at) <= len(df) else f"one more attacker is possible: {_way(b, h[1])}")
            ar += list(zip(h[1], h[1][1:]))
        if falls >= 0.34:
            s.append("in the best line it falls" if falls >= 0.5 else "it falls in one of the good lines")
        elif df and len(at) + (1 if h else 0) <= len(df):
            s.append("it is still guarded often enough, so the pressure has to grow first" + (f"; the second target is {_name(b, c, more)}" if more else ""))
        elif more:
            s.append(f"together with {_name(b, c, more)} it gives {SIDE[foe]} two things to guard")
    elif kind == "king":
        ring = chess.SquareSet(chess.BB_KING_ATTACKS[x])
        men = [a for a in chess.SquareSet(b.occupied_co[c]) if b.piece_type_at(a) not in (P, K) and b.attacks(a) & ring]
        dfs = [a for a in chess.SquareSet(b.occupied_co[foe]) if b.piece_type_at(a) not in (P, K) and b.attacks(a) & ring]
        s.append(f"the king on {sn(x)}: {NUM[min(8, len(men))]} piece{'s' if len(men) != 1 else ''} aim{'' if len(men) != 1 else 's'} at the squares around it, {NUM[min(8, len(dfs))]} help{'' if len(dfs) != 1 else 's'} to defend them")
        spots = [q for q in ring if b.attackers(c, q) and not b.piece_at(q) and all(b.piece_type_at(a) == K for a in b.attackers(foe, q))]
        if spots:
            s.append(f"the soft square{'s are' if len(spots) > 1 else ' is'} {_names(spots[:2])}: only the king guards {'them' if len(spots) > 1 else 'it'}")
        far = [a for a in chess.SquareSet(b.occupied_co[c]) if b.piece_type_at(a) not in (P, K) and a not in men]
        for q in spots[:2] + [q for q in ring if not b.piece_at(q)]:
            h = helper(b, mp, c, q, False, tuple(men))
            if h:
                s.append(f"bring one more: {_way(b, h[1])} aims at {sn(q)}")
                ar += list(zip(h[1], h[1][1:]))
                break
        else:
            if far:
                s.append(f"{_men(b, far[:1])} still has to join")
        if len(men) <= len(dfs):
            s.append("as long as there are not more attackers than defenders, a sacrifice is too early")
    else:
        f, e = x
        on = [q for q in b.pieces(R, c) if fl(q) == f]
        nm = chess.FILE_NAMES[f]
        s.append(f"the open {nm}-file, to get in on {sn(e)}")
        g = b.attackers(foe, e)
        if not on:
            t = next(((e_["path"][0], e_["path"][1]) for e_ in rt or [] if e_["piece"] == R and fl(e_["path"][1]) == f and e_["path"][1] in b.attacks(e_["path"][0]) and not b.piece_at(e_["path"][1])), None) or (None if rt is not None else next(((q, y) for q in b.pieces(R, c) for y in b.attacks(q) if fl(y) == f and not b.piece_at(y) and (k := _cost(mp, q, y)[0]) is not None and k <= OK), None))
            if t:
                s.append(f"first {_way(b, list(t))}")
                ar.append(t)
        elif len(b.pieces(R, c)) > 1 and len(on) == 1:
            s.append("one rook is there; the second one behind it makes sure that a trade leaves a rook on the file")
        alone = len(g) == 1 and b.piece_type_at(list(g)[0]) == K
        s.append(f"only the king guards {sn(e)}: with a second piece that covers {sn(e)} a rook can go in" if alone else f"{sn(e)} is guarded by {_men(b, list(g)[:2])}: trade or chase that away first" if g else f"nothing guards {sn(e)}: a rook there attacks the pawns from the side")
    return s, ar


def _king_and_pawn(b: chess.Board, mp: dict | None, p: int, c: bool) -> list:
    """What decides an ending with kings and pawns: can the king catch the pawn; if so, the key squares and the opposition."""
    foe, k, s = not c, b.king(c), []
    if _race(b, p, c) is False:
        return [f"{SIDE[foe]}'s king on {sn(b.king(foe))} is too far away to catch it: it can simply run, step by step"]
    if len(b.pieces(P, c) | b.pieces(P, foe)) == 1:
        key = [q for q in key_squares(p, c) if q != p]
        s.append(f"{SIDE[foe]}'s king can catch it, so the king has to clear the way: king first, pawn second")
        s.append(f"the key squares are {_names(key)}: with the king on one of them the pawn gets through, whoever is to move")
        if k in key:
            s.append(f"the king on {sn(k)} is already there. Now keep the other king away from the squares in front of the pawn, and push the pawn only when the king has done that or when a waiting move is needed")
        else:
            s.append(f"walk there from {sn(k)} before the pawn moves on; when the kings stand opposite each other with one square in between, the side that does NOT have to move wins the fight for the square (the opposition)")
        return s
    s.append(f"{SIDE[foe]}'s king can catch it, but then it is far from the other pawns" if abs(fl(p) - fl(k)) > 2 else f"{SIDE[foe]}'s king can catch it, so bring the king along with it")
    rest = [q for q in b.pieces(P, foe) if abs(fl(q) - fl(p)) > 2]
    if rest:
        t = min(rest, key=lambda q: chess.square_distance(k, q))
        s.append(f"use the pawn as bait: while {SIDE[foe]}'s king takes care of it, the king walks to the pawn{'s' if len(rest) > 1 else ''} on {_names(sorted(rest, key=lambda q: chess.square_distance(k, q))[:2])} ({chess.square_distance(k, t)} steps from {sn(k)})")
    return s


def _clear(b: chess.Board, a: int, t: int) -> bool:
    return not chess.SquareSet.between(a, t) & b.occupied


def _name(b: chess.Board, c: bool, z: tuple) -> str:
    k, x = z[1], z[2]
    return {"passed": lambda: f"the passed pawn on {sn(x)}", "weak": lambda: f"the {x[1] + ' ' if x[1] else ''}pawn on {sn(x[0])}", "half": lambda: f"the pawn on {sn(x[0])}", "king": lambda: "the enemy king",
            "majority": lambda: f"the pawn majority on the {x['wing']}" if x["wing"] != "centre" else "the pawn majority in the centre", "file": lambda: f"the open {chess.FILE_NAMES[x[0]]}-file"}[k]()


# ------------------------------------------------------------------------------------------------ the side that has to stop it
def _near(b: chess.Board, c: bool, t: int, mp: dict | None) -> tuple | None:
    """The man of c that can stand on t: ('stands' | 'one' | 'king', square)."""
    if b.piece_at(t) and b.color_at(t) == c and b.piece_type_at(t) != P:
        return "stands", t
    xs = [a for a in b.attackers(c, t) if b.piece_type_at(a) in (N, B, K, R) and (k := _cost(mp, a, t)[0]) is not None and k <= OK]
    if xs:
        return "one", min(xs, key=lambda a: {K: 0, N: 1, B: 2, R: 3}[b.piece_type_at(a)])
    return None


def defend(b: chess.Board, mp: dict | None, c: bool, z: tuple, end: bool, rt: list | None = None) -> tuple:
    """(sentences, arrows): how side c meets target z of the other side."""
    kind, x, foe, d = z[1], z[2], not c, _step(not c)
    s, ar = [], []
    if kind in ("majority", "passed"):
        p = x["candidate"] if kind == "majority" else x
        if kind == "passed" and _bare(b):
            s.append(f"{SIDE[foe]}'s passed pawn on {sn(p)}")
            if _race(b, p, foe) is False:
                return s + [f"the king on {sn(b.king(c))} comes too late to catch it: only a pawn that queens at the same time helps"], ar
            if len(b.pieces(P, c) | b.pieces(P, foe)) == 1:
                s.append(f"get the king in front of it, on {sn(p + d)} or {sn(p + 2 * d) if 0 <= p + 2 * d < 64 else sn(p + d)}, and keep it there")
                s.append("when the other king comes closer, step straight back and then stand opposite it with one square in between, when the other side has to move (the opposition); a step to the wrong side loses")
                if b.king(foe) in key_squares(p, foe):
                    s.append(f"here it is too late for that: {SIDE[foe]}'s king already stands on a key square")
            else:
                s.append(f"the king has to stay close enough to catch it: from {sn(b.king(c))} it is in time now, a step away may be one too many")
            return s, ar
        s.append(f"{SIDE[foe]}'s {NUM[x['own']]} pawns against {NUM[x['opp']]} {'on the ' + x['wing'] if x['wing'] != 'centre' else 'in the centre'}" if kind == "majority" else f"{SIDE[foe]}'s passed pawn on {sn(p)}")
        stop = next((q for q in (p + d, p + 2 * d) if 0 <= q < 64 and _near(b, c, q, mp)), None)
        if stop is not None:
            how, a = _near(b, c, stop, mp)
            s.append((f"{_men(b, [a])} already blocks it on {sn(stop)}: " + (f"keep it there, but it is attacked by {_men(b, hit[:2])}, so make sure that it stays protected" if (hit := list(b.attackers(foe, stop))) else "keep it there")) if how == "stands" else f"stop it early: {_way(b, [a, stop])} blocks the {chess.FILE_NAMES[fl(p)]}-pawn")
            if how != "stands":
                ar.append((a, stop))
        elif 0 <= p + d < 64:
            q = p + d
            g = list(b.attackers(c, q))
            if kind == "majority" and _rk(p, foe) <= 3:
                s.append(f"the passed pawn will come on the {chess.FILE_NAMES[fl(p)]}-file, so keep a piece or the king near it")
            else:
                s.append(f"the square in front of it, {sn(q)}, is the one to hold" + (f"; {_men(b, g[:2])} cover{'s' if len(g) == 1 else ''} it" if g else "; nothing covers it yet"))
        if kind == "majority":
            s.append("do not start trades of pawns there, they bring the passed pawn closer; look for play on the other wing")
    elif kind in ("weak", "half"):
        p, k0 = x
        df, at = list(b.attackers(c, p)), list(b.attackers(foe, p))
        s.append(f"its {k0 + ' ' if kind == 'weak' and k0 else ''}pawn on {sn(p)}{' on the half-open file' if kind == 'half' else ''}: attacked by {_men(b, at) if at else 'nothing yet'}, guarded by {_men(b, df) if df else 'nothing'}")
        t = p + _step(c)
        k, r = _cost(mp, p, t) if 0 <= t < 64 and not b.piece_at(t) else (None, "")
        hits = [q for q in chess.SquareSet(chess.BB_PAWN_ATTACKS[c][t]) if b.piece_at(q) == chess.Piece(P, foe)] if 0 <= t < 64 else []
        if k is not None and k <= OK and (hits or not [q for q in b.attackers(foe, t)]):
            s.append(f"it can move: {sn(t)} " + (f"offers a trade against the pawn on {sn(hits[0])}, and then the weakness is gone" if hits else "costs nothing" + (", and there it is protected" if [q for q in b.attackers(c, t) if q != p] else "")))
            ar.append((p, t))
        elif len(at) >= len(df):
            h = _via(b, rt, p) if rt is not None else _helper(b, mp, c, p, end)
            if h:
                s.append(f"one more defender: {_way(b, h[1])}")
                ar += list(zip(h[1], h[1][1:]))
        else:
            s.append("that is enough for now; an active piece is better than one more guard")
    elif kind == "king":
        ring = chess.SquareSet(chess.BB_KING_ATTACKS[x])
        men = [a for a in chess.SquareSet(b.occupied_co[foe]) if b.piece_type_at(a) not in (P, K) and b.attacks(a) & ring]
        s.append(f"its own king on {sn(x)}, at which {NUM[min(8, len(men))]} piece{'s' if len(men) != 1 else ''} aim{'' if len(men) != 1 else 's'}")
        tr = next(((a, m) for m in sorted(men, key=lambda q: -ST_VAL[b.piece_type_at(q)]) for a in b.attackers(c, m) if ST_VAL[b.piece_type_at(a)] == ST_VAL[b.piece_type_at(m)] and (k := _cost(mp, a, m)[0]) is not None and k <= OK), None)
        if tr:
            s.append(f"trade an attacker: {_way(b, [tr[0], tr[1]]).replace('-', 'x')}")
            ar.append(tr)
        soft = [q for q in ring if b.attackers(foe, q) and not b.piece_at(q) and all(b.piece_type_at(a) == K for a in b.attackers(c, q))]
        h = (_via(b, rt, soft[0]) if rt is not None else _helper(b, mp, c, soft[0], False)) if soft else None
        if h:
            s.append(f"{sn(soft[0])} is guarded by the king alone: {_way(b, h[1])} helps")
            ar += list(zip(h[1], h[1][1:]))
        s.append("keep the pawns in front of the king where they are as long as nothing forces them")
    else:
        f, e = x
        g = list(b.attackers(c, e))
        s.append(f"the open {chess.FILE_NAMES[f]}-file: {SIDE[foe]} wants to get in on {sn(e)}, " + (f"guarded by {_men(b, g[:2])}" if g else "which nothing guards yet"))
        t = next(((q, y) for q in b.pieces(R, c) for y in b.attacks(q) if fl(y) == f and not b.piece_at(y) and (k := _cost(mp, q, y)[0]) is not None and k <= OK), None)
        if t and not any(fl(q) == f for q in b.pieces(R, c)):
            s.append(f"{_way(b, list(t))} offers the trade on that file")
            ar.append(t)
    return s, ar


def support(b: chess.Board, c: bool, z: tuple, seqs: list) -> float:
    """In which share of the engine's good lines side c does something for target z."""
    kind, x, n = z[1], z[2], 0
    p = x["candidate"] if kind == "majority" else x[0] if kind in ("weak", "half") else x if kind in ("passed", "king") else None
    for seq in seqs:
        for y, m in seq:
            if y.turn != c:
                continue
            pt, t = y.piece_type_at(m.from_square), m.to_square
            if kind == "majority":
                ok = pt == P and x["files"][0] <= fl(m.from_square) <= x["files"][1]
            elif kind == "passed":
                ok = pt == P and fl(m.from_square) == fl(p) or pt == R and fl(t) == fl(p) or pt == K and chess.square_distance(t, p) < chess.square_distance(m.from_square, p)
            elif kind == "file":
                ok = pt == R and fl(t) == x[0]
            else:
                w = y.copy(stack=False)
                w.push(m)
                goal = [p] if kind != "king" else [q for q in chess.SquareSet(chess.BB_KING_ATTACKS[y.king(not c)])]
                ok = t in goal or any(g in w.attacks(t) and g not in y.attacks(m.from_square) for g in goal)
            if ok:
                n += 1
                break
    return n / len(seqs) if seqs else 0.0


def _loose(b: chess.Board, mp: dict | None, c: bool, z: tuple) -> bool:
    """Can the pawn that is the target simply walk away?"""
    p = z[2][0]
    t = p - _step(c)
    k = _cost(mp, p, t)[0] if 0 <= t < 64 and not b.piece_at(t) else None
    return k is not None and k <= OK


def _taken(b: chess.Board, mp: dict | None, c: bool, z: tuple) -> bool:
    return any((k := _cost(mp, a, z[2][0])[0]) is not None and k <= OK for a in b.attackers(c, z[2][0]))


def _said(z: tuple, r: str) -> bool:
    """Does the reason r of 'Where to play' speak of target z?"""
    k, x = z[1], z[2]
    return "majority" in r if k == "majority" else "king" in r if k == "king" else f"{chess.FILE_NAMES[x[0]]}-file" in r if k == "file" else \
        f"pawn on {sn(x)}" in r if k == "passed" else f"pawn on {sn(x[0])}" in r or k == "half" and f"half-open {chess.FILE_NAMES[fl(x[0])]}-file" in r


def rows(b: chess.Board, mp: dict | None, end: bool, kings: tuple = (False, False), say: dict | None = None, seqs: list | None = None, routes: dict | None = None) -> dict:
    """{colour: [card rows]}: 'Plan' (and a 'Second target') and 'Watch out' (the best target of the other side)."""
    T = {c: targets(b, c, end, kings[0 if c else 1], seqs) for c in (True, False)}
    for c in (True, False):                                    # the card says where to play: the first target is the one it names
        rs = (say or {}).get(c) or []
        for i, z in enumerate(T[c]):
            w = z[0] + next((1.5 - 0.5 * i for i, r in enumerate(rs) if _said(z, r)), 0)
            if z[1] in ("weak", "half"):
                w += 4 if _taken(b, mp, c, z) else (-2.5 if z[1] == "half" else -0.8) if _loose(b, mp, c, z) else 0
            if z[1] in ("weak", "half") and not end:           # a target needs one more attacker, or it is only a pawn on the board
                w -= 0 if _helper(b, mp, c, z[2][0], False) or len(b.attackers(c, z[2][0])) > len(b.attackers(not c, z[2][0])) else 1.5
            if seqs:                                           # strong play goes there too, or it is not the plan
                k = support(b, c, z, seqs)
                w = 0.5 * w + 4 * k if k >= 0.34 else 0.5 * w + 2 * k - (0 if end else 1)
            T[c][i] = (w, z[1], z[2])
        T[c] = sorted((z for z in T[c] if z[0] >= (1.6 if seqs else 1.3)), key=lambda z: -z[0])
    out = {}
    for c in (True, False):
        rs, own = [], T[c]
        pick = own[:1] + [z for z in own[1:] if z[1] != own[0][1] and z[0] >= 2][:1]
        for n, z in enumerate(pick):
            fall = RT.hits(b, seqs, c).get(z[2][0], 0) if seqs and z[1] in ("weak", "half") else 0
            if routes is not None and z[1] in ("weak", "half") and fall < 0.34 and not _taken(b, mp, c, z) and not _via(b, routes.get(c) or [], z[2][0]):
                continue                                       # it does not fall and nobody new comes: no target
            s, ar = attack(b, mp, c, z, end, pick[1] if n == 0 and len(pick) > 1 else None, routes.get(c) if routes else None, fall)
            if len(s) > 1:
                rs.append(dict(k="Second target" if rs else "Plan", t=numbered(s), arrows=ar))
        done = {z[2][0] if z[1] in ("weak", "half") else z[2] for z in pick if z[1] in ("weak", "half", "passed")} if rs else set()
        foe = [z for z in T[not c] if not (z[1] == "passed" and z[2] in done) and (z[1] not in ("weak", "half") or b.attackers(not c, z[2][0]))]
        if foe and foe[0][0] >= 1.6:
            s, ar = defend(b, mp, c, foe[0], end, routes.get(c) if routes else None)
            if len(s) > 1:
                rs.append(dict(k="Watch out", t=numbered(s), arrows=ar))
        out[c] = rs
    return out


def numbered(s: list) -> str:
    """The first sentence is the target; what follows are steps."""
    up = lambda x: x if x[:2] in {sn(q) for q in chess.SQUARES} or x[:1].isupper() else x[0].upper() + x[1:]
    return ". ".join(up(x) for x in s)
