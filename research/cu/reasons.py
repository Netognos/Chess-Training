"""A reason for the better move when the other rules found none. Every reason is checked on the board or in the engine's lines:
it wins material sooner, it had to come first, it opens a file for a rook, it protects what was under attack, or its piece is
worth more on the new square (the piece map, cu/square_map)."""
from __future__ import annotations

import re

import chess

from . import square_map as SM
from .basics import PN, SIDE, balance, fl, passed, rk, sn
from .consequence import _see
from .material import VAL, outcome

BAD = ("inaccuracy", "mistake", "blunder")
# "Nf3 was clearly better", with nothing behind it that says why
OPEN = re.compile(r"((?:[Tt]he pawn move )?((?:[NBRQK][a-h1-8]{0,2}x?|[a-h]x)?[a-h][1-8](?:=[NBRQ])?|O-O(?:-O)?)(\+?) (?:was (?:clearly )?better|was a little more precise|was more precise)|"
                  r"misses ((?:[NBRQK][a-h1-8]{0,2}x?|[a-h]x)?[a-h][1-8](?:=[NBRQ])?|O-O(?:-O)?)(\+?), which was clearly better)((?: \([^)]*\))?)(?=[.;])")


def _cp(e: dict | None, us: bool) -> int | None:
    v = (e or {}).get("cp")
    return None if v is None else v if us else -v


def fits(q: dict, gain: float) -> bool:
    """The evaluation after the better move agrees with the material it is said to win."""
    us = q["color"] == "w"
    x = _cp((q.get("alternatives") or [{}])[0].get("eval"), us)
    if x is None:
        return False
    after = balance(chess.Board(q["fen"]), us) + gain
    return x >= 45 * after if after > 0 else x >= 100 * after - 100


def _lines(q: dict) -> tuple:
    ln = {x["kind"]: x["moves"] for x in q.get("lines", [])}
    return ln.get("best") or [], ln.get("refutation") or []


def king_first(q: dict) -> str:
    """Pawn ending: a pawn was pushed where the king had to go first."""
    b, a = chess.Board(q["fen"]), q["alternatives"][0]
    m, mp, us = chess.Move.from_uci(a["uci"]), chess.Move.from_uci(q["uci"]), b.turn
    if b.occupied != b.pawns | b.kings or b.piece_type_at(m.from_square) != chess.KING or b.piece_type_at(mp.from_square) != chess.PAWN:
        return ""
    if passed(b, mp.from_square, us) and rk(m.to_square, us) > rk(mp.from_square, us) and abs(fl(m.to_square) - fl(mp.from_square)) <= 1:
        return "the king goes in front of its pawn and clears the way; a pawn that runs ahead of its king is stopped"
    return ""


def _material(q: dict) -> str:
    best, ref = _lines(q)
    us, bu, ru = q["color"] == "w", [x["uci"] for x in best], [x["uci"] for x in ref]
    end = outcome(q["fen"], bu[:13], us)
    if len(bu) < 3 or end.net < 1 or end.mate:
        return ""
    for n in (5, 9, 13):
        x, y = outcome(q["fen"], bu[:n], us), outcome(q["fen"], ru[:n], us)
        if x.net >= 1 and x.net - max(0, y.net) >= 1 and x.words() and fits(q, x.net):
            k = next((i for i in range(0, min(len(best), n), 2) if "x" in best[i]["san"] and outcome(q["fen"], bu[:i + 1] + bu[i + 1:i + 2], us).net >= 1), 0)
            way = " ".join(z["san"] for z in best[:k + 1])
            return f"wins {'back ' if x.back() else ''}{x.words()}" + (f" ({way})" if 2 <= k <= 6 else "")
    return ""


def by_force(q: dict, prev: dict | None) -> str:
    """'9.g4 Bg6 10.g5 d5 11.Bxc6 bxc6 12.gxf6 wins a knight': what the side to move wins with best play, or ''."""
    us, pv = q["color"] == "w", list(q.get("pv") or [])
    base = prev["fen"] if prev and "x" in prev["san"] else None   # what is only taken back is not won
    for n in (5, 9, 13):
        x = outcome(q["fen"], pv[:n], us, base_fen=base)
        if len(pv) >= 3 and x.net >= 1 and not x.mate and x.words() and outcome(q["fen"], pv[:13], us, base_fen=base).net >= 1:
            e, after = _cp(q.get("eval"), us), balance(chess.Board(q["fen"]), us) + x.net
            if e is None or e < 45 * after:
                return ""
            b, k = chess.Board(q["fen"]), 0
            for i, u in enumerate(pv[:n]):
                m = chess.Move.from_uci(u)
                if i % 2 == 0 and b.is_capture(m) and outcome(q["fen"], pv[:i + 1] + pv[i + 1:i + 2], us, base_fen=base).net >= x.net:
                    k = i
                    break
                b.push(m)
            way = chess.Board(q["fen"]).variation_san([chess.Move.from_uci(u) for u in pv[:k + 1]])
            return re.sub(r"(\d\.+) ", r"\1", way) + f" wins {'back ' if x.back() else ''}{x.words()}"
    return ""


def _order(q: dict) -> str:
    """The better move comes next in the line of the move that was played."""
    a, (_, ref) = q["alternatives"][0], _lines(q)
    if len(ref) > 2 and ref[2]["uci"] == a["uci"] and "+" in q["san"]:
        return f"at once, because the check only helps {SIDE[q['color'] != 'w']}: {ref[1]['san']} comes with a gain of time"
    return ""


def _file(q: dict) -> str:
    b, a, (best, _) = chess.Board(q["fen"]), q["alternatives"][0], _lines(q)
    m, us = chess.Move.from_uci(a["uci"]), b.turn
    if b.piece_type_at(m.from_square) != chess.PAWN or len(best) < 3:
        return ""
    f = fl(m.to_square)
    for i, x in enumerate(best[:6]):
        b.push(chess.Move.from_uci(x["uci"]))
        if i >= 2 and b.turn != us and not any(fl(s) == f for s in b.pieces(chess.PAWN, us)):
            r = [s for s in b.pieces(chess.ROOK, us) if fl(s) == f]
            if r:
                return f"opens the {chess.FILE_NAMES[f]}-file for the rook{'s' if len(b.pieces(chess.ROOK, us)) > 1 else ''} ({' '.join(z['san'] for z in best[:i + 1])})"
    return ""


def _guard(q: dict) -> str:
    """A man that could be taken is protected by the better move and not by the one played."""
    b, us = chess.Board(q["fen"]), q["color"] == "w"
    m, mp = chess.Move.from_uci(q["alternatives"][0]["uci"]), chess.Move.from_uci(q["uci"])
    x, y = b.copy(stack=False), b.copy(stack=False)
    x.push(m)
    y.push(mp)
    for s in sorted(chess.SquareSet(b.occupied_co[us]), key=lambda s: -b.piece_type_at(s)):
        pt = b.piece_type_at(s)
        if pt == chess.KING or s in (m.from_square, mp.from_square) or _see(b, s, not us) < 1:
            continue
        if _see(x, s, not us) < 1 and s in x.attacks(m.to_square) and _see(y, s, not us) >= 1:
            e = min(b.attackers(not us, s), key=lambda z: b.piece_type_at(z))
            return f"protects the {PN[pt]} on {sn(s)}, which the {PN[b.piece_type_at(e)]} on {sn(e)} attacks"
    return ""


def _square(q: dict) -> str:
    """What the piece map says about the squares of the two moves."""
    b, mp_ = chess.Board(q["fen"]), q.get("map")
    if b.is_check():
        return ""

    def g(u):
        m = chess.Move.from_uci(u)
        s, t = m.from_square, m.to_square
        if b.piece_type_at(s) in (chess.PAWN, chess.KING) or b.is_capture(m) or m.promotion:
            return None
        v, x = SM.value(mp_, s), SM.gain(mp_, s, t)
        return None if v is None or x is None else (s, t, v, x)
    a = g(q["alternatives"][0]["uci"])
    if a and a[3] >= .3:
        w = SM.why(b, a[0], a[1], lasting=True)
        return f"the {PN[b.piece_type_at(a[0])]} is worth more there ({a[2] + a[3]:.1f} instead of {a[2]:.1f})" + (f": {w[0][1]}" if w else "")
    p = g(q["uci"])
    if p and p[3] <= -.4:
        return f"on {sn(p[1])} the {PN[b.piece_type_at(p[0])]} does less than on {sn(p[0])} (worth {p[2] + p[3]:.1f} instead of {p[2]:.1f})"
    return ""


def no_recapture(plies: list, i: int, fact: dict) -> dict:
    """The last move of the opponent took something, it could be taken back, and it was not: that is the reason, before all others."""
    q, a = plies[i], (plies[i].get("alternatives") or [None])[0]
    if not i or not a or q.get("cls") not in ("mistake", "blunder"):
        return fact
    b0, m0 = chess.Board(plies[i - 1]["fen"]), chess.Move.from_uci(plies[i - 1]["uci"])
    b, m, x = chess.Board(q["fen"]), chess.Move.from_uci(q["uci"]), chess.Move.from_uci(a["uci"])
    if not b0.is_capture(m0) or x.to_square != m0.to_square or m.to_square == m0.to_square or b.is_capture(m):
        return fact
    pt = b0.piece_type_at(m0.to_square) or chess.PAWN
    if VAL[pt] < 3 or balance(b, b.turn) >= balance(b0, b.turn) + 1:
        return fact
    r = re.search(r"([KQRBNa-h][\w=x]*[+#]?) \(((?:it )?(?:forks|pins|attacks|takes|discovers|opens|traps)[^)]*)\)", fact.get("reason") or "")
    side = SIDE[not b.turn]
    fact.update(cause="recapture", missed=False, reason=f"it does not take back on {sn(m0.to_square)}, so {side} stays a {PN[pt]} ahead" + (f"; and now {r[1]} comes too ({r[2]})" if r else ""))
    return fact


def offers(q: dict, nx: dict | None) -> str:
    """The move leaves a piece where it can be taken, and that is no accident: what happens when it is taken."""
    if not nx or "#" in q["san"] or q["san"].startswith("O-O"):
        return ""
    b, a, us = chess.Board(q["fen"]), chess.Board(q["fen_after"]), q["color"] == "w"
    if a.is_check():
        return ""
    left = [s for s in chess.SquareSet(a.occupied_co[us]) if a.piece_type_at(s) not in (chess.PAWN, chess.KING) and _see(a, s, not us) >= 2]
    if not left:
        return ""
    s = max(left, key=lambda s: VAL[a.piece_type_at(s)])
    if s == chess.Move.from_uci(q["uci"]).to_square and b.is_capture(chess.Move.from_uci(q["uci"])):
        return ""                                              # a trade that is not finished yet
    al = next((z for z in nx.get("alternatives") or [] if z["uci"][2:4] == sn(s)), None)
    ms = (al or {}).get("moves") or []
    if len(ms) < 3 or "+" in ms[0]["san"]:
        return ""
    net = outcome(q["fen_after"], [z["uci"] for z in ms[:9]], not us).net
    wp = lambda e: (e or {}).get("wp", 50) if us else 100 - (e or {}).get("wp", 50)
    if net >= 2 and wp(al.get("eval")) < wp(q.get("eval_after")) + 3 and wp(al.get("eval")) < 45:
        return ""                                              # it is simply lost
    pt, x = a.piece_type_at(s), a.copy(stack=False)
    x.push_uci(ms[0]["uci"])
    r = chess.Move.from_uci(ms[1]["uci"])
    back = x.piece_type_at(r.to_square) if x.is_capture(r) and not x.is_en_passant(r) else None
    n = f"{a.fullmove_number}{'.' if a.turn else '...'}{ms[0]['san']}" + (f" {a.fullmove_number + 1}.{ms[1]['san']}" if us else f" {ms[1]['san']}")
    if net <= 1 and back and VAL[back] >= VAL[pt] - 1:
        end = f"{n} takes {'back' if r.to_square == s else f'the {PN[back]} in return'}"
    elif net <= 1:
        end = f"after {n} the {PN[pt]} is won back"
    else:
        return ""
    m = chess.Move.from_uci(q["uci"])
    new = [z for z in a.attackers(not us, s) - b.attackers(not us, s) if m.from_square in chess.SquareSet.between(z, s)]
    if new and m.to_square != s:
        return f"it offers the {PN[pt]}: the {PN[b.piece_type_at(m.from_square)]} leaves the line between the {PN[a.piece_type_at(new[0])]} on {sn(new[0])} and the {PN[pt]} on {sn(s)}, but {end}"
    return f"the {PN[pt]} can be taken there, but {end}" if m.to_square == s else f"the {PN[pt]} on {sn(s)} can be taken, but {end}"


def right_moment(plies: list, i: int) -> str:
    """The move played now as a mistake was the best one some moves earlier."""
    q = plies[i]
    for j in range(i - 2, max(-1, i - 11), -2):
        a = (plies[j].get("alternatives") or [None])[0]
        if a and a["uci"] == q["uci"] and plies[j]["uci"] != q["uci"] and plies[j].get("cls") in BAD:
            return f"{q['san'].rstrip('+')} had its moment {'one move' if i - j == 2 else f'{(i - j) // 2} moves'} earlier, on move {chess.Board(plies[j]['fen']).fullmove_number}; now it comes too late"
    return ""


def keeps(q: dict) -> str:
    """What an attacked piece still does from the square it steps back to: 'keeps the pin on the knight on f3'."""
    b, a, m, us = chess.Board(q["fen"]), chess.Board(q["fen_after"]), chess.Move.from_uci(q["uci"]), q["color"] == "w"
    p = a.piece_at(m.to_square)
    for e in a.attacks(m.to_square):
        if a.color_at(e) != (not us) or a.piece_type_at(e) in (chess.KING, chess.PAWN) or e not in b.attacks(m.from_square) or p.piece_type not in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            continue
        x = a.copy(stack=False)
        x.remove_piece_at(e)
        for z in x.attacks(m.to_square) - a.attacks(m.to_square):
            if x.color_at(z) == (not us) and VAL.get(x.piece_type_at(z), 0) + 99 * (x.piece_type_at(z) == chess.KING) > max(VAL[a.piece_type_at(e)], VAL[p.piece_type]):
                return f"the {PN[p.piece_type]} steps back and keeps the {PN[a.piece_type_at(e)]} on {sn(e)} pinned to the {PN[x.piece_type_at(z)]}"
    return ""


ALL = (king_first, _order, _material, _guard, _file, _square)


def better(q: dict, rules: tuple = ALL) -> str:
    a = (q.get("alternatives") or [None])[0]
    if not a or a.get("san") == q["san"]:
        return ""
    for f in rules:
        t = f(q)
        if t:
            return t
    return ""


AWAY = re.compile(r": (?:it )?(?:takes the \w+ out of attack|moves the attacked \w+ to safety|saves the attacked \w+)\.$")


def apply(g: dict, views: list) -> None:
    ps = g["plies"]
    for i, q in enumerate(ps):
        ms = [m for v in views for m in v["moments"] if m.get("idx") == i]
        sh = q.get("short") or f"{q['san']}."
        if AWAY.search(sh):                                    # that it moves away is seen on the board
            t = keeps(q)
            q["short"] = sh = f"{q['san']}: {t}." if t else f"{q['san']}."
        if not re.search(r"offers|sacrific|gives up|under attack|loses|forced mate", sh):
            t = offers(q, ps[i + 1] if i + 1 < len(ps) else None)
            if t:
                q["short"] = sh = f"{q['san']}{q['symbol'] if q.get('cls') in BAD else ''}: {t}" + ("; " + sh.split(": ", 1)[1] if ": " in sh else ".")
        if q.get("cls") not in BAD:
            continue
        t = right_moment(ps, i)
        if t:
            q["short"] = sh = sh.rstrip(".") + f". {t}."
            for m in ms:
                m["text"] = m["text"].rstrip() + f" {t}."
        if not any(OPEN.search(x or "") for x in [q.get("short")] + [m["text"] for m in ms]):
            continue
        san = (q.get("alternatives") or [{}])[0].get("san")
        other = bool(re.search(r"\bit (?:allows|loses|leaves|gives|takes|weakens|does not)|in the long run", q.get("short") or ""))
        t = better(q, (king_first, _order, _guard, _file) if other else ALL)
        if not t:
            continue

        def f(x):
            def one(m):
                if (m[2] or m[4]) + (m[3] or m[5] or "") != san:
                    return m[0]
                if t.startswith("at once"):
                    return f"{'misses ' if m[4] else ''}{san} {t}"
                if m[4]:                                       # 'it misses X, which was clearly better'
                    return f"misses {san}, which {t}" if re.match(r"wins|opens|protects", t) else f"misses {san}: {t}"
                return f"{m[1]}{m[6]}: {t}"
            return OPEN.sub(one, x or "", count=1)
        q["short"] = f(q.get("short"))
        for m in ms:
            m["text"] = f(m["text"])
