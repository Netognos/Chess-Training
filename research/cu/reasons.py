"""A reason for the better move when the other rules found none. Every reason is checked on the board or in the engine's lines:
it wins material sooner, it had to come first, it opens a file for a rook, it protects what was under attack, or its piece is
worth more on the new square (the piece map, cu/square_map)."""
from __future__ import annotations

import re

import chess

from . import square_map as SM
from .basics import BAD, PN, SIDE, balance, fl, passed, rk, sn
from .consequence import _see
from .material import VAL, outcome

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


def _trapped(b: chess.Board, ms: list) -> str:
    """The first move of this line leaves an enemy piece without a safe square, and the line wins it (or it goes for a pawn)."""
    us, a = b.turn, b.copy(stack=False)
    if len(ms) < 3 or chess.Move.from_uci(ms[0]["uci"]) not in b.legal_moves:
        return ""
    a.push_uci(ms[0]["uci"])
    for s in chess.SquareSet(a.occupied_co[not us]):
        pt = a.piece_type_at(s)
        if VAL.get(pt, 0) < 3 or pt == chess.KING or SM._free(a, s) or not SM._free(b, s):
            continue
        x, at, gave = a.copy(stack=False), s, True
        for z in ms[1:9]:
            m = chess.Move.from_uci(z["uci"])
            if m not in x.legal_moves:
                break
            if x.turn == us and m.to_square == at:
                if VAL[x.piece_type_at(m.from_square)] > VAL[pt]:        # the piece that takes it may be taken back: then it was not trapped, only traded
                    y = x.copy(stack=False)
                    y.push(m)
                    gave = gave and not y.attackers(y.turn, at)
                if gave:
                    return f"traps the {PN[pt]} on {sn(s)}: it has no safe square left"
                break
            if m.from_square == at:
                at, gave = m.to_square, x.is_capture(m) and VAL[x.piece_type_at(m.to_square) or chess.PAWN] < VAL[pt] - 1
            x.push(m)
    return ""


def _traps(q: dict) -> str:
    t = _trapped(chess.Board(q["fen"]), _lines(q)[0])
    return t if t and fits(q, 1) else ""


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
        return f"the {PN[b.piece_type_at(a[0])]} stands better there: {w[0][1]}" if w else ""
    p = g(q["uci"])
    if p and p[3] <= -.6:
        return f"on {sn(p[1])} the {PN[b.piece_type_at(p[0])]} does less than on {sn(p[0])}"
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


def must_take(q: dict, fact: dict) -> dict:
    """The better move takes a man that does the damage when it is left alone: 'the pawn on c3 had to be taken: now cxb2 ...'."""
    if fact.get("cause") not in ("order", "plan", "missed", "missed_defended", "quiet_threat", "pawn_cover", "guard") or q.get("cls") not in ("mistake", "blunder"):
        return fact
    a, (_, ref) = (q.get("alternatives") or [None])[0], _lines(q)
    if not a or "x" not in a["san"] or len(ref) < 2 or ref[1]["uci"][:2] != a["uci"][2:4]:
        return fact
    x, r = chess.Board(q["fen_after"]), chess.Move.from_uci(ref[1]["uci"])
    pt, cap = x.piece_type_at(r.from_square), x.piece_type_at(r.to_square)
    if not (cap or r.promotion or "+" in ref[1]["san"]) or x.color_at(r.from_square) != x.turn:
        return fact
    near = pt == chess.PAWN and rk(r.to_square, x.turn) == 7
    does = " and ".join(w for w in (f"takes the {PN[cap]}" if cap else "", "becomes a queen" if r.promotion else "is one step from promotion" if near else "", "gives check" if "+" in ref[1]["san"] else "") if w)
    fact.update(cause="forcing", missed=False, better=a["san"], reason=f"the {PN[pt]} on {sn(r.from_square)} had to be taken: " + (f"this only trades pieces ({ref[1]['san'].rstrip('+')})" if "x" in q["san"] and ref[1]["uci"][2:4] == q["uci"][2:4] else f"now {ref[1]['san'].rstrip('+')} {does}"))
    return fact


def hanging(q: dict, fact: dict) -> dict:
    """After the move a piece can simply be taken, and in the engine's line it is: the piece that moved, one that it guarded, or one
    that was already under attack. That says more than a square or a pawn far away."""
    if fact.get("cause") not in ("plan", "pawn_cover", "missed_defended", "missed", "missed_quiet", "missed_check", "quiet_threat", "order", "guard") or q.get("cls") not in ("mistake", "blunder"):
        return fact
    if re.search(r"it loses |forced mate|under attack", fact.get("reason") or ""):
        return fact
    b, a, us = chess.Board(q["fen"]), chess.Board(q["fen_after"]), q["color"] == "w"
    m, best = chess.Move.from_uci(q["uci"]), (q.get("alternatives") or [None])[0]
    _, ref = _lines(q)
    if not best or a.is_check():
        return fact
    x = b.copy(stack=False)
    x.push_uci(best["uci"])
    bt = chess.Move.from_uci(best["uci"]).to_square
    took = b.piece_type_at(m.to_square) if b.is_capture(m) and not b.is_en_passant(m) else None
    for r in ref[1:6:2]:
        s = chess.parse_square(r["uci"][2:4])
        pt = a.piece_type_at(s)
        if pt == chess.PAWN and r in ref[1:4] and a.color_at(s) == us and "x" in r["san"] and s in b.attacks(m.from_square) and s not in a.attacks(m.to_square) \
                and not took and _see(b, s, not us) < 1 and (r is not ref[1] or _see(a, s, not us) >= 1) and s != chess.parse_square(best["uci"][:2]):
            by = f"{r['san'].rstrip('+')}" + (" comes with check" if "+" in r["san"] else " takes it")
            fact.update(cause="guard", missed=False, reason=f"it takes away the guard of the pawn on {sn(s)}: " + (by if r is ref[1] else f"after {ref[1]['san']}, {by}"))
            return fact
        if pt == chess.PAWN and r is ref[1] and a.color_at(s) == us and "x" in r["san"] and _see(b, s, not us) >= 1 and _see(a, s, not us) >= 1 \
                and (x.piece_at(s) != a.piece_at(s) or _see(x, s, not us) < 1) and s != m.to_square:
            fact.update(cause="forcing", missed=False, reason=f"it leaves the pawn on {sn(s)} under attack: {r['san'].rstrip('+')}" + (" takes it with check" if "+" in r["san"] else " takes it"))
            return fact
        if "x" not in r["san"] or a.color_at(s) != us or VAL.get(pt, 0) < 3 or pt == chess.KING or _see(a, s, not us) < 2:
            continue
        if s == m.to_square and took and VAL[took] >= VAL[pt] - 1:
            continue                                           # a trade
        if x.color_at(s) == us and x.piece_type_at(s) == pt and _see(x, s, not us) >= 2 and s != bt:
            continue                                           # it hangs after the better move too
        e = min(a.attackers(not us, s), key=lambda z: a.piece_type_at(z))
        nm, end = f"the {PN[pt]} on {sn(s)}", f"{r['san'].rstrip('+')} takes it"
        if s == m.to_square:
            t = f"{nm} can simply be taken by the {PN[a.piece_type_at(e)]} on {sn(e)}"
        elif s in b.attacks(m.from_square) and s not in a.attacks(m.to_square):
            t = f"it leaves {nm} without protection: {end}"
        else:
            t = f"it leaves {nm} under attack: {end}"
        if took and s != m.to_square:
            t = f"it takes the {PN[took]}, but {t[3:]}"
        if bt == m.to_square and best["uci"] != q["uci"] and took:
            t += f"; {best['san']} takes with the right piece"
            fact["better"] = best["san"]
        fact.update(cause="guard" if "without protection" in t else "forcing", missed=False, reason=t)
        return fact
    return fact


def wrong_taker(q: dict, fact: dict) -> dict:
    """Both moves take on the same square: the pawn that took opens the own king or leaves doubled pawns."""
    a = (q.get("alternatives") or [None])[0]
    if not a or q.get("cls") not in BAD or a["uci"][2:4] != q["uci"][2:4] or a["uci"] == q["uci"] or "x" not in q["san"] or re.search(r"it loses |forced mate|takes with the right", fact.get("reason") or ""):
        return fact
    b, x, us = chess.Board(q["fen"]), chess.Board(q["fen_after"]), q["color"] == "w"
    m, k = chess.Move.from_uci(q["uci"]), b.king(us)
    if b.piece_type_at(m.from_square) != chess.PAWN or b.piece_type_at(chess.parse_square(a["uci"][:2])) == chess.PAWN:
        return fact
    f0, f1 = fl(m.from_square), fl(m.to_square)
    bad = []
    if abs(fl(k) - f0) <= 1 and rk(k, us) <= 2 and rk(m.from_square, us) <= 3 and b.queens:
        bad.append("opens the " + chess.FILE_NAMES[f0] + "-file in front of its own king")
    if sum(fl(p) == f1 for p in x.pieces(chess.PAWN, us)) > 1:
        bad.append(f"leaves doubled pawns on the {chess.FILE_NAMES[f1]}-file")
    if bad:
        fact.update(reason=f"the wrong way to take: {q['san']} {' and '.join(bad)}; {a['san']} keeps the pawns together", better=a["san"], missed=False, cause="king_centre" if "king" in bad[0] else "plan")
    return fact


def offers(q: dict, nx: dict | None) -> str:
    """The move leaves a piece where it can be taken, and that is no accident: what happens when it is taken."""
    if not nx or "#" in q["san"]:
        return ""
    b, a, us = chess.Board(q["fen"]), chess.Board(q["fen_after"]), q["color"] == "w"
    wp = lambda e: (e or {}).get("wp", 50) if us else 100 - (e or {}).get("wp", 50)
    if a.is_check() or wp(q.get("eval_after")) < 12:
        return ""
    left = [s for s in chess.SquareSet(a.occupied_co[us]) if a.piece_type_at(s) not in (chess.PAWN, chess.KING) and _see(a, s, not us) >= 2]
    if not left:
        return ""
    s = max(left, key=lambda s: VAL[a.piece_type_at(s)])
    if s == chess.Move.from_uci(q["uci"]).to_square and b.is_capture(chess.Move.from_uci(q["uci"])):
        return ""                                              # a trade that is not finished yet
    al = next((z for z in nx.get("alternatives") or [] if z["uci"][2:4] == sn(s)), None)
    ms = (al or {}).get("moves") or []
    if not al and nx["uci"][2:4] == sn(s) and nx.get("cls") in BAD:      # it was taken in the game, and that was wrong
        al, ms = dict(eval=nx.get("eval_after")), _lines(nx)[1]
    if len(ms) < 3 or "+" in ms[0]["san"]:
        return ""
    net = outcome(q["fen_after"], [z["uci"] for z in ms[:9]], not us).net
    if net >= 2 and wp(al.get("eval")) < wp(q.get("eval_after")) + 3 and wp(al.get("eval")) < 45:
        return ""                                              # it is simply lost
    pt, x = a.piece_type_at(s), a.copy(stack=False)
    x.push_uci(ms[0]["uci"])
    r = chess.Move.from_uci(ms[1]["uci"])
    back = x.piece_type_at(r.to_square) if x.is_capture(r) and not x.is_en_passant(r) else None
    n = f"{a.fullmove_number}{'.' if a.turn else '...'}{ms[0]['san']}" + (f" {a.fullmove_number + 1}.{ms[1]['san']}" if us else f" {ms[1]['san']}")
    gain = outcome(q["fen_after"], [z["uci"] for z in ms[:9]], us)
    if gain.net >= 1 and gain.words() and not gain.mate:
        end = f"{n} wins {gain.words()}"
    elif net <= 1 and back and VAL[back] >= VAL[pt] - 1:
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


def no_castling(q: dict, nx: dict | None) -> str:
    """The king moved and castling is gone: say so, and where the king goes in the engine's line."""
    b, us = chess.Board(q["fen"]), q["color"] == "w"
    m, w = chess.Move.from_uci(q["uci"]), (q.get("eval_after") or {}).get("wp", 50)
    if b.piece_type_at(m.from_square) != chess.KING or b.is_castling(m) or not b.has_castling_rights(us) or not chess.Board(q["fen_after"]).queens or not 10 < w < 90 or b.fullmove_number > 25:
        return ""
    x, home = chess.Board(q["fen_after"]), m.to_square
    for u in ((nx or {}).get("pv") or [])[:12]:
        z = chess.Move.from_uci(u)
        if z not in x.legal_moves:
            break
        if x.turn == us and x.piece_type_at(z.from_square) == chess.KING:
            home = z.to_square
        x.push(z)
    walk = home != m.to_square and fl(home) in (0, 1, 2, 6, 7) and rk(home, us) <= 2
    return f"{SIDE[us]} can no longer castle" + (f"; the king walks to {sn(home)} in the engine's line" if walk else "")


def right_moment(plies: list, i: int) -> str:
    """The move played now as a mistake was the best one some moves earlier."""
    q = plies[i]
    for j in range(i - 2, max(-1, i - 11), -2):
        a = (plies[j].get("alternatives") or [None])[0]
        if a and a["uci"] == q["uci"] and plies[j]["uci"] != q["uci"] and plies[j].get("cls") in BAD:
            return f"{q['san'].rstrip('+')} had its moment {['', 'one move', 'two moves', 'three moves', 'four moves', 'five moves'][(i - j) // 2]} earlier, on move {chess.Board(plies[j]['fen']).fullmove_number}; now it comes too late"
    return ""


def x_type(q: dict) -> int:
    """The kind of piece that makes move q."""
    return chess.Board(q["fen"]).piece_type_at(chess.parse_square(q["uci"][:2]))


def trade(ps: list, i: int) -> str:
    """A capture that is taken back at once: what was traded for what, and what stays behind (doubled pawns, the two bishops)."""
    q = ps[i]
    b, m = chess.Board(q["fen"]), chess.Move.from_uci(q["uci"])
    cap, pt = b.piece_type_at(m.to_square), b.piece_type_at(m.from_square)
    if not cap or not b.is_capture(m):
        return ""
    chk = " with check" if "+" in q["san"] else ""
    if i and "x" in ps[i - 1]["san"] and ps[i - 1]["uci"][2:4] == sn(m.to_square):
        return ""                                              # this one takes back
    nx = ps[i + 1] if i + 1 < len(ps) else None
    if not nx or nx["uci"][2:4] != sn(m.to_square) or VAL[cap] != VAL[pt] or cap == chess.PAWN:
        return f"takes the {PN[cap]}{chk}" if VAL[cap] >= 3 else ""
    us, z = b.turn, chess.Board(nx["fen_after"])
    more = []
    dbl = lambda x, c: {f for f in range(8) if sum(fl(p) == f for p in x.pieces(chess.PAWN, c)) > 1}
    new = dbl(z, not us) - dbl(b, not us)
    if new:
        more.append(f"leaves {SIDE[not us]} with doubled pawns on the {chess.FILE_NAMES[min(new)]}-file")
    r = chess.Move.from_uci(nx["uci"])
    f0 = fl(r.from_square)
    if x_type(nx) == chess.PAWN and any(fl(z_) == f0 for z_ in z.pieces(chess.ROOK, not us)) and not any(fl(p) == f0 for p in z.pieces(chess.PAWN, not us)):
        more.append(f"opens the {chess.FILE_NAMES[f0]}-file for {SIDE[not us]}'s rook")
    two = lambda x, c: len(x.pieces(chess.BISHOP, c)) == 2
    if two(z, not us) and not two(z, us) and two(b, us):
        more.append(f"leaves {SIDE[not us]} the two bishops")
    what = f"trades {PN[pt]}s" if cap == pt else f"gives the {PN[pt]} for the {PN[cap]}"
    return what + chk + (", and " + " and ".join(more[:2]) if more else "")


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


SURE = (king_first, _order, _traps, _guard, _material, _file)      # said also when the text has a vague reason


def _takes(q: dict) -> str:
    """The last resort: the better move takes something."""
    b, m = chess.Board(q["fen"]), chess.Move.from_uci(q["alternatives"][0]["uci"])
    if not b.is_capture(m) or chess.Move.from_uci(q["uci"]).to_square == m.to_square:
        return ""
    return f"takes the {PN[b.piece_type_at(m.to_square) or chess.PAWN]} on {sn(m.to_square)}" + (" with check" if b.gives_check(m) else "")


ALL = SURE + (_square, _takes)
VAGUE = re.compile(r"(was (?:clearly )?better(?: \([^)]*\))?|was (?:a little )?more precise|misses [^\s;,:]+)(?:: |, which )"
                   r"(gains a little space|makes the \w+ active|improves|develops|makes room|the \w+ (?:gets|is on its way|stands better)|brings|gets more room|it covers|restricts|advances|occupies|gains space|offers)[^.;]*")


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


def tidy(t: str) -> str:
    """No empty brackets, no loose 'and' or ';' where another rule has taken words out."""
    t = re.sub(r" ?\(\s*\)", "", t)
    t = re.sub(r"(?: and|,)?\s*;\s*(?=[.;])|(?: and|,)\s*(?=[.;](?:\s|$))", "", t)
    return re.sub(r"\s+([.,;])(?!\.)", r"\1", re.sub(r" {2,}", " ", t)).strip()


def won_back(ps: list, i: int, ms: list) -> None:
    """'misses Qxd2, which wins a knight': that knight had just taken a piece there, so nothing is won."""
    q = ps[i]
    u = ((q.get("alternatives") or [{}])[0].get("uci") or "")[2:4]
    for x in ps[max(0, i - 3):i]:
        b, m = chess.Board(x["fen"]), chess.Move.from_uci(x["uci"])
        if u and x["color"] != q["color"] and x["uci"][2:4] == u and (b.piece_type_at(m.to_square) or 1) > 1 and chess.Board(q["fen"]).piece_at(m.to_square):
            for o in [q] + ms:
                k = "short" if o is q else "text"
                o[k] = re.sub(r"which wins a (?:knight|bishop|rook|queen)(?= *[.;(]|$)", "which wins the piece back", o.get(k) or "", count=1)


def pattern(q: dict) -> str:
    """The name of what goes wrong: mate on the back rank, or two pieces given for a rook."""
    ref = _lines(q)[1]
    if not ref:
        return ""
    b, us = chess.Board(ref[0]["fen"]), q["color"] == "w"
    last = chess.Board(ref[-1]["fen"])
    if last.is_checkmate() and last.turn == us:
        k, m = last.king(us), chess.Move.from_uci(ref[-1]["uci"])
        own = [s for s in chess.SquareSet(chess.BB_KING_ATTACKS[k]) if last.piece_at(s) == chess.Piece(chess.PAWN, us) and rk(s, us) == 2]
        if rk(k, us) == 1 and rk(m.to_square, us) == 1 and last.piece_type_at(m.to_square) in (chess.ROOK, chess.QUEEN) and len(own) >= 2:
            pw = [sn(s) for s in own]
            return f"it allows mate on the back rank ({' '.join(x['san'] for x in ref[1:6])}): the pawns on {', '.join(pw[:-1])} and {pw[-1]} leave the king no way out"
        return ""
    if b.turn == us or len(ref) < 4:
        return ""
    n = lambda x, c, t: len(x.pieces(t, c))                                      # noqa: E731
    a, z = chess.Board(q["fen"]), chess.Board(ref[min(len(ref), 5) - 1]["fen"])
    minor = [n(a, c, 2) + n(a, c, 3) - n(z, c, 2) - n(z, c, 3) for c in (us, not us)]
    rook = [n(a, c, 4) - n(z, c, 4) for c in (us, not us)]
    if minor == [2, 0] and rook == [0, 1] and n(a, us, 5) - n(z, us, 5) == n(a, not us, 5) - n(z, not us, 5):
        p = n(a, not us, 1) - n(z, not us, 1) - (n(a, us, 1) - n(z, us, 1))
        return f"it gives two pieces for a rook{' and a pawn' if p == 1 else f' and {p} pawns' if p > 1 else ''}: while there are many pieces on the board, two minor pieces do more than the rook"
    return ""


def b_k(q: dict, a: dict) -> bool:
    """Both are king moves, and the better one does not stand closer to the centre than the one that was played."""
    b = chess.Board(q["fen"])
    m, z = chess.Move.from_uci(q["uci"]), chess.Move.from_uci(a["uci"])
    cen = lambda s: max(abs(fl(s) - 3.5), abs(chess.square_rank(s) - 3.5))                  # noqa: E731
    return b.piece_type_at(m.from_square) == chess.KING == b.piece_type_at(z.from_square) and cen(z.to_square) >= cen(m.to_square)


def honest(q: dict, ms: list) -> None:
    """What is said about the better move must agree with its evaluation and survive the reply."""
    a = (q.get("alternatives") or [{}])[0]
    best = _lines(q)[0]
    x = _cp(a.get("eval"), q["color"] == "w")
    rv = [z["uci"] for z in _lines(q)[1]]
    net = outcome(q["fen"], rv[:13], q["color"] != "w") if len(rv) > 1 else None
    for o in [q] + ms:
        k = "short" if o is q else "text"
        t = o.get(k) or ""
        if net and net.words() and re.search(r"[Ii]t loses (?:a pawn|two pawns|[a-z]+ pawns' worth of material): [^.;]*(?:\d\.+\S+ takes the (?:queen|rook)|takes the (?:queen|rook))", t):      # the pieces named must be the pieces counted
            t = re.sub(r"([Ii]t loses) [^:]+:", lambda z: f"{z[1]} {net.words()}:", t, count=1)
        z = re.search(r"[Ii]t loses a (knight|bishop)\b[^.;]*takes the (knight|bishop)\b", t)
        if z and z[1] != z[2]:
            t = t.replace(f"loses a {z[1]}", "loses a piece", 1)
        now = _cp(q.get("eval_after"), q["color"] == "w")
        if x is not None and now is not None and x - now < 220 and abs(now) < 300:      # part of it comes back: say no more than it costs
            t = re.sub(r"([Ii]t loses) a (?:piece|knight|bishop)(?= for |:)(?! for)", r"\1 material", t, count=1)
        if "closer to the centre" in t and b_k(q, a):
            t = re.sub(r": (?:the king gets a better square: )?it is closer to the centre, where a king belongs in the endgame", "", t)
        if x is not None and -25 <= x <= 25:
            t = re.sub(r"(misses \S+), which wins (?:back )?[^;.(]+", r"\1, which holds the draw", t)
        if len(best) > 1 and best[0]["uci"] == a.get("uci") and best[1]["uci"][2:4] == a["uci"][2:4]:
            b = chess.Board(q["fen"])
            m = chess.Move.from_uci(a["uci"])
            same = b.is_capture(m) and b.piece_type_at(m.to_square) == b.piece_type_at(m.from_square)
            t = re.sub(r"(" + re.escape(a["san"].rstrip("+")) + r"\+? was (?:clearly )?better(?: \([^)]*\))?): (?:pins|attacks|forks|threatens)[^;.]*", lambda z: z[1] + (f": it trades {PN[b.piece_type_at(m.from_square)]}s" if same else ""), t)
        o[k] = t


def apply(g: dict, views: list) -> None:
    _apply(g, views)
    for i, q in enumerate(g["plies"]):
        if q.get("cls") in BAD:
            honest(q, [m for v in views for m in v["moments"] if m.get("idx") == i])
    for i, q in enumerate(g["plies"]):
        for s_ in (q.get("plan_now") or {}).get("steps") or []:
            t = re.match(r"threatens [RQ][a-h1-8]*([a-h])[1-8]#$", s_.get("why") or "")
            if t:                                              # only when no own man stands on that file
                b = chess.Board(q["fen_after"])
                if any(b.color_at(x) == (q["color"] == "w") for x in range("abcdefgh".index(t[1]), 64, 8) if rk(x, q["color"] == "w") > 1):
                    s_["why"] = f"to put the rook on the {t[1]}-file"
        t = pattern(q) if q.get("cls") in BAD and "missed chance" not in (q.get("short") or "") else ""
        if t:
            better_ = (q.get("alternatives") or [{}])[0].get("san")
            q["short"] = f"{q['san']}{q.get('symbol') or ''}: {t}." + (f" Better: {better_}." if better_ and better_ != q["san"] else "")
            for m in [m for v in views for m in v["moments"] if m.get("idx") == i]:
                if t not in m["text"]:
                    m["text"] = (t[0].upper() + t[1:] + ". " + re.sub(r"^It allows a forced mate[^.]*\. ?", "", m["text"])).strip()
    for i, q in enumerate(g["plies"]):
        _exact(q, g["plies"][i + 1] if i + 1 < len(g["plies"]) else None)
    for i, q in enumerate(g["plies"]):
        if q.get("cls") in BAD:
            won_back(g["plies"], i, [m for v in views for m in v["moments"] if m.get("idx") == i])
    for q in g["plies"]:
        for k in ("short", "why", "idea"):
            if q.get(k):
                q[k] = tidy(q[k])
        for x in q.get("lines", []):
            for m in x["moves"]:
                if m.get("note"):
                    m["note"] = tidy(m["note"])
    for v in views:
        for m in v["moments"]:
            for k in ("text", "critical"):
                if m.get(k):
                    m[k] = tidy(m[k])


def _exact(q: dict, nx: dict | None) -> None:
    """Three claims in the comment on a normal move, tested again on the board: what it wins, a new passed pawn, a check in a plan."""
    us, t = q["color"] == "w", q.get("short") or ""
    b, a = chess.Board(q["fen"]), chess.Board(q["fen_after"])
    m = chess.Move.from_uci(q["uci"])
    z = re.search(r"it wins (?!back)([^;.(]+)", t)
    if z and q.get("cls") not in BAD and nx:
        pv = [x["uci"] for x in ((nx.get("alternatives") or [{}])[0].get("moves") or [])]
        o = outcome(q["fen"], [q["uci"]] + pv, us)
        w = re.sub(r" \([^)]*\)", "", o.words() or "") if o.net >= 1 else ""
        if pv and w != z[1].strip():
            cap = b.piece_type_at(m.to_square)
            new = f"it wins {w}" if w else f"it takes the {chess.piece_name(cap)}" if b.is_capture(m) and cap else ""
            if new:
                t = t.replace(z[0], new + (" " if z[0].endswith(" ") else ""), 1)
    z = re.search(r"(?:, and |; |, | and )?(?:it )?creates a passed pawn(?: on the ([a-h])-file)?", t)
    if z:
        f = [z[1]] if z[1] else list("abcdefgh")
        ok = any("abcdefgh"[chess.square_file(p)] in f and not any(abs(chess.square_file(e) - chess.square_file(p)) <= 1 and (chess.square_rank(e) > chess.square_rank(p)) == us and chess.square_rank(e) != chess.square_rank(p)
                                                                   for e in a.pieces(chess.PAWN, not us)) for p in a.pieces(chess.PAWN, us))
        if not ok:
            t = t.replace(z[0], "", 1)
    q["short"] = re.sub(r":\s*\.$", ".", tidy(t))
    for n, s in enumerate((q.get("plan_now") or {}).get("steps") or []):
        w = s.get("why") or ""
        if "check" in w:
            y = a.copy(stack=False)
            y.push(chess.Move.null()) if not y.is_check() else None
            try:
                hit = n == 0 and y.gives_check(y.parse_san(re.sub(r"^\S* ", "", s["move"]).rstrip("+#")))
            except ValueError:
                hit = False
            if not hit:
                s["why"] = re.sub(r"^gives check and |^check, | with check|, with check", "", w) if re.search(r"gives check and |with check", w) else w


def _apply(g: dict, views: list) -> None:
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
        if q.get("cls") not in BAD and (": " not in sh or re.search(r": (?:it )?(?:trades|takes) the \w+(?: with check)?\.$|: it trades \w+s\.$", sh)):
            t = trade(ps, i)
            if t:
                q["short"] = sh = f"{q['san']}: {t}."
        t = no_castling(q, ps[i + 1] if i + 1 < len(ps) else None)
        if t and "castling" not in sh and "can no longer castle" not in (ps[i - 1].get("short") or "" if i else ""):
            q["short"] = sh = f"{sh.rstrip('.')}{';' if ': ' in sh else ':'} {t}."
        nx = ps[i + 1] if i + 1 < len(ps) else None
        m0, b0 = chess.Move.from_uci(q["uci"]), chess.Board(q["fen"])
        pb = re.search(r"prepares the pawn break ([a-h])[1-8]", sh)
        if pb and b0.piece_type_at(m0.from_square) == chess.PAWN and "abcdefgh".index(pb[1]) == chess.square_file(m0.to_square):
            t = f"gives up the pawn on {q['uci'][2:4]}" if nx and nx["uci"][2:4] == q["uci"][2:4] and not chess.Board(nx["fen"]).attackers(b0.turn, m0.to_square) else ""
            q["short"] = sh = f"{q['san']}: {t}." if t else f"{q['san']}."
        if q.get("cls") not in BAD:
            continue
        t = right_moment(ps, i)
        if t:
            q["short"] = sh = sh.rstrip(".") + f". {t}."
            for m in ms:
                m["text"] = m["text"].rstrip() + f" {t}."
        san = (q.get("alternatives") or [{}])[0].get("san")
        ref = _lines(q)[1]
        t = _trapped(chess.Board(q["fen_after"]), ref[1:]) if len(ref) > 3 else ""
        if t:                                                  # what the answer really does
            for o in [q] + ms:
                k = "short" if o is q else "text"
                o[k] = re.sub(r"([Ii]t allows " + re.escape(ref[1]["san"]) + r")(?:, which [^;.]*| \([^)]*\))?", lambda m: f"{m[1]}, which {t.replace(': it has no safe square left', '')}", o.get(k) or "", count=1)
        n = (ref[1].get("note") or "") if len(ref) > 1 else ""
        if len(ref) > 2 and re.match(r"trades the \w+ for the pawn", n) and ref[2]["uci"][2:4] != ref[1]["uci"][2:4]:      # nobody takes back: then it is no trade
            n = f"wins the pawn on {ref[1]['uci'][2:4]}, because taking back is worse"
        if re.match(r"(?:it )?(?:attacks|pins|forks|wins|threatens|traps|takes back and|gives check and)", n):      # the answer has a point: say it
            for o in [q] + ms:
                k = "short" if o is q else "text"
                o[k] = re.sub(r"([Ii]t allows " + re.escape(ref[1]["san"]) + r"), which (?:develops|makes room|gains|improves|advances|brings|occupies|gets|covers|opens the diagonal)[^;.]*", lambda m: f"{m[1]}, which {n}", o.get(k) or "", count=1)
                if ref[1]["uci"][2:4] == q["uci"][2:4] or "x" in ref[1]["san"]:
                    o[k] = re.sub(r"([Ii])t takes away the pawn guard of [^;]*? use it \([^)]*\)", lambda m: f"{m[1]}t allows {ref[1]['san']}, which {n}", o[k], count=1)
        t = better(q, SURE[:5])
        if t and not t.startswith("at once"):
            for o in [q] + ms:                                 # a vague reason makes place for a concrete one
                k = "short" if o is q else "text"
                o[k] = VAGUE.sub(lambda m: f"{m[1]}, which {t}" if m[1].startswith("misses") and re.match(r"wins|protects|traps", t) else f"{m[1]}: {t}", o.get(k) or "", count=1)
                o[k] = re.sub(r"\b" + re.escape(san) + r" (?:makes the \w+ active|improves the \w+|brings the \w+ [^;.]*); with it", f"{san} {t}; with it", o[k])
                o[k] = re.sub(r"(^\S+: |^)[Ii]n the long run [^;]*; (?=\S+(?: \S+){0,3} was (?:clearly )?better)", r"\1", o[k])
        if q["cls"] != "inaccuracy" and re.match(r"\S+: (?:the pawn move )?" + re.escape((san or "").rstrip("+")) + r"\+? was (?:clearly )?better[^;]*(?:; it costs[^;]*)?$", q.get("short") or ""):
            from .line_notes import critical                   # it says only what was better: also say what the move runs into
            c = critical(q, False, q["short"], most=1)
            told = any(c.split(": ", 1)[-1] in (m.get("critical") or "") for m in ms) if c else True      # the key moment shows it next to the text
            if c and not told and c.split(": ", 1)[-1] not in q["short"] and not re.match(r"\d+\.+" + re.escape(san), c):
                q["short"] = q["short"].rstrip(".") + f"; {c}."
        if not any(OPEN.search(x or "") for x in [q.get("short")] + [m["text"] for m in ms]):
            continue
        other = bool(re.search(r"\bit (?:allows|loses|leaves|gives|takes|weakens|does not)|in the long run", q.get("short") or ""))
        t = better(q, (king_first, _order, _traps, _guard, _file) if other else ALL)
        if not t:
            continue

        def f(x):
            def one(m):
                if (m[2] or m[4]) + (m[3] or m[5] or "") != san:
                    return m[0]
                if t.startswith("at once"):
                    return f"{'misses ' if m[4] else ''}{san} {t}"
                if m[4]:                                       # 'it misses X, which was clearly better'
                    return f"misses {san}, which {t}" if re.match(r"wins|opens|protects|traps", t) else f"misses {san}: {t}"
                return f"{m[1]}{m[6]}: {t}"
            return OPEN.sub(one, x or "", count=1)
        q["short"] = f(q.get("short"))
        for m in ms:
            m["text"] = f(m["text"])


def plain_truth(q: dict, z: str) -> str:
    """The last look at a remark: sentences that sound like a reason and are none."""
    if not z:
        return z
    ref = _lines(q)[1]
    z = re.sub(r"(?:, which|: it) gets more room \([^)]*\)", "", z)
    m = re.search(r"[Ii]t takes away the pawn guard of ([a-h][1-8](?:, [a-h][1-8])*), and the \w+ pieces use it \((\S+)\)", z)
    if m and len(ref) > 1 and m[2] != ref[1]["san"]:
        sq = m[1].split(", ")
        z = z.replace(m[0], f"{m[0][0]}t leaves {' and '.join(sq)} without a pawn that guards {'them' if len(sq) > 1 else 'it'}", 1)
    z = z.replace(", which no pawn protects", "")
    m = re.search(r"it loses the queen([^:.;]*): (\S+) takes the (?!queen)(\w+ on [a-h][1-8])", z)
    ln = next((x for x in q.get("lines") or [] if x["kind"] == "refutation"), None)
    if m and ln:                                               # say how the queen is lost
        x = chess.Board(ln["start"])
        for y in ln["moves"]:
            u = chess.Move.from_uci(y["uci"])
            if u not in x.legal_moves:
                break
            if x.turn != (q["color"] == "w") and x.piece_type_at(u.to_square) == chess.QUEEN:
                z = z.replace(m[0], f"{m[0]}, and a few moves later {x.san(u).rstrip('+#')} takes the queen", 1)
                break
            x.push(u)
    m = re.search(r"\bprepares ([a-h][1-8])\b", z)
    if m and len(ref) > 1 and ref[1]["uci"][2:4] == m[1] and re.fullmatch(r"[a-h][1-8]\+?", ref[1]["san"]):      # it is the other side that wants to play it
        z = z.replace(m[0], f"makes {SIDE['b' if q['color'] == 'w' else 'w']}'s {m[1]} harder", 1)
    return z


def last_look(g: dict, views: list) -> None:
    ps = g["plies"]
    for i, q in enumerate(ps):
        if len(q.get("lines") or []) and q.get("short"):
            q["short"] = plain_truth(q, q["short"])
    for v in views:
        for m in v.get("moments") or []:
            if isinstance(m.get("text"), str) and m.get("idx") is not None and ps[m["idx"]].get("lines"):
                m["text"] = plain_truth(ps[m["idx"]], m["text"])
