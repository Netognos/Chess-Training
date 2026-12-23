"""The opening in depth: what the difference is between the move played, the main move and a rarer one.

For every move of theory (and the first move after it) up to four moves are put side by side: how often players rated 2200+
chose them, how they scored, what each move does on the board, where it usually leads (name, next moves, pawn structure) and the
engine's number. Sources: the master book (cu/book), the board itself, the structure names (cu/structures).
"""
from __future__ import annotations

import chess

from . import book as BK
from . import structures as ST
from .basics import PN
from .opening_ideas import ideas

CENTRE = (chess.D4, chess.E4, chess.D5, chess.E5)
HOME = {True: (chess.C1, chess.F1), False: (chess.C8, chess.F8)}
sn, fl = chess.square_name, chess.square_file
VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 99}


def _join(a: list) -> str:
    return (", and " if any("," in x for x in a) else " and ").join(a)


def _rk(s: int, c: bool) -> int:
    r = chess.square_rank(s)
    return r + 1 if c else 8 - r


def _and(a: list) -> str:
    return " and ".join([", ".join(a[:-1]), a[-1]] if len(a) > 1 else a)


def does(b: chess.Board, m: chess.Move) -> list:
    """[(key, clause)] the idea of the move (cu/opening_ideas) and what else it does, most important first."""
    top, seen = ideas(b, m), set()
    for _, _, gone in top:
        seen |= gone
    return [(k, t) for k, t, _ in top[:2]] + [(k, t) for k, t in plain(b, m) if k.rstrip("0123456789") not in seen]


def plain(b: chess.Board, m: chess.Move) -> list:
    """[(key, clause)] what the move does; every clause can be checked on the board."""
    c, foe = b.turn, not b.turn
    pt, t = b.piece_type_at(m.from_square), m.to_square
    x = b.copy(stack=False)
    x.push(m)
    if b.is_castling(m):
        return [("castle", "brings the king to safety and a rook towards the centre")]
    out = []
    a0, a1 = b.attacks(m.from_square), x.attacks(t)
    cap = b.piece_type_at(t) or (1 if b.is_en_passant(m) else None)
    if x.is_check():
        out.append(("check", "gives check"))
    if cap:
        mid = cap == 1 and t in CENTRE + (chess.C4, chess.C5, chess.F4, chess.F5)
        out.append(("take", f"takes the {PN[cap]} on {sn(t)}" + (", so the tension in the centre is gone" if mid and pt == 1 else "")))
    if pt in (2, 3) and _rk(m.from_square, c) == 1:
        k = [q for q in CENTRE if q in a1]
        if m.from_square == HOME[c][0] and fl(t) >= 4 and b.piece_at(chess.E2 if c else chess.E7) == chess.Piece(1, c):
            out.append(("outside", "brings the bishop out before the e-pawn shuts it in"))
        elif t in (chess.B2, chess.G2, chess.B7, chess.G7):
            long_ = [q for q in chess.SquareSet(chess.BB_DIAG_ATTACKS[t][0]) if q in (27, 28, 35, 36)]
            out.append(("fianchetto", f"puts the bishop on the long diagonal, aiming at {_and([sn(q) for q in long_])}"))
        else:
            out.append((f"dev{m.from_square}", f"brings the {PN[pt]} out" + (f", covering {_and([sn(q) for q in k])}" if k else "")))
        if pt == 2 and t in (chess.C3, chess.C6) and b.piece_at(chess.C2 if c else chess.C7) == chess.Piece(1, c) and b.piece_at(chess.D4 if c else chess.D5) == chess.Piece(1, c):
            out.append(("cpawn", "stands in front of its own c-pawn, which can no longer attack the centre"))
    for p in a1:                                               # what it attacks now
        q = x.piece_type_at(p)
        if x.color_at(p) != foe or q == 6 or p in a0 and pt != 1:
            continue
        if VAL[q] > VAL[pt] or q != 1 and not x.attackers(foe, p):
            out.append((f"hit{p}", f"attacks the {PN[q]} on {sn(p)}"))
        elif q == 1 and (p in CENTRE or not x.attackers(foe, p)):
            out.append((f"hit{p}", f"attacks the pawn on {sn(p)}"))
        elif q == 2 and pt == 3 and x.is_pinned(foe, p):
            out.append((f"pin{p}", f"pins the knight on {sn(p)} to the king"))
        elif q == 2 and pt == 3:
            y = x.copy(stack=False)
            y.remove_piece_at(p)
            d = [z for z in y.attacks(t) if y.piece_type_at(z) == 5 and y.color_at(z) == foe]
            if d or _rk(p, foe) > 1:
                out.append((f"pin{p}", f"pins the knight on {sn(p)} to the queen" if d else f"puts pressure on the knight on {sn(p)}"))
    if pt == 1:
        if t in CENTRE and not cap:
            out.append(("centre", f"puts a pawn on {sn(t)} in the centre"))
        elif not cap and any(q in a1 for q in CENTRE) and not any(k.startswith("hit") for k, _ in out):
            q = [q for q in CENTRE if q in a1 and x.color_at(q) != c]
            if q:
                out.append(("cover", f"covers {_and([sn(z) for z in q])}" + (" with a pawn from the side" if fl(t) in (2, 5) else "")))
        if not cap and x.is_attacked_by(foe, t) and not x.is_attacked_by(c, t):
            out.append(("gambit", f"lets the pawn on {sn(t)} be taken for now"))
    own = [p for p in a1 if x.piece_type_at(p) == 1 and x.color_at(p) == c and p in CENTRE and p not in a0]
    if own:
        more = all(b.attackers(c, p) for p in own)
        out.append(("guard", f"{'gives' if more else 'protects'} the pawn on {_and([sn(p) for p in own])}{' extra protection' if more else ''}"))
    if pt == 1:
        for h in HOME[c]:
            if x.piece_at(h) != chess.Piece(3, c):
                continue
            free = [len([q for q in z.attacks(h) if z.color_at(q) != c]) for z in (b, x)]
            nm = "b2" if h == chess.C1 else "g2" if h == chess.F1 else "b7" if h == chess.C8 else "g7"
            if sn(m.from_square) == nm:
                out.append(("room", f"makes room for the bishop on {nm}"))
            elif free[1] >= free[0] + 2:
                out.append((f"open{h}", f"opens the way for the bishop on {sn(h)}"))
            elif fl(m.from_square) == 4 and h == HOME[c][0] and free[1] <= 2 < 8 and x.piece_at(chess.D4 if c else chess.D5) == chess.Piece(1, c) and _rk(t, c) == 3:
                out.append(("shut", f"leaves the bishop on {sn(h)} behind its own pawns"))
    if pt == 5 and _rk(m.from_square, c) == 1 and len(b.pieces(2, c) | b.pieces(3, c)) and not cap:
        out.append(("queen", "brings the queen out early"))
    if not cap:
        tens = [(p, q) for p in b.pieces(1, c) for q in b.attacks(p) if b.piece_at(q) == chess.Piece(1, foe) and q in CENTRE + (chess.C4, chess.C5)]
        if tens and all(x.piece_at(p) for p, _ in tens) and m.from_square not in [p for p, _ in tens]:
            out.append(("tension", f"keeps the tension between {sn(tens[0][0])} and {sn(tens[0][1])}"))
    if pt == 1 and b.fullmove_number <= 12:                    # the price of a pawn move: a square that no pawn guards any more
        for q in CENTRE:
            if _rk(q, c) in (4, 5) and abs(fl(q) - fl(t)) == 1 and x.piece_at(q) != chess.Piece(1, c) and _rk(q, c) == 4:
                can = lambda z: any(abs(fl(p) - fl(q)) == 1 and _rk(p, c) < _rk(q, c) for p in z.pieces(1, c))      # noqa: E731
                if can(b) and not can(x):
                    out.insert(min(1, len(out)), (f"hole{q}", f"gives up the square {sn(q)}: no pawn of its own can guard it any more"))
    if not out and pt == 1 and fl(t) in (0, 1, 6, 7):
        out.append(("nothing", "brings no piece out and does nothing in the centre"))
    return out


def follow(b: chess.Board, uci: str, n: int = 14) -> tuple:
    """(the usual next moves in SAN, the board after them): from the move on, always the most played one (20 games or more)."""
    x = b.copy(stack=False)
    x.push_uci(uci)
    sans = []
    while len(sans) < n:
        ms = BK.master_moves(x)
        if not ms or ms[0]["games"] < 20:
            break
        sans.append(ms[0]["san"])
        x.push_uci(ms[0]["uci"])
    return sans, x


def _line(b: chess.Board, uci: str, sans: list) -> str:
    x = b.copy(stack=False)
    out = []
    for i, s in enumerate([b.san(chess.Move.from_uci(uci))] + sans):
        out.append((f"{x.fullmove_number}." if x.turn else f"{x.fullmove_number}..." if not i else "") + s)
        x.push_san(s)
    return " ".join(out)


def _structure(x: chess.Board) -> str:
    z = ST.named_structures(x)
    return z[0]["name"] if z else ""


def row(b: chess.Board, mv: dict, kind: str) -> dict:
    n, s = mv["games"], mv["score"]
    m = chess.Move.from_uci(mv["uci"])
    sans, end = follow(b, mv["uci"])
    x = b.copy(stack=False)
    x.push(m)
    nm = BK.opening_name(x)[1] or ""
    return dict(uci=mv["uci"], san=mv["san"], kind=kind, games=n, score=s, name=nm, line=_line(b, mv["uci"], sans[:5]),
                does=[z for _, z in does(b, m)][:3], structure=_structure(end) if len(sans) >= 8 else "")


def compare(b: chess.Board, uci: str) -> dict | None:
    """The rows for one position (the move played, the main move, the second move, a rarer one that scores well)."""
    ms = BK.counted(b)
    total = sum(z["games"] for z in ms)
    if total < 20:
        return None
    played = next((z for z in ms if z["uci"] == uci), None)
    pick = [(ms[0], "main")] + ([(ms[1], "second")] if len(ms) > 1 and ms[1]["games"] >= max(5, 0.05 * total) else [])
    if played and played not in [z for z, _ in pick]:
        pick.append((played, "played"))
    rare = [z for z in ms if z["score"] is not None and z["games"] >= 30 and z["games"] < 0.08 * total and z not in [y for y, _ in pick]]
    if rare:
        pick.append((max(rare, key=lambda z: (z["score"] - 100 / z["games"] ** 0.5, z["games"])), "rare"))
    if not played:
        pick.append((dict(uci=uci, san=b.san(chess.Move.from_uci(uci)), games=0, capped=False, score=None), "played"))
    rows = [row(b, z, k) for z, k in pick]
    for r in rows:
        r["share"] = round(100 * r["games"] / total, 1)
        r["played"] = r["uci"] == uci
    return dict(total=total, rows=rows)


def _difference(p: dict, o: dict, pl: list, ol: list) -> str:
    """What the move p does that o does not, and the other way round (pl, ol: keys and clauses)."""
    kp, ko = {k for k, _ in pl}, {k for k, _ in ol}
    a = [z for k, z in pl if k not in ko][:2]
    c = [z for k, z in ol if k not in kp][:2]
    out = []
    if a:
        out.append(f"{p['san']} {_join(a)}")
    if c:
        out.append(f"{o['san']} {_join(c)}")
    return "; ".join(out)


def _score(p: dict, o: dict, who: str) -> str:
    if p["score"] is None or o["score"] is None or min(p["games"], o["games"]) < 50 or abs(p["score"] - o["score"]) < 3:
        return ""
    return f"{(p if p['score'] > o['score'] else o)['san']} has given {who} the better results."


def text(b: chess.Board, d: dict) -> list:
    """The difference in words: [paragraph, ...]. The numbers stand in the table."""
    who = "White" if b.turn else "Black"
    p = next(r for r in d["rows"] if r["played"])
    main = d["rows"][0]
    D = {r["san"]: does(b, chess.Move.from_uci(r["uci"])) for r in d["rows"]}
    o = next((r for r in d["rows"] if r["kind"] == "second"), None) if p is main else main
    out = []
    if o is None:
        out.append(f"{p['san']} is {'what nearly everyone plays here' if p['share'] >= 90 else 'the main move'}.")
    else:
        lead = f"{p['san']} is the main move, {o['san']} the second choice." if p is main else f"{o['san']} is the main move; {p['san']} is {'also common' if p['share'] >= 10 else 'rare' if p['games'] else 'not in the games of strong players'}."
        z = [lead]
        x = _difference(p, o, D[p["san"]], D[o["san"]])
        if x:
            z.append(f"The difference: {x}.")
        z.append(_score(p, o, who))
        if p.get("ev") is not None and o.get("ev") is not None and abs(p["ev"] - o["ev"]) >= 0.3:
            z.append(f"The engine prefers {(p if p['ev'] > o['ev'] else o)['san']} by {abs(p['ev'] - o['ev']):.1f}.")
        if b.fullmove_number >= 3 and p["structure"] and o["structure"] and p["structure"] != o["structure"]:
            z.append(f"The usual pawn structures differ: {p['structure']} after {p['san']}, {o['structure']} after {o['san']}.")
        out.append(" ".join(x for x in z if x))
    r = next((r for r in d["rows"] if r["kind"] == "rare"), None)
    if r and D[r["san"]]:
        s = main["score"]
        well = "" if s is None or abs(r["score"] - s) < 3 else f" It has scored {'better' if r['score'] > s else 'worse'} than {main['san']}" + (", but in few games." if r["games"] < 150 else ".")
        out.append(f"A rarer try is {r['san']}: it {_join([z for _, z in D[r['san']]][:2])}.{well}")
    return out


def add(plies: list, boards: list, pool=None, nodes: int = 60_000) -> None:
    """p["compare"] = {total, rows, text} for the moves of theory and the first move after it."""
    jobs = []
    for i, p in enumerate(plies[:30]):
        d = compare(boards[i], p["uci"])
        p.pop("compare", None)
        if d:
            p["compare"] = d
            jobs += [(i, r) for r in d["rows"]]
        if p.get("cls") != "book":
            break
    if pool and jobs:
        fens = []
        for i, r in jobs:
            x = boards[i].copy(stack=False)
            x.push_uci(r["uci"])
            fens.append(x.fen())
        for (i, r), z in zip(jobs, pool.analyse(fens, nodes=nodes, multipv=1)):
            if z.lines and z.lines[0].mate is None:
                r["ev"] = round(-z.lines[0].cp / 100, 1)       # the opponent is to move there
    for p, b in zip(plies, boards):
        if p.get("compare"):
            p["compare"]["text"] = text(b, p["compare"])


def short(p: dict) -> str:
    """The one-line comment for a move of theory."""
    d = p.get("compare")
    if not d:
        return ""
    r = next(z for z in d["rows"] if z["played"])
    main = d["rows"][0]
    how = "it is what nearly everyone plays here" if r["share"] >= 90 else "it is the main move here" if r is main else f"a {'common' if r['share'] >= 10 else 'rare'} choice; {main['san']} is played most"
    do = _join(r["does"][:2])
    return f"{p['san']}: {do + '. ' + how[0].upper() + how[1:] if do else how}."
