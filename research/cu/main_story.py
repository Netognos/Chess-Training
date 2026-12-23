"""One story for the whole game: who was on top when, which mistake turned it and by what pattern, what the winner made of it.
Built from the evaluations, the patterns (cu/patterns) and the material; at most seven sentences, each fact once."""
from __future__ import annotations

import re

import chess

from .basics import BAD, SERIOUS, SIDE
from .story import _nm, _w, material, verb

OTHER = {"w": "b", "b": "w"}


def _leads(plies: list) -> list:
    """[(index of the move, who leads after it: w, b or '')], short flickers left out."""
    lead, out = "", []
    for i, q in enumerate(plies):
        v = _w(q)
        new = "w" if v >= 66 else "b" if v <= 34 else "" if 42 <= v <= 58 else lead
        if new != lead:
            out.append([i, new])
            lead = new
    keep = []
    for n, (i, s) in enumerate(out):
        end = out[n + 1][0] if n + 1 < len(out) else len(plies) + 99
        if end - i < 4:                                        # given back at once
            continue
        if s != (keep[-1][1] if keep else ""):
            keep.append((i, s))
    return keep


def _culprit(plies: list, i: int, to: str, since: int) -> dict | None:
    """The mistake behind a change of the lead: the costliest one of the side that lost by it, just before."""
    who = [OTHER[to]] if to else ["w", "b"]
    c = [q for q in plies[max(since + 1, i - 8):i + 1] if q["color"] in who and q.get("cls") in BAD]
    if not to:
        c = [q for q in c if (_w(q, "eval", q["color"]) > _w(q, "eval_after", q["color"]))]
    return max(c, key=lambda q: float(q.get("loss") or 0), default=None)


PAST = {"loses": "lost", "allows": "allowed", "leaves": "left", "misses": "missed", "goes into": "went into", "walks into": "walked into", "takes away": "took away",
        "gives": "gave", "stops guarding": "stopped guarding"}


def because(q: dict) -> str:
    """Why it went wrong: the pattern with its squares, or else the reason that stands with the move."""
    p = q.get("pattern")
    if p and p["text"] and len(p["text"]) < 135 and not p["text"].startswith("Later"):
        t = p["text"].rstrip(".")
        t = t if re.match(r"[NBRQK][a-h1-8x]|O-O", t) else t[0].lower() + t[1:]
        nm = p["name"][0].lower() + p["name"][1:]
        return f" ({'it missed this: ' if p['how'] == 'missed' else nm + ', '}{t})"
    w = (q.get("short") or "").split(": ", 1)
    w = re.sub(r" \([^)]*\)", "", w[1]).split("; ")[0].split(". ")[0].rstrip(".") if len(w) > 1 else ""
    m = re.match(r"(?:it )?(" + "|".join(PAST) + r") ([^:;,]+?)(?:[:,] .*)?$", w)
    if m and not re.search(r"\bis\b|\bcomes\b", m[2]):
        return f": it {PAST[m[1]]} {m[2]}"
    return ""


def _open(g: dict, turns: list) -> str:
    ps = g.get("phase_start") or {}
    k = min(min([v for v in ps.values() if v] or [20]), len(g["plies"]))
    q = g["plies"][k - 1]
    v, n = _w(q), chess.Board(q["fen"]).fullmove_number
    name = ((g.get("opening") or {}).get("name") or "").split(":")[0]
    if any(i < k for i, _ in turns):
        return f"It began as {'an' if name[0] in 'AEIOU' else 'a'} {name}." if name else ""
    state = "about even" if 42 <= v <= 58 else f"{'a little' if max(v, 100 - v) < 68 else 'clearly'} better for {'White' if v > 50 else 'Black'}"
    early = max((x for x in g["plies"][:k] if x["color"] == ("b" if v > 50 else "w") and x.get("cls") in SERIOUS and _w(x, "eval_after", "w" if v > 50 else "b") > 58), key=lambda x: float(x.get("loss") or 0), default=None) if state != "about even" else None
    if early:
        state += f" because of {_nm(early)}{because(early)}"
        side = "w" if v > 50 else "b"
        back = next((x for x in g["plies"][k:k + 10] if x["color"] == side and x.get("cls") in BAD and _w(x, "eval_after", side) < 58), None)
        if back and not any(i <= g["plies"].index(back) + 1 for i, _ in turns):
            state += f"; {_nm(back)} gave that back"
    return f"After the opening ({name + ', ' if name else ''}{n} move{'s' if n > 1 else ''}) the game was {state}."


def tell(g: dict, view: dict) -> list:
    from .aspects import thread
    plies = g["plies"]
    if len(plies) < 12:
        return []
    win = {"1-0": "w", "0-1": "b"}.get(g.get("result"))
    turns, out, told = _leads(plies), [], set()
    rows, before, since = [], "", -1
    for i, to in turns:
        rows.append((i, before, to, _culprit(plies, i, to, since)))
        before, since = to, i
    for n, (i, was, to, q) in enumerate(rows):                 # not at once visible: the first serious mistake after it that kept it so
        if q is None and to:
            nx = rows[n + 1][0] if n + 1 < len(rows) else len(plies)
            q = next((x for x in plies[i:min(i + 8, nx)] if x["color"] == OTHER[to] and x.get("cls") in SERIOUS), None)
            rows[n] = (i, was, to, q)
    dec = next((plies[m["idx"]] for m in view["moments"] if m["kind"] == "decisive"), None)
    if dec and not any(r[3] is dec for r in rows):             # the key moments name the decisive mistake: the story must name the same
        near = [n for n, r in enumerate(rows) if r[2] and r[2] != dec["color"] and abs(r[0] - plies.index(dec)) <= 8]
        if near:
            i, b, t, _ = rows[near[-1]]
            rows[near[-1]] = (i, b, t, dec)
    out += [x for x in (_open(g, [(min(i, plies.index(q)) if q else i, t) for i, _, t, q in rows]),) if x]
    if len(rows) > 4:
        out.append(f"The lead changed hands {len(rows)} times; these moves mattered most.")
        best = sorted(rows[:-1], key=lambda r: -float((r[3] or {}).get("loss") or 0))[:2] + rows[-1:]
        rows = [r for r in rows if r in best]
    for i, was, to, q in rows:
        if q is None or id(q) in told:
            if to and q is None:
                out.append(f"Step by step {SIDE[to]} took over, clearly from {_nm(plies[i], False)} on.")
            continue
        told.add(id(q))
        t = f"{_nm(q)} {verb(q, q is dec)}"
        out.append(t + because(q) + ".")
    if dec and id(dec) not in told:
        told.add(id(dec))
        out.append(f"{_nm(dec)} was the decisive mistake{because(dec)}.")
    start = rows[-1][0] if rows else 0
    th = re.sub(r"^The thread of the game: ", "", thread(g, win))
    lead = rows[-1][2] if rows else ""
    mat = [t for a, b, t in material(plies) if b > start and b - a >= 9 and lead and t.startswith(SIDE[lead]) and ", " not in t]
    if mat and not re.search(r"passed", th):
        out.append(f"After that {mat[-1]}.")
    if th:
        th = re.sub(r"^(\w+'s passed [a-h]-pawn)\. (\S+) made it a passed pawn, and it", r"\1 became the main character: \2 made it a passed pawn, and it", th)
        out.append(th[0].upper() + th[1:])
    if g.get("result") == "1/2-1/2":
        ln = [x["san"] for x in (g.get("end_line") or {}).get("moves") or []]
        q = plies[-1]
        c = q["color"] if sum("+" in s for s in ln[1::2]) >= 2 else OTHER[q["color"]] if sum("+" in s for s in ln[0::2]) >= 2 else ""
        if c and abs(_w(q) - 50) < 4:
            out.append(f"It ended in a draw because {SIDE[c]}'s checks never stop: perpetual check.")
    miss = [q for q in plies if ("missed chance" in (q.get("short") or "") or _w(q, "eval", q["color"]) >= 72 and _w(q, "eval_after", q["color"]) < 60) and q.get("cls") in SERIOUS and id(q) not in told]
    if miss and win and "missing chances" not in th:
        w = [q for q in miss if q["color"] != win]
        if w:
            won = max(_w(q, "eval", q["color"]) for q in w) >= 72
            gone = [q for q in w if _w(q, "eval", q["color"]) >= (72 if won else 40) and _w(q, "eval_after", q["color"]) < (68 if won else 35)]
            q = max(gone, key=lambda q: q.get("loss") or _w(q, "eval", q["color"]) - _w(q, "eval_after", q["color"]), default=None)
        if w and q:
            out.append(f"{SIDE[q['color']]}'s best chance to {'win' if won else 'save it'} passed with {_nm(q)}{because(q)}.")
    return out


def lessons(g: dict, view: dict) -> None:
    """One lesson per player from the pattern that cost most in this game, before the general ones."""
    for c, key in (("w", "white"), ("b", "black")):
        cost: dict = {}
        for q in g["plies"]:
            p = q.get("pattern")
            if p and q["color"] == c and q.get("cls") in SERIOUS:
                cost.setdefault(p["key"], []).append(q)
        if not cost:
            continue
        from .patterns import NAMES
        k = max(cost, key=lambda k: sum(min(35.0, float(q.get("loss") or 0)) for q in cost[k]))
        qs = cost[k]
        ls = view.setdefault("lessons", {}).setdefault(key, [])
        mine = {q["ply"] for q in qs}
        rest = [x for x in ls if not (set(x.get("moves") or []) & mine) and x.get("cause") != "pattern"]
        view["lessons"][key] = [dict(cause="pattern", rule=NAMES[k][1], moves=[q["ply"] for q in qs],
                                     text=f"{NAMES[k][0]}: {NAMES[k][1][0].lower() + NAMES[k][1][1:]} In this game: {', '.join(_nm(q) for q in qs[:3])}.")] + rest[:0 if view.get("level") == "beginner" else 1]


def main_moments(g: dict, view: dict, most: int = 3) -> None:
    """m["main"] = True for the (at most) three moments that decided the game: the decisive one and the biggest turns, and from
    one sequence of moves only the biggest."""
    ps = g["plies"]
    ms = [m for m in view.get("moments") or [] if m.get("idx") is not None]
    for m in ms:
        m.pop("main", None)
    turn = lambda m: abs(_w(ps[m["idx"]], "eval") - _w(ps[m["idx"]]))                       # noqa: E731
    got = []
    for m in sorted(ms, key=lambda m: (m["kind"] != "decisive", -turn(m))):
        if len(got) < most and (m["kind"] == "decisive" or turn(m) >= 6) and all(abs(m["idx"] - z["idx"]) > 4 for z in got):
            m["main"] = True
            got.append(m)


def apply(g: dict, views: list) -> None:
    for v in views:
        main_moments(g, v)
        for m in v.get("moments") or []:
            m["text"] = re.sub(r"(?<=[a-z?!)]\. )it (?=[a-z])", "It ", m["text"])
        lessons(g, v)
        s = tell(g, v)
        if not s:
            continue
        v["main_story"] = " ".join(s)
        x = v.get("summary") or ""
        end = re.search(r"In the final position .*?\.(?= [A-Z]|$)", x)
        er = re.search(r"Serious mistakes: [^.]*\.", x)
        v["summary"] = re.split(r"(?<=[a-z0-9])\. (?=[A-Z0-9])", x)[0].rstrip(".") + "." + (" " + end[0] if end else "") + (" " + er[0] if er else "")
