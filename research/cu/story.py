"""The game told phase by phase: what the position asked of both sides, what they made of it, which moves changed the
evaluation, and how the phase ended. The reasons of the mistakes stand with the key moments and are not repeated here.
"""
from __future__ import annotations

import re

import chess

from .basics import BAD, SIDE

TITLE = {"opening": "Opening", "middlegame": "Middlegame", "endgame": "Endgame"}


def _nm(q: dict, mark: bool = True) -> str:
    return f"{q['num']}{q['san']}{q.get('symbol') or '' if mark else ''}"


def _w(q: dict, key: str = "eval_after", c: str = "w") -> float:
    v = (q.get(key) or {}).get("wp")
    v = 50.0 if v is None else v
    return v if c == "w" else 100 - v


def stand(q: dict) -> str:
    """'White was clearly better' for the position after ply q."""
    e, w = q.get("eval_after") or {}, _w(q)
    if e.get("mate") is not None:
        return f"{'White' if e['mate'] > 0 or (e['mate'] == 0 and q['color'] == 'w') else 'Black'} had a forced mate" if e["mate"] else "it was mate"
    from .coach_view import _band
    if _band(w) == "about equal":
        return "the position was about equal"
    who, x = ("White", w) if w >= 50 else ("Black", 100 - w)
    b = _band(x)
    return f"{who} was {b}"


def verb(q: dict, decisive: bool) -> str:
    """What a mistake did to the game."""
    from .coach_view import _band
    c = q["color"]
    me, other = SIDE[c], SIDE["b" if c == "w" else "w"]
    w0, w1 = _w(q, "eval", c), _w(q, "eval_after", c)
    if decisive:
        return "was the decisive mistake"
    if max(abs(w0 - 50), abs(w1 - 50)) < 14:
        if w1 < 47 and _band(w1) != "about equal":
            if _band(100 - w0) == _band(100 - w1):
                return f"made {me}'s position a little worse"
            return f"gave {other} a {'clear' if _band(100 - w1) == 'clearly better' else 'small'} edge"
        return f"gave away {me}'s {'clear' if _band(w0) == 'clearly better' else 'slight'} edge" if w0 > 53 else "was inaccurate"
    if w1 >= 55:
        return f"let some of {me}'s advantage slip"
    if w0 >= 55 and w1 < 45:
        return f"threw away {me}'s advantage" + (f", and now {other} was better" if w1 < 40 else ": the position was level again")
    if w0 >= 60:
        return f"let {other} back into the game"
    if w0 >= 55:
        return f"gave away {me}'s slight edge"
    if w0 >= 45 and w1 < 45:
        return f"gave {other} the advantage"
    return f"made {me}'s position worse"


def errors(qs: list) -> list:
    """[(first ply, sentence)] for the mistakes of a phase. The ones that turn the game get their own sentence; between two of
    those, the ones that only add to what was going on are told together."""
    out, run = [], {}
    for i, q, dec in qs:
        v, me = verb(q, dec), SIDE[q["color"]]
        t = f"{me} made it worse with {{}}." if v == f"made {me}'s position worse" else f"{me} let some of the advantage slip with {{}}." if v == f"let some of {me}'s advantage slip" else None
        if t is None:
            run = {}
            out.append([i, f"{_nm(q)} {v}.", None])
        elif t in run:
            run[t].append(_nm(q))
        else:
            run[t] = [_nm(q)]
            out.append([i, t, run[t]])
    say = lambda n: " and ".join([", ".join(n[:-1]), n[-1]])
    one = {i: f"{_nm(q)} {verb(q, dec)}." for i, q, dec in qs}
    return [(i, t if not n else one[i] if len(n) == 1 else t.format(say(n))) for i, t, n in out]


def material(plies: list) -> list:
    """[(from ply, to ply, 'White had a pawn more')] for stretches of at least eight plies, exchanges counted when they are over."""
    from .briefing import _more
    from .material import balance
    bal = []
    bs = [chess.Board(q["fen"]) for q in plies]
    last = bs[-1].copy(stack=False)
    last.push(chess.Move.from_uci(plies[-1]["uci"]))
    bs.append(last)
    for k in range(len(plies)):
        nx = plies[k + 1] if k + 1 < len(plies) else None
        going = nx is not None and bs[k + 1].is_capture(chess.Move.from_uci(nx["uci"])) and bal
        bal.append(bal[-1] if going else balance(bs[k + 1], chess.WHITE))
    runs, k = [], 0
    while k < len(bal):
        j = k
        while j + 1 < len(bal) and bal[j + 1] == bal[k]:
            j += 1
        if bal[k] and j - k >= 7:
            if runs and runs[-1][2] == bal[k] and k - runs[-1][1] <= 6:
                runs[-1][1] = j
            else:
                runs.append([k, j, bal[k]])
        k = j + 1
    out = []
    runs = sorted(sorted(runs, key=lambda r: -(r[1] - r[0]) * min(3, abs(r[2])))[:3])
    for a, b, d in runs:
        e = next((k for k in range(a, b + 1) if not (k + 1 < len(plies) and bs[k + 1].is_capture(chess.Move.from_uci(plies[k + 1]["uci"])))), a)
        x, y = _more(bs[e + 1], d > 0), _more(bs[b + 1], d > 0)
        if not x:
            continue
        if x != y:                                             # other pieces at the end than at the start: say what stayed the same
            piece = lambda t: re.sub(r"\b(knight|bishop)", "piece", t)
            x = piece(x) if piece(x) == piece(y) else f"material worth about {['', 'one pawn', 'two pawns', 'three pawns', 'four pawns', 'five pawns', 'six pawns'][min(6, abs(d))]} more"
        w = sum(_w(q) for q in plies[a:b + 1]) / (b - a + 1)
        if not 8 < _w(plies[a], "eval") < 92:
            continue                                           # it was over already
        t = f"{'White' if d > 0 else 'Black'} had {x}"
        if (w < 35) if d > 0 else (w > 65):
            foe = chess.Board(plies[b]["fen"])
            t += f", but {'Black' if d > 0 else 'White'}'s {'attack on the king' if foe.pieces(chess.QUEEN, d < 0) else 'position'} was worth more"
        elif 42 <= w <= 58:
            t += f", and {'Black' if d > 0 else 'White'} had enough play for it"
        out.append((a, b, t))
    return out


def asked(card: dict) -> list:
    """One sentence per side from the briefing: where to play and with which break."""
    out = []
    for sd in ("white", "black"):
        rows = {r["k"]: r["t"].rstrip(".") for r in card["sides"].get(sd) or []}
        t = []
        if rows.get("Where to play"):
            t.append(rows["Where to play"][0].lower() + rows["Where to play"][1:])
        br = rows.get("Key pawn break")
        way = re.match(r"([a-h])(\d)-\1(\d)", br or "") if isinstance(br, str) else None
        if br and not (way and abs(int(way[2]) - int(way[3])) <= 2):
            br = None                                          # a capture that is on the board, or a pawn that still has to walk
        if br and "but not yet" not in br and br.split(":")[0] not in " ".join(t):
            t.append(f"with the break {br.split(':')[0]}")
        if t:
            out.append(f"{sd.capitalize()} had to play {', '.join(t)}.")
        elif rows.get("Wants to play"):
            first = re.match(r"1\. (.*?)(?:; 2\.|$)", rows["Wants to play"])
            if first:
                out.append(f"{sd.capitalize()}'s first task was {first[1]}.")
    return out


def phases(g: dict, view: dict) -> list:
    """[{phase, title, idx, at (ply of the briefing), lines: [...]}] for one level of the coach view."""
    from . import briefing as BR
    plies = g["plies"]
    st = g.get("phase_start") or {}
    mid, end, n = st.get("middlegame"), st.get("endgame"), len(plies)
    if end is not None and end >= n:
        end = None
    if mid is not None and mid >= n:
        mid = None
    cut = [("opening", 0, mid if mid is not None else end if end is not None else n)]
    if mid is not None:
        cut.append(("middlegame", mid, end if end is not None else n))
    if end is not None:
        cut.append(("endgame", end, n))
    cards = {c["phase"]: c for c in g.get("briefing") or []}
    try:
        after = BR.later(g)
    except Exception:    # noqa: BLE001
        after = {}
    seen = set()                                               # what became of a piece is told in one phase only
    for ph in ("middlegame", "endgame"):
        for sd, ts in list(after.get(ph, {}).items()):
            after[ph] = {**after[ph], sd: [t for t in ts if (sd, t) not in seen]}
            seen |= {(sd, t) for t in ts}
    mom = [m for m in view["moments"] if m.get("idx") is not None]
    mat = material(plies)
    out = []
    for ph, a, b in cut:
        if a >= b:
            continue
        ls = []
        if ph == "opening":
            ls += _opening(g, view)
        card = cards.get(ph)
        if card and card.get("sides") and 7 < _w(plies[min(card["ply"], len(plies) - 1)], "eval") < 93:
            ls.append("What the position asked for: " + " ".join(asked(card)))
            got = [f"{sd.capitalize()}: {'; '.join(after[ph][sd][:2])}." for sd in ("white", "black") if after.get(ph, {}).get(sd)]
            if got:
                ls.append("What came of it: " + " ".join(got))
        elif card and "forced mate" in card["stand"]:
            ls.append(card["stand"])
        here = [m for m in mom if a <= m["idx"] < b]
        told = errors([(m["idx"], plies[m["idx"]], m["kind"] == "decisive") for m in here if m["kind"] not in ("good", "drift", "plan") and plies[m["idx"]].get("cls") in BAD])
        told += [(m["idx"], f"{_nm(plies[m['idx']], False)}! was a strong move." if m["kind"] == "good" else re.sub(r"\. Better: .*$", ".", m["text"].strip())) for m in here if m["kind"] in ("good", "drift")]
        ls += [t for _, t in sorted(told)]
        for x, y, t in mat:
            if a <= x < b and (y - x) >= 9:
                ls.append(f"From {_nm(plies[x], False)} on {t}." if y >= n - 2 else f"From {_nm(plies[x], False)} to {_nm(plies[y], False)} {t}.")
        if ph == "endgame":
            tech = [t["text"] for t in view.get("technique") or [] if a <= t.get("idx", 0) < b][:2]
            if tech:
                ls.append("Technique: " + "; ".join(tech) + ".")
        if b < n:
            s = stand(plies[b - 1])
            ls.append(f"At the end of the {ph} {s}.")
        out.append(dict(phase=ph, title=f"{TITLE[ph]}: {_nm(plies[a], False)} to {_nm(plies[b - 1], False)}", idx=a, at=card["ply"] if card else None, lines=ls))
    return out


def _opening(g: dict, view: dict) -> list:
    plies, op, out = g["plies"], g.get("opening") or {}, []
    tu = op.get("theory_until")
    if op.get("name"):
        out.append(f"{op['name']}" + (f" ({op['eco']})" if op.get("eco") else "") + "."
                   + (f" {SIDE[plies[tu]['color']]} started a path of its own with {_nm(plies[tu], False)}: hardly any strong player has had the position after it." if isinstance(tu, int) and 0 < tu < len(plies) else ""))
    if view.get("level") != "beginner":
        t = g.get("opening_principles_text") or []
        if any("broke a golden rule" in x or "had not castled" in x for x in t):
            out.append(" ".join(t))
    return out


def recurring(plies: list) -> str:
    """A better move that kept coming back: one idea to learn to look for."""
    from collections import defaultdict
    rec = defaultdict(list)
    for q in plies:
        if q.get("cls") in ("mistake", "blunder") and q.get("alternatives"):
            rec[(q["color"], q["alternatives"][0]["uci"], q["alternatives"][0]["san"])].append(_nm(q, False))
    k, at = max(rec.items(), key=lambda kv: len(kv[1]), default=(None, []))
    return (f"A recurring idea: {k[2]} was the better move for {SIDE[k[0]]} {len(at)} times (instead of {', '.join(at[:4])})." if len(at) >= 3 else "")


def motif(plies: list) -> str:
    """The trick that came back in this game, missed or allowed, by name: one thing to recognise next time."""
    from .consequence import takes_guard
    got = {"taking a guard away": [], "the fork": [], "the pin": [], "the discovered attack": []}
    for i, q in enumerate(plies):
        if q.get("cls") not in BAD:
            continue
        a = (q.get("alternatives") or [{}])[0]
        ref = next((x for x in q.get("lines", []) if x["kind"] == "refutation"), None)
        t = takes_guard(q["fen"], a["uci"]) if a.get("uci") else ""
        if t:
            got["taking a guard away"].append(f"{q['num']}{a['san']} {t}")
        elif ref and len(ref["moves"]) > 1 and i + 1 < len(plies) and (t := takes_guard(plies[i + 1]["fen"], ref["moves"][1]["uci"])):
            got["taking a guard away"].append(f"{plies[i + 1]['num']}{ref['moves'][1]['san']} {t}")
        for name, w in (("the fork", "forks"), ("the pin", "pins"), ("the discovered attack", "opens a discovered attack")):
            m = re.search(rf"\((\S+) {w} ([^)]*)\)", q.get("short") or "")
            if m:
                who = re.search(r"(?:misses|allows|loses [^:]*:) (\S+?)[,;:. ]", q["short"]) if m[1] == "it" else m
                if who:
                    got[name].append(f"{who[1]} {w} {m[2]} (move {chess.Board(q['fen']).fullmove_number})")
    name, all_ = max(got.items(), key=lambda kv: len(kv[1]))
    seen, ex = set(), []
    for t in all_:                                             # allowed on one move and missed on the next: one trick
        k = re.sub(r" \(move \d+\)$", "", t.split(" ", 1)[1])
        if k not in seen:
            seen.add(k)
            ex.append(t)
    return f"The trick of this game was {name}: {'; '.join(ex[:3])}." if len(ex) >= 2 else ""


def apply(g: dict, views: list) -> None:
    for v in views:
        ps = phases(g, v)
        extra = [x for x in (recurring(g["plies"]),) if x]
        if ps:
            ps[-1]["lines"] += extra
        v["phases"] = ps
        v["story"] = [f"{p['title']}. " + " ".join(p["lines"]) for p in ps]
