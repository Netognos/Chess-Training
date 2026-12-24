"""What went well and what went badly, per part of the game and per player.

Opening, tactics, plans and pieces, endgame, winning/saving the game, and use of time. Every line quotes the moves it
rests on. A part that did not occur in the game is left out; nothing is praised that was forced or obvious.
"""
from __future__ import annotations

import re

import chess

from .basics import BAD, SERIOUS, fl, passed as _passed, rk as _rk, sn
from .line_notes import _hanging
from .positional import PN



def _nm(q: dict) -> str:
    return f"{q['num']}{q['san']}{q.get('symbol') if q.get('symbol') in ('?', '??', '?!') else ''}"


def _names(qs: list, k: int = 3) -> str:
    t = [_nm(q) for q in qs[:k]]
    return ", ".join(t[:-1]) + " and " + t[-1] if len(t) > 1 else "".join(t)


def _w(q: dict, c: str, key: str = "eval") -> float:
    v = (q.get(key) or {}).get("wp", 50.0)
    return v if c == "w" else 100 - v


def _time(plies: list, c: str, h: dict) -> tuple[list, list]:
    m = re.fullmatch(r"(\d+)\+(\d+)", (h or {}).get("TimeControl", "") or "")
    qs = [q for q in plies if q["color"] == c]
    if not m or sum("clk" in q for q in qs) < max(10, len(qs) - 2):
        return [], []
    base, inc = int(m[1]), int(m[2])
    left, spent = float(base), {}
    for q in qs:
        if "clk" not in q:
            continue
        spent[q["ply"]] = max(0.0, left - q["clk"] + inc)
        left = q["clk"]
    good, bad = [], []
    slow = base / 20
    avg = sum(spent.values()) / max(1, len(spent))
    fast = max(2.0, min(base / 60, avg * 0.5))
    late = [q for q in qs if q.get("clk", base) < max(10, base * 0.08)]
    err = [q for q in qs if (q.get("cls") in SERIOUS or q.get("slip")) and _w(q, c) > 8 and _w(q, c, "eval_after") < 92]     # not when all was decided
    big = sorted(((spent.get(q["ply"], 0), q) for q in qs), key=lambda x: -x[0])[:2]
    lost_on_time = "time" in (h.get("Termination") or "").lower() and h.get("Result") == ("0-1" if c == "w" else "1-0")
    if lost_on_time:
        w = _w(plies[-1], c, "eval_after")
        st = "a winning" if w >= 80 else "a better" if w >= 60 else "a level" if w >= 40 else "a worse" if w >= 15 else "a lost"
        bad.append(f"lost on time in {st} position; most of it went on {_nm(big[0][1])} ({big[0][0]:.0f} s) and {_nm(big[1][1])} ({big[1][0]:.0f} s)")
    rushed = sorted([q for q in err if spent.get(q["ply"], 99) <= fast and q.get("clk", 0) > base * 0.15], key=lambda q: -float(q.get("loss") or 0))
    used = sum(spent.values())
    if len(err) >= 3 and base >= 180 and used < 0.45 * (base + inc * len(qs)) and not rushed:
        bad.append(f"used only {used / 60:.0f} of about {(base + inc * len(qs)) / 60:.0f} minutes and made {len(err)} serious mistakes: there was time to check")
    for q in err:
        had = q.get("clk", 0) + spent.get(q["ply"], 0) - inc
        if had > 0 and spent.get(q["ply"], 0) > 0.6 * had and had < base * 0.4 and spent[q["ply"]] >= 10:
            bad.append(f"spent {spent[q['ply']]:.0f} of the last {had:.0f} seconds on {_nm(q)}")
            break
    if rushed:
        bad.append("played " + " and ".join(f"{_nm(q)} in {max(1, spent[q['ply']]):.0f} second{'s' if spent[q['ply']] >= 1.5 else ''}" for q in rushed[:2]) + " with time left to think" + (f" (only {used / 60:.0f} of {base / 60:.0f} minutes were used in the whole game)" if base >= 180 and used < 0.5 * base else ""))
    le = [q for q in late if q.get("cls") in SERIOUS]
    if le and len(late) >= 4 and not lost_on_time:
        bad.append(f"ran low on time (under {max(10, base * 0.08):.0f} seconds from {_nm(late[0])}) and then went wrong with {_names(le)}")
    t, longest = big[0]
    if t >= slow and not lost_on_time:
        if longest.get("cls") in SERIOUS:
            bad.append(f"thought longest over {_nm(longest)} ({t:.0f} seconds), and it was still a mistake")
        elif _only_good(longest):
            good.append(f"took the most time for {_nm(longest)} ({t:.0f} seconds), and found the only good move")
    return good, bad


def build(g: dict, windows: list) -> dict:
    """{white: [{part, good: [...], bad: [...]}], black: [...]}"""
    plies, out = g["plies"], {}
    from .briefing import later
    try:
        came = later(g)
    except Exception:    # noqa: BLE001
        came = {}
    for side, c in (("white", "w"), ("black", "b")):
        qs = [q for q in plies if q["color"] == c]
        parts = []

        def add(name, good, bad):
            good, bad = [x for x in good if x], [x for x in bad if x]
            if good or bad:
                parts.append(dict(part=name, good=good[:3], bad=bad[:3]))

        # ---- opening
        op = [q for q in qs if q.get("phase") == "opening"]
        if op and chess.Board(plies[0]["fen"]).board_fen() == chess.STARTING_BOARD_FEN:
            s = (g.get("opening_principles") or {}).get(side) or {}
            good, bad = [], []
            err = sorted([q for q in op if q.get("cls") in SERIOUS], key=lambda q: -float(q.get("loss") or 0))
            if err:
                bad.append(f"went wrong early with {_names(err)}")
            k_ = next((q for q in qs if q["san"].startswith("O-O")), None)
            if s.get("castled") and not (k_ and k_.get("cls") in (*SERIOUS, "inaccuracy")):
                good.append(f"got the king to safety with {s['castled']}")
            elif s.get("castled"):
                pass                                           # the mistake is named above
            elif len(qs) >= 15 and g.get("result") != ("1-0" if c == "w" else "0-1") and not _castled(plies, c) and any(q["cls"] in SERIOUS for q in qs[10:25]) and chess.Board(plies[min(len(plies) - 1, 30)]["fen"]).queens:
                bad.append("the king stayed in the centre while the queens were on the board")
            dv, tr = s.get("developed"), s.get("traded", 0)
            if dv is not None and len(qs) >= 12:
                if dv <= 2:
                    bad.append(f"{f'only {dv - tr}' if dv > tr else 'neither' if tr == 2 else 'none'} of the {4 - tr} {'remaining ' if tr else ''}minor pieces {'was' if dv - tr == 1 or tr == 2 else 'were'} developed when the opening ended")
            fb = next((q for q in qs if q.get("cls") in SERIOUS), None)
            n1 = chess.Board(fb["fen"]).fullmove_number if fb else 0
            if n1 >= 10 and not err:
                good.append(f"no real mistake until move {n1}")
            if not err and not bad:
                w = _w(op[-1], c, "eval_after")
                if w >= 57:
                    good.append("came out of the opening with the better position")
                elif w >= 45:
                    good.append("came out of the opening with a sound position")
            add("Opening", good, bad)
        # ---- tactics
        good, bad = [], []
        missed = [q for q in qs if "missed chance" in (q.get("short") or "") and _w(q, c) >= 40]      # it would have changed something
        cost = [q for q in qs if q.get("slip") and re.search(r"to be taken|allows (a forced )?mate", q["short"]) or q.get("cls") in SERIOUS and q not in missed and re.search(r"loses |forced mate|mate in one|wins |trapped", q.get("short") or "")]
        missed += [q for q in qs if q.get("slip") and "there was a forced mate" in q["short"]]
        cost.sort(key=lambda q: -float(q.get("loss") or 0) - 5 * bool(q.get("slip")))
        missed.sort(key=lambda q: -float(q.get("loss") or 0))
        found = [q for q in qs if q.get("symbol") == "!" or _only_good(q)]
        if found:
            good.append(f"found the only good move with {_names(found)}")
        won = [q for q in qs if q.get("cls") in ("best", "good") and re.search(r": (it )?(wins|threatens .*#|gives check and attacks)|missed.*punish", q.get("short") or "") and q not in found]
        if won:
            good.append(f"took the chances that came with {_names(won)}")
        mated = [q for q in cost if re.search(r"\bmate\b|checkmate", q.get("short") or "")]
        if mated:
            bad.append(f"allowed a forced mate with {_names(mated)}")
        if [q for q in cost if q not in mated]:
            bad.append(f"lost material or allowed a tactic with {_names([q for q in cost if q not in mated])}")
        if missed:
            bad.append(f"missed a winning or saving shot at {_names([dict(q, symbol='') for q in missed])}")
        if not cost and not missed and len(qs) >= 15 and not any(q.get("cls") in SERIOUS for q in qs):
            good.append("no tactical mistakes")
        add("Tactics", good, bad)
        # ---- plans
        good, bad = [], []
        for w in windows:
            for p in w[side]:
                (good if p["done"] else bad).append((p["w"], f"{p['what']}, {p['why']}" + (f" ({p['done']})" if p["done"] else f" (around move {chess.Board(plies[p['at']]['fen']).fullmove_number})")))
        g1 = [t for _, t in sorted(good, key=lambda x: -x[0])][:1]
        b1 = [t for _, t in sorted(bad, key=lambda x: -x[0])][:1]
        done = [x for ph in ("middlegame", "endgame") for x in (came.get(ph) or {}).get(side, [])]
        add("Plans", [x for x in done if re.search(r"^the break .* came with [^,]*$|got better", x)][:1] + [f"carried out a good plan: {t}" for t in g1],
            [x for x in done if re.search(r"never came|never moved|bad moment", x)][:1] + [f"did not get to: {t}" for t in b1])
        # ---- endgame
        eg = [q for q in qs if q.get("phase") == "endgame"]
        if len(eg) >= 5:
            err = sorted([q for q in eg if q.get("cls") in SERIOUS or q.get("slip")], key=lambda q: -float(q.get("loss") or 0))
            tech = [t for t in (g.get("coach_view") or {}).get("technique", []) if t["side"].lower() == side and t.get("played")]
            add("Endgame", [f"{t['text']}" for t in tech[:2]] or ([f"played {len(eg)} endgame moves without a real mistake"] if not err and any(15 < _w(q, c) < 90 for q in eg[2:]) else []),
                [f"gave away points with {_names(rest)}"] if (rest := [q for q in err if q not in cost and q not in missed]) else [])
        # ---- winning won positions, saving lost ones
        good, bad = [], []
        res = g.get("result")
        me = {"1-0": "w", "0-1": "b"}.get(res)
        top = [q for q in qs if _w(q, c) >= 85]
        low = [q for q in qs if _w(q, c) <= 15]
        slip = sorted([q for q in top if q.get("cls") in SERIOUS and _w(q, c, "eval_after") < 70], key=lambda q: -float(q.get("loss") or 0))
        if top and me == c and not slip and not any(q["ply"] > top[0]["ply"] for q in low) and len(qs) - qs.index(_stable(qs, c) or top[0]) >= 8:
            good.append(f"turned the winning position (from {_nm(dict(_stable(qs, c) or top[0], symbol=''))}) into a win without letting it slip")
        elif slip:
            bad.append(f"let a winning position slip with {_names(slip)}")
        mate = [q for q in qs if q.get("slip") and "there was a forced mate" in (q.get("short") or "")]
        if mate:
            bad.append(f"missed a short mate with {_names([dict(q, symbol='') for q in mate[:3]])}")
        flag = "time" in ((g.get("headers") or {}).get("Termination") or "").lower()
        if low and not flag and (me == c or res == "1/2-1/2"):
            good.append(f"kept fighting in a lost position (from {_nm(dict(low[0], symbol=''))}) and was rewarded")
        # the winner's lesson: the biggest faster win that was passed by
        best = None
        for q in top:
            a = (q.get("alternatives") or [None])[0]
            if not a or a["san"] == q["san"] or q in slip or q.get("slip"):
                continue
            s_ = 1 if c == "w" else -1
            x, y = a["eval"].get("cp"), (q.get("eval_after") or {}).get("cp")
            gain = (x - y) * s_ if x is not None and y is not None else 0
            if gain >= 250 and (best is None or gain > best[0]):
                best = (gain, q, a["san"])
        if best and not slip:
            bad.append(f"the win could come faster: {best[1]['num']}{best[2]} instead of {best[1]['san']}")
        add("Winning and saving", good, bad)
        t_good, t_bad = _time(plies, c, g.get("headers") or {})
        add("Use of time", t_good, t_bad)
        out[side] = parts
    return out


def _pawn_hunt(plies: list, c: str) -> str:
    """The loser won pawns on one wing and lost his king on the other: material against attack, told with the moves."""
    from .material import balance
    me = c == "w"
    ks = [i for i, q in enumerate(plies) if q["color"] == c and q.get("cls") in ("mistake", "blunder") and float(q.get("loss") or 0) >= 15 and _w(q, c, "eval_after") < 30]
    if not ks:
        return ""
    i = ks[-1] if _w(plies[ks[-1]], c) >= 35 else max(ks, key=lambda k: float(plies[k]["loss"]))
    b = chess.Board(plies[i]["fen"])
    k = b.king(me)
    if balance(b, me) < 1 or not b.pieces(chess.QUEEN, not me) or chess.square_file(k) in (3, 4):
        return ""
    ref = next((x for x in plies[i].get("lines", []) if x["kind"] == "refutation"), None)
    if not ref or not any(m["san"][-1] in "+#" for m in ref["moves"][1:8:2]) and not re.search(r"\bmate\b", plies[i].get("short") or ""):
        return ""
    far = []
    for q in plies[max(0, i - 26):i + 1]:
        x, m = chess.Board(q["fen"]), chess.Move.from_uci(q["uci"])
        if q["color"] == c and x.is_capture(m) and x.piece_type_at(m.to_square) == chess.PAWN and x.piece_type_at(m.from_square) != chess.PAWN \
                and abs(chess.square_file(m.to_square) - chess.square_file(k)) >= 4:
            far.append(_nm(dict(q, symbol="")))
    near = [s for s, p in b.piece_map().items() if p.color == me and p.piece_type not in (chess.PAWN, chess.KING) and chess.square_distance(s, k) <= 2]
    foe = {s for t in chess.SQUARES if chess.square_distance(t, k) <= 2 for s in b.attackers(not me, t) if b.piece_type_at(s) not in (chess.PAWN, chess.KING)}
    away = [s for s in b.pieces(chess.QUEEN, me) if chess.square_distance(s, k) >= 4]
    if len(far) < 2 or not away or len(foe) < 2 or len(near) > len(foe):
        return ""
    side, other = ("White", "Black") if me else ("Black", "White")
    who = [f"the {chess.piece_name(t)}" for t in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT) if any(b.piece_type_at(s) == t for s in foe)]
    return (f"{side} took pawns on the other wing ({', '.join(far[-3:])}) and was ahead, but the queen on {chess.square_name(away[0])} was then far from the king, "
            f"which {other} attacked with {' and '.join([', '.join(who[:-1]), who[-1]] if len(who) > 1 else who)} (move {b.fullmove_number})")


def _stable(qs: list, c: str) -> dict | None:
    """The first move from which this side stayed winning."""
    k = len(qs)
    while k and _w(qs[k - 1], c, "eval_after") >= 72:
        k -= 1
    return qs[k] if k < len(qs) else None


def _castled(plies: list, c: str) -> bool:
    return any(q["san"].startswith("O-O") for q in plies if q["color"] == c)


def _only_good(q: dict) -> bool:
    """The move played was best, the next one clearly worse, and it was no plain recapture or forced move."""
    al = q.get("alternatives") or []
    if q.get("cls") != "best" or len(al) < 2 or al[0].get("san") != q["san"]:
        return False
    b = chess.Board(q["fen"])
    m = chess.Move.from_uci(q["uci"])
    if b.legal_moves.count() < 4 or b.is_check() or b.is_capture(m):
        return False
    c = q["color"]
    e = lambda a: a["eval"]["wp"] if c == "w" else 100 - a["eval"]["wp"]
    if e(al[0]) - e(al[1]) < 15 or not 15 < e(al[0]) < 97:
        return False
    return not any(s == m.from_square and v >= 3 for s, v in _hanging(b, b.turn).items())       # moving an attacked piece is no find


def _runner(plies: list, win: str) -> str:
    """The passed pawn that decided the game: where it came from and how far it got."""
    us = win == "w"
    last = chess.Board(plies[-1]["fen_after"])
    qk = next((i for i, q in enumerate(plies) if q["color"] == win and "=" in q["san"]), None)
    if qk is not None:
        s, end = chess.parse_square(plies[qk]["uci"][:2]), f"became a queen with {_nm(dict(plies[qk], symbol=''))}"
    else:
        far = [p for p in last.pieces(chess.PAWN, us) if _passed(last, p, us) and _rk(p, us) >= 6]
        if not far:
            return ""
        s, qk, end = max(far, key=lambda p: _rk(p, us)), len(plies), ""
        end = f"stood on {sn(s)} at the end"
    born = None
    for i in range(qk - 1, -1, -1):                            # back to the move that made it a passed pawn
        b, m, after = chess.Board(plies[i]["fen"]), chess.Move.from_uci(plies[i]["uci"]), s
        if m.to_square == s and b.turn == us:
            s = m.from_square
        if b.piece_type_at(s) != chess.PAWN or not _passed(b, s, us):
            born = i
            break
    if born is None or qk - born < 12:
        return ""
    f = chess.FILE_NAMES[fl(after)]
    return f"The thread of the game: {'White' if us else 'Black'}'s passed {f}-pawn. {_nm(dict(plies[born], symbol=''))} made it a passed pawn, and it {end}."


def thread(g: dict, win: str | None) -> str:
    """The theme that ran through the game, from counted facts: what the mistakes had in common, or what the winner used."""
    plies = g["plies"]
    side = {"w": "White", "b": "Black"}
    run = _runner(plies, win) if win else ""
    if run:
        return run
    best = (0.0, "")
    # the loser never castled and the winner's checks decided the game
    lose = {"w": "b", "b": "w"}.get(win or "")
    if lose and len(plies) >= 30 and not _castled(plies, lose):
        tail = [q for q in plies[-18:] if q["color"] == win]
        chk = [q for q in tail if q["san"][-1] in "+#"]
        tail = [q for q in tail if chk and q["ply"] >= chk[0]["ply"]]
        err = [q for q in plies if q["color"] == lose and q.get("cls") in BAD and q.get("phase") != "opening"]
        if len(chk) >= 4 and chess.Board(tail[0]["fen"]).queens and err:
            n = sum(q["san"].startswith("K") and chess.Board(q["fen"]).is_check() for q in plies if q["color"] == lose and q["ply"] >= chk[0]["ply"])
            return (f"The thread of the game: {side[lose]}'s king never castled. From {_nm(dict(chk[0], symbol=''))} on, "
                    + (f"every move by {side[win]} was a check" if len(chk) == len(tail) else f"{len(chk)} of {side[win]}'s {len(tail)} moves were checks") + f", and the king had to move {n} times.")
    hunt = _pawn_hunt(plies, lose) if lose else ""
    if hunt:
        return f"The thread of the game: {hunt}."
    for c in "wb":
        err = [q for q in plies if q["color"] == c and (q.get("cls") in SERIOUS or q.get("slip"))]
        if len(err) < 2:
            continue
        rep = []
        for q in err:
            ln = next((x for x in q.get("lines", []) if x["kind"] == "refutation"), None)
            rep.append((q, ln["moves"][1] if ln and len(ln["moves"]) > 1 else {}))
        sets = [
            ([q for q, r in rep if not re.search(r"simply be taken|it leaves|it takes|it loses", q.get("short") or "") and chess.Board(q["fen"]).queens and "+" in r.get("san", "") and float(q.get("loss") or 0) >= 15 or "#" in r.get("san", "") or re.search(r"allows (a forced )?mate|walks into mate", q.get("short") or "")],
             f"{side[c]}'s king was the problem: {{}} all ran into checks or mate"),
            ([q for q, r in rep if re.match(r"(wins|attacks|takes|traps) (the|a) (knight|bishop|rook|queen)", r.get("note", "")) and "#" not in r.get("san", "") and re.search(r"loses |traps ", q.get("short") or "")],
             f"loose pieces were {side[c]}'s problem: after {{}} something could be taken or attacked at once"),
            ([q for q in err if "missed chance" in (q.get("short") or "")], f"{side[c]} kept missing chances: {{}}"),
        ]
        for qs, t in sets:
            qs = sorted(qs, key=lambda q: -float(q.get("loss") or 0))[:3]
            sc = sum(min(30.0, float(q.get("loss") or 0) or 5) for q in qs) * (1.0 if not win else 1.3 if c != win else 0.6)
            if len(qs) >= 2 and sc > best[0]:
                best = (sc, t.format(_names(sorted(qs, key=lambda q: q["ply"]))))
    if best[1] and len(re.findall(r" and |, ", best[1])) == 1:
        best = (best[0], best[1].replace(" all ran", " both ran"))
    ev = [e for e in (g.get("plans") or []) if win and e["side"] == (win == "w") and e["kind"] in ("file", "passer", "king")]
    use = f"{ev[-1]['text']}" if ev else ""
    out = []
    if best[1]:
        out.append("The thread of the game: " + best[1] + ".")
    if use:
        out.append(use + ".")
    return " ".join(out)


def _strategy(g: dict, win: str | None) -> list:
    """What became of the big lines of the middlegame, for the loser (both sides after a draw): one sentence."""
    from .briefing import later
    try:
        got = later(g).get("middlegame") or {}
    except Exception:    # noqa: BLE001
        return []
    out = []
    for c, sd in (("w", "white"), ("b", "black")):
        if c == win:
            continue
        xs = [x for x in got.get(sd) or [] if re.search(r"never came|never moved|without getting better|bad moment", x)][:2]
        if xs:
            out.append(f"{sd.capitalize()}'s plan in the middlegame did not work out: {' and '.join(xs)}.")
    return out[:1]


def summary(g: dict, dec: int | None = None) -> str:
    """The game in a few sentences: how it ended, what decided it (ply dec, the same as in the key moments), how often the lead changed hands."""
    plies, h = g["plies"], g.get("headers") or {}
    n = {"w": h.get("White") or "White", "b": h.get("Black") or "Black"}
    win = {"1-0": "w", "0-1": "b"}.get(g.get("result"))
    last = chess.Board(plies[-1]["fen"])
    last.push(chess.Move.from_uci(plies[-1]["uci"]))
    end = last.fullmove_number if not last.turn else last.fullmove_number - 1
    flag = (h.get("Termination") or "").lower().startswith("time")
    how = "by checkmate" if last.is_checkmate() else "on time" if flag else "by resignation" if win else ""
    out = [f"{n[win]} ({'White' if win == 'w' else 'Black'}) won in {end} moves{' ' + how if how else ''}." if win else
           f"The game ended in a draw after {end} moves{' by stalemate' if last.is_stalemate() else ''}." if g.get("result") == "1/2-1/2" else f"The game has {end} move{'s' if end != 1 else ''} and no result."]
    st = lambda v: 1 if v >= 75 else -1 if v <= 25 else 0
    val = [(q.get("eval_after") or {}).get("wp", 50) for q in plies]
    lead, turns = 0, []
    for q, v in zip(plies, val):
        if st(v) and st(v) != lead:
            turns.append((st(v), q))
            lead = st(v)
    if len(turns) > 1:
        out.append(f"The winning side changed {['', 'once', 'twice', 'three times', 'four times', 'five times', 'six times'][min(6, len(turns) - 1)]}.")
    fin = val[-1]
    if win and (fin >= 70 if win == "w" else fin <= 30):
        # the last time it was still a game: what came next decided it
        mine = [v if win == "w" else 100 - v for v in val]
        k = max((i for i, v in enumerate(mine[:-1]) if v < 60), default=-1) + 1
        while k < len(plies) - 1 and mine[k] < 70:
            k += 1
        # the opponent's biggest slip on the way from level to winning
        cand = [dec] if dec is not None else [i for i in range(max((i for i in range(k + 1) if mine[i] <= 55), default=max(0, k - 5)), k + 1) if plies[i]["color"] != win and plies[i].get("cls") in SERIOUS]
        if cand:
            q = plies[max(cand, key=lambda i: float(plies[i].get("loss") or 0))]
            w = (q.get("short") or "").split(": ", 1)
            w = re.sub(r" \([^)]*\)", "", w[1]).split("; ")[0].split(". Better")[0].rstrip(".") if len(w) > 1 else ""
            u = re.search(r"and (White|Black) is ((?:a|two|three) \w+(?: \w+)? ahead)", w)
            if u:
                w = f"it leaves {u[1]} {u[2]}"
            r = re.match(r"(?:it )?(loses|allows|leaves|misses|goes into|walks into|takes away|does not take back) ?([^:;,]*?)(?:[:,] .*)?$", w)
            past = {"loses": "lost", "allows": "allowed", "leaves": "left", "misses": "missed", "goes into": "went into", "walks into": "walked into", "takes away": "took away", "does not take back": "did not take back"}
            a = (q.get("alternatives") or [None])[0]
            out.append(f"It was decided by {_nm(q)}" + (f", which {past[r[1]]} {r[2]}" if r else f": {w}" if w and "better" not in w and "stays" not in w else "") + "." + (f" {a['san']} was the move." if a and a["san"] not in w else ""))
        elif k < len(plies):
            out.append(f"{'White' if win == 'w' else 'Black'} was on top from {_nm(dict(plies[k], symbol=''))} on and never let go.")
    elif win:
        out.append(f"On the board {'the position was level' if 40 < fin < 60 else ('White' if fin > 50 else 'Black') + ' was better'} at the end; {'the clock decided' if flag else 'the resignation decided'}.")
    elif g.get("result") == "1/2-1/2" and st(fin):
        out.append(f"{'White' if fin > 50 else 'Black'} was still better when it ended.")
    elif not turns and len(plies) > 20 and all(33 < v < 67 for v in val):
        out.append("Neither side ever had a clear advantage.")
    ln = g.get("end_line")
    if win and ln and not last.is_checkmate() and not flag:
        from .line_notes import annotate, summary as notes_of
        annotate(ln, took=chess.parse_square(plies[-1]["uci"][2:4]) if "x" in plies[-1]["san"] else None)
        x = notes_of(ln, 0, 1, 6)
        if x and re.search(r"wins (the|a) (knight|bishop|rook|queen)|mate|traps|promotes", x):
            first = ln["moves"][0]
            b0 = chess.Board(ln["start"])
            lead = f"{b0.fullmove_number}{'.' if b0.turn else '...'}{first['san']}"
            mt = re.match(r"(\S+#) mate$", x)
            out.append(f"In the final position it is mate in one ({lead})." if first["san"].endswith("#") else
                       f"In the final position there is no defence against mate (after {lead}, for example, {mt[1]} follows)." if mt and mt[1] != lead else f"In the final position {x}" + (f" after {lead}" if not x.startswith(lead) else "") + ".")
    th = thread(g, win)
    if th:
        out.append(th)
    from .story import motif
    out += [x for x in (motif(plies),) if x]
    if not any(x.startswith("It was decided by") for x in out):
        out += _strategy(g, win)
    er = {c: [q for q in plies if q["color"] == c and q.get("cls") in SERIOUS] for c in "wb"}
    if er["w"] or er["b"]:
        k = {c: len(er[c]) for c in "wb"}
        out.append(f"Serious mistakes: White {k['w']}, Black {k['b']}.")
    return " ".join(out)


def _own_lessons(g: dict, v: dict) -> None:
    """The theme of the game and the use of time are lessons too, and they come first."""
    ls = v.setdefault("lessons", {})
    m = re.search(r"(White|Black)'s king never castled", v["summary"])
    if m:
        side = m[1].lower()
        c = side[0]
        err = [q for q in g["plies"] if q["color"] == c and q.get("cls") in SERIOUS and q.get("phase") != "opening"]
        # the last moment when castling was possible and sound
        ok = []
        for q in g["plies"]:
            if q["color"] != c:
                continue
            al = q.get("alternatives") or []
            o = next((a for a in al if a["san"].startswith("O-O")), None)
            d = (g.get("castle_tests") or {}).get(str(g["plies"].index(q)))
            if _w(q, c) >= 30 and ((o and abs(al[0]["eval"]["wp"] - o["eval"]["wp"]) <= 5) or (d is not None and d <= 5)):      # not when all was lost already
                ok.append(q)
        err = [q for q in err if any(q is z for z in ok)] or ([ok[-1]] if ok else [])
        t = "Castle before you start anything in the centre: open lines are dangerous for the king that is still there."
        ls.setdefault(side, []).insert(0, dict(cause="king_centre", rule=t, moves=[q["ply"] for q in err[:1]],
                                               text=t + (f" In this game castling was still good at move {chess.Board(err[-1]['fen']).fullmove_number}, instead of {_nm(err[-1])}." if err else "")))
    for side in ("white", "black"):
        r = next((x for p in v["aspects"][side] if p["part"] == "Use of time" for x in p["bad"] if x.startswith(("played ", "used only"))), None)
        if r:
            t = "Before every move, take ten seconds to look at the opponent's checks and captures."
            ls.setdefault(side, []).insert(1, dict(cause="time", rule=t, moves=[], text=f"{t} The clock left you that time (see Use of time)."))
        ls[side] = ls.get(side, [])[:4]


def apply(g: dict, views: list) -> None:
    """Plans into the story and the move list; the good/bad overview next to the lessons."""
    from . import plan_windows as PW
    plies = g["plies"]
    ws = PW.find(plies, g.get("plan_tests"))
    for w in ws:
        for side in ("white", "black"):
            for p in w[side]:
                k = p.get("done_idx")
                if k is None or plies[k].get("cls") in BAD:
                    continue
                q = plies[k]
                sh = q.get("short") or f"{q['san']}."
                if ": " not in sh:
                    q["short"] = f"{q['san']}: {'the pawn' if PN.get(1) and p['what'].startswith('the pawn') else 'the piece'} goes where it belongs, {p['why']}."
    asp = build(g, ws)
    for v in views:
        v["aspects"] = asp
        v["summary"] = summary(g, next((m["idx"] for m in v["moments"] if m["kind"] == "decisive"), None))
        _own_lessons(g, v)
