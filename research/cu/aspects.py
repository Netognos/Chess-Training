"""What went well and what went badly, per part of the game and per player.

Opening, tactics, plans and pieces, endgame, winning/saving the game, and use of time. Every line quotes the moves it
rests on. A part that did not occur in the game is left out; nothing is praised that was forced or obvious.
"""
from __future__ import annotations

import re

import chess

from .line_notes import _hanging
from .positional import PN

BAD = ("mistake", "blunder")
TACTIC = ("forcing", "tactic", "quiet_threat", "mate", "hanging", "guard", "trap", "recapture", "exchange")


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
    fast, slow = max(2.0, base / 200), base / 20
    late = [q for q in qs if q.get("clk", base) < max(10, base * 0.08)]
    err = [q for q in qs if q.get("cls") in BAD and chess.Board(q["fen"]).fullmove_number > 5]      # the first moves are played by heart
    rushed = [q for q in err if spent.get(q["ply"], 99) <= fast and q.get("clk", 0) > base * 0.2]
    if rushed:
        bad.append(f"played {_names(rushed)} within {fast:.0f} seconds while there was plenty of time left")
    le = [q for q in late if q.get("cls") in BAD]
    if len(le) >= 1 and len(late) >= 4:
        bad.append(f"ran low on time (under {max(10, base * 0.08):.0f} seconds from {_nm(late[0])}) and then went wrong with {_names(le)}")
    longest = max(qs, key=lambda q: spent.get(q["ply"], 0))
    if spent.get(longest["ply"], 0) >= slow:
        t = spent[longest["ply"]]
        if longest.get("cls") in BAD:
            bad.append(f"thought longest over {_nm(longest)} ({t:.0f} seconds), and it was still a mistake")
        elif longest.get("cls") in ("best", "good") and not longest["san"].startswith("O-O") and chess.Board(longest["fen"]).legal_moves.count() > 3:
            good.append(f"took the most time for {_nm(longest)} ({t:.0f} seconds), and found a good move")
    if not rushed and len(err) >= 2 and not le:
        good.append("no serious mistake came from moving too fast")
    return good, bad


def build(g: dict, windows: list) -> dict:
    """{white: [{part, good: [...], bad: [...]}], black: [...]}"""
    plies, out = g["plies"], {}
    for side, c in (("white", "w"), ("black", "b")):
        qs = [q for q in plies if q["color"] == c]
        parts = []

        def add(name, good, bad):
            good, bad = [x for x in good if x], [x for x in bad if x]
            if good or bad:
                parts.append(dict(part=name, good=good[:3], bad=bad[:3]))

        # ---- opening: first 12 moves or the opening phase
        op = [q for q in qs if q.get("phase") == "opening" or chess.Board(q["fen"]).fullmove_number <= 10]
        if op:
            s = (g.get("opening_principles") or {}).get(side) or {}
            good, bad = [], []
            err = [q for q in op if q.get("cls") in BAD]
            if err:
                bad.append(f"went wrong early with {_names(err)}")
            if s.get("castled"):
                good.append(f"got the king to safety with {s['castled']}")
            elif len(qs) >= 15 and not _castled(plies, c) and any(q["cls"] in BAD for q in qs[10:25]) and chess.Board(plies[min(len(plies) - 1, 30)]["fen"]).queens:
                bad.append("the king stayed in the centre while the queens were on the board")
            dv, tr = s.get("developed"), s.get("traded", 0)
            if dv is not None and len(qs) >= 12:
                if dv >= 4:
                    good.append("all minor pieces were in play (or traded) by move 12")
                elif dv <= 2:
                    bad.append(f"only {max(0, dv - tr)} of the {4 - tr} remaining minor pieces were developed by move 12")
            if not err and not bad:
                w = _w(op[-1], c, "eval_after")
                if w >= 57:
                    good.append("came out of the opening with the better position")
                elif w >= 45:
                    good.append("came out of the opening with a sound position")
            add("Opening", good, bad)
        # ---- tactics
        good, bad = [], []
        missed = [q for q in qs if "missed chance" in (q.get("short") or "")]
        cost = [q for q in qs if q.get("cls") in BAD and q not in missed and re.search(r"loses |forced mate|mate in one|wins ", q.get("short") or "")]
        found = [q for q in qs if q.get("symbol") == "!" or _only_good(q)]
        if found:
            good.append(f"found the only good move with {_names(found)}")
        won = [q for q in qs if q.get("cls") in ("best", "good") and re.search(r": (it )?(wins|threatens .*#|gives check and attacks)|missed.*punish", q.get("short") or "") and q not in found]
        if won:
            good.append(f"took the chances that came with {_names(won)}")
        if cost:
            bad.append(f"lost material or allowed a tactic with {_names(cost)}")
        if missed:
            bad.append(f"missed a winning or saving shot at {_names([dict(q, symbol='') for q in missed])}")
        if not cost and not missed and len(qs) >= 15:
            good.append("no tactical mistakes")
        add("Tactics", good, bad)
        # ---- plans
        good, bad = [], []
        for w in windows:
            for p in w[side]:
                (good if p["done"] else bad).append((p["w"], f"{p['what']}, {p['why']}" + (f" ({p['done']})" if p["done"] else f" (around move {chess.Board(plies[p['at']]['fen']).fullmove_number})")))
        g1 = [t for _, t in sorted(good, key=lambda x: -x[0])][:2]
        b1 = [t for _, t in sorted(bad, key=lambda x: -x[0])][:2]
        add("Plans", [f"carried out a good plan: {t}" for t in g1], [f"did not get to: {t}" for t in b1])
        # ---- endgame
        eg = [q for q in qs if q.get("phase") == "endgame"]
        if len(eg) >= 5:
            err = [q for q in eg if q.get("cls") in BAD]
            tech = [t for t in (g.get("coach_view") or {}).get("technique", []) if t["side"].lower() == side and t.get("played")]
            add("Endgame", [f"{t['text']}" for t in tech[:2]] or ([f"played {len(eg)} endgame moves without a real mistake"] if not err else []),
                [f"gave away points with {_names(err)}"] if err else [])
        # ---- winning won positions, saving lost ones
        good, bad = [], []
        res = g.get("result")
        me = {"1-0": "w", "0-1": "b"}.get(res)
        top = [q for q in qs if _w(q, c) >= 85]
        low = [q for q in qs if _w(q, c) <= 15]
        slip = [q for q in top if q.get("cls") in BAD and _w(q, c, "eval_after") < 70]
        if top and me == c and not slip and not any(q["ply"] > top[0]["ply"] for q in low):
            good.append(f"turned the winning position (from {_nm(dict(top[0], symbol=''))}) into a win without letting it slip")
        elif slip:
            bad.append(f"let a winning position slip with {_names(slip)}")
        if low and me != (None if res == "1/2-1/2" else ("b" if c == "w" else "w")) and res in ("1-0", "0-1", "1/2-1/2") and (me == c or res == "1/2-1/2"):
            good.append("kept fighting in a lost position and was rewarded")
        add("Winning and saving", good, bad)
        t_good, t_bad = _time(plies, c, g.get("headers") or {})
        add("Use of time", t_good, t_bad)
        out[side] = parts
    return out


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


def summary(g: dict, view: dict) -> str:
    """The game in a few sentences: how it ended, what decided it, how often the lead changed hands."""
    plies, h = g["plies"], g.get("headers") or {}
    n = {"w": h.get("White") or "White", "b": h.get("Black") or "Black"}
    win = {"1-0": "w", "0-1": "b"}.get(g.get("result"))
    last = chess.Board(plies[-1]["fen"])
    last.push(chess.Move.from_uci(plies[-1]["uci"]))
    end = last.fullmove_number if not last.turn else last.fullmove_number - 1
    flag = (h.get("Termination") or "").lower().startswith("time")
    how = "by checkmate" if last.is_checkmate() else "on time" if flag else "by resignation" if win else ""
    out = [f"{n[win]} ({'White' if win == 'w' else 'Black'}) won in {end} moves{' ' + how if how else ''}." if win else
           f"The game ended in a draw after {end} moves{' by stalemate' if last.is_stalemate() else ''}." if g.get("result") == "1/2-1/2" else f"The game has {end} moves and no result."]
    st = lambda v: 1 if v >= 75 else -1 if v <= 25 else 0
    lead, turns = 0, []
    for q in plies:
        s = st((q.get("eval_after") or {}).get("wp", 50))
        if s and s != lead:
            turns.append((s, q))
            lead = s
    wp_end = (plies[-1].get("eval_after") or {}).get("wp", 50)
    if len(turns) > 1:
        out.append(f"The lead changed hands {len(turns) - 1} time{'s' if len(turns) > 2 else ''}.")
    if turns:
        s, q = turns[-1]
        side = "w" if s > 0 else "b"
        if win and side == win:
            own = q["color"] == side
            out.append(f"{'White' if side == 'w' else 'Black'} took over for good " + (f"with {q['num']}{q['san']}" if own else f"after {_nm(q)}")
                       + (f": {q['short'].split(': ', 1)[1].split('; ')[0].rstrip('.')}" if not own and ": " in (q.get("short") or "") else "") + ".")
        elif win:
            out.append(f"On the board {'White' if side == 'w' else 'Black'} had the better position at the end; the result came from {'the clock' if flag else 'the resignation'}.")
        elif g.get("result") == "1/2-1/2" and st(wp_end):
            out.append(f"{'White' if wp_end > 50 else 'Black'} was still better when it ended.")
    elif len(plies) > 20:
        out.append("Neither side ever had a clear advantage" + (" on the board" if win else "") + ".")
    er = {c: [q for q in plies if q["color"] == c and q.get("cls") in BAD] for c in "wb"}
    if er["w"] or er["b"]:
        k = {c: len(er[c]) for c in "wb"}
        out.append(f"Serious mistakes: White {k['w']}, Black {k['b']}.")
    return " ".join(out)


def apply(g: dict, views: list) -> None:
    """Plans into the story and the move list; the good/bad overview next to the lessons."""
    from . import plan_windows as PW
    plies = g["plies"]
    ws = PW.find(plies)
    g["plan_windows"] = ws
    for w in ws:
        for side in ("white", "black"):
            for p in w[side]:
                k = p.get("done_idx")
                if k is None or plies[k].get("cls") in ("inaccuracy",) + BAD:
                    continue
                q = plies[k]
                sh = q.get("short") or f"{q['san']}."
                if ": " not in sh:
                    q["short"] = f"{q['san']}: {'the pawn' if PN.get(1) and p['what'].startswith('the pawn') else 'the piece'} goes where it belongs, {p['why']}."
    asp = build(g, ws)
    for v in views:
        v["aspects"] = asp
        v["summary"] = summary(g, v)
        v["plans"] = [dict(idx=w["start"], start=_nm(dict(plies[w["start"]], symbol="")), end=_nm(dict(plies[w["end"] - 1], symbol="")),
                           white=PW.text(w, "white"), black=PW.text(w, "black")) for w in ws]
