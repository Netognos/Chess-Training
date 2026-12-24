"""The first page of a review, told by a teacher: the story with cause and effect, the three moments in three steps (what goes
wrong, how it is used, what the better move solves), one aim per side, and one habit per player tied to his costliest mistake.
Nothing is searched here: every step is a line that the engine gave or that was played, described by cu/line_notes.
docs/what-a-70-looks-like.md shows the level that this module is written for."""
from __future__ import annotations

import re

import chess

from . import line_notes as LN
from .basics import BAD, SERIOUS, SIDE, VAL
from .story import _nm, _w

PN = {1: "pawn", 2: "knight", 3: "bishop", 4: "rook", 5: "queen", 6: "king"}
OTHER = {"w": "b", "b": "w"}
DULL = re.compile(r"^(?:takes back|castles|brings the \w+ to safety|trades (?:pawns|queens|rooks|bishops|knights)|gives check|takes the pawn|covers the [^;]*|defends the [^;]*|gets out of check)$")
POOR = re.compile(r"^(?:it )?allows \S+?,? (?:and \w+ is then|; )|was (?:clearly |a little more )?(?:better|precise)|^(?:it )?allows [^:;,(]*$|more follows|^after it ")


# ------------------------------------------------------------------ lines in words
def _num(b: chess.Board) -> str:
    return f"{b.fullmove_number}{'.' if b.turn else '...'}"


def _moves(fen: str, ucis: list) -> list:
    b, out = chess.Board(fen), []
    for u in ucis:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append(dict(uci=u, san=b.san(m)))
        b.push(m)
    return out


STRONG = re.compile(r"^(?:wins|threatens|traps|promotes|mate|forks)|passed pawn|at the same time|pins|in return, and")


def _effect(b: chess.Board, m: chess.Move, k: int) -> str:
    """What a move of the other side costs that side: its king stays in the middle, or the pawns in front of it are broken."""
    pt, me = b.piece_type_at(m.from_square), b.turn
    king = b.king(me)
    if pt == chess.KING and k and b.has_castling_rights(me) and not b.is_castling(m):
        return "the king can no longer castle"
    if pt == chess.PAWN and b.is_capture(m) and king not in (chess.E1, chess.E8) and chess.square_distance(m.from_square, king) <= 1 and chess.square_file(m.from_square) in (0, 1, 2, 5, 6, 7) \
            and abs(chess.square_rank(m.from_square) - (0 if me else 7)) == 1:
        return "the pawns in front of the king are broken"
    return ""


def tell_line(fen: str, ucis: list, who: bool, most: int = 2, upto: int = 6, took: int | None = None) -> tuple[str, int]:
    """'12...Nxe3 trades the knight for the bishop; after 13.fxe3, 13...Bxb2 takes the pawn': only what the moves of `who` do and
    what they cost the other side. Returns the text and the number of half-moves that it covers."""
    ln = dict(start=fen, moves=_moves(fen, ucis[:12]))
    LN.annotate(ln, took=took)
    b, rows = chess.Board(fen), []
    for k, x in enumerate(ln["moves"][:upto + 2]):
        m = chess.Move.from_uci(x["uci"])
        n = (x.get("note") or "") if b.turn == who else ""
        n = "is mate" if n == "mate" else n
        e = _effect(b, m, k) if b.turn != who else ""
        if k < upto or STRONG.search(n):
            rows.append((k, _num(b) + x["san"], n, "\0" + e if e else "", 5 if e else x.get("w", 0) if n else 0))
        else:
            rows.append((k, _num(b) + x["san"], "", "", 0))
        b.push(m)
    first = next((r for r in rows if r[2]), None)
    good = [r for r in rows if r[3] or r[2] and not DULL.match(r[2]) and (r[0] < 3 or r[4] >= 5 or STRONG.search(r[2]))]
    keep = ([first] if first and first[0] <= 1 else []) + sorted(good, key=lambda r: (-r[4], r[0]))
    pick: dict = {}
    for r in keep:
        if len(pick) < most:
            pick[r[0]] = r
    keep = [pick[k] for k in sorted(pick)]
    if not keep:
        return "", 0
    out, last = [], -1
    for k, mv, note, eff, _ in keep:
        mid = _short([r[1] for r in rows[last + 1:k]])
        if eff:
            t = f"after {mid + ' ' if mid else ''}{mv if not mid or '...' not in mv else mv.split('...', 1)[1]} {eff[1:]}"
        else:
            t = f"after {mid}, {mv} {note}" if mid else f"{mv} {note}"
        out.append(t.replace(", moves the attacked", " and moves the attacked"))
        last = k
    return "; ".join(out), last + 1


def _short(ms: list) -> str:
    """['13.fxe3', '13...Bxb2', '14.Rb1'] -> '13.fxe3 Bxb2 14.Rb1'"""
    return " ".join(x if "..." not in x or i == 0 else x.split("...", 1)[1] for i, x in enumerate(ms))


# ------------------------------------------------------------------ the evaluation in words
def state(e: dict, c: str) -> str:
    if e.get("mate") is not None:
        return "winning" if (e["mate"] > 0) == (c == "w") else "lost"
    v = e["wp"] if c == "w" else 100 - e["wp"]
    return ("winning" if v >= 78 else "clearly better" if v >= 60 else "a little better" if v >= 55 else "about equal" if v > 45 else
            "a little worse" if v > 40 else "clearly worse" if v > 22 else "lost")                    # the same steps as everywhere else (coach_view.BANDS)


# ------------------------------------------------------------------ one moment in three steps
def _line(q: dict, kind: str) -> list:
    r = next((x for x in q.get("lines", []) if x["kind"] == kind), None)
    return [m["uci"] for m in r["moves"]] if r and r["start"] == q["fen"] else []


def _took(q: dict) -> int | None:
    """The square of a capture that q made: the answer on it only takes back."""
    m = chess.Move.from_uci(q["uci"])
    return m.to_square if chess.Board(q["fen"]).is_capture(m) else None


def _ref(q: dict, nx: dict | None) -> list:
    r = _line(q, "refutation")
    if r and r[0] == q["uci"]:
        return r[1:]
    a = ((nx or {}).get("alternatives") or [None])[0]
    return [m["uci"] for m in a.get("moves") or []] if a else r


def _best(q: dict) -> list:
    r = _line(q, "best")
    a = (q.get("alternatives") or [None])[0]
    return r or ([m["uci"] for m in a.get("moves") or []] or [a["uci"]] if a else [])


def _attacks_runner(q: dict, ref: list) -> str:
    """The move attacks a piece, and that piece answers by taking something."""
    if not ref:
        return ""
    b, m, r = chess.Board(q["fen"]), chess.Move.from_uci(q["uci"]), chess.Move.from_uci(ref[0])
    a = b.copy(stack=False)
    a.push(m)
    if r in a.legal_moves and a.is_capture(r) and r.from_square in a.attacks(m.to_square) and r.from_square not in b.attacks(m.from_square) and r.to_square != m.to_square:
        x = a.piece_type_at(r.to_square) or chess.PAWN
        p = PN[a.piece_type_at(r.from_square)]
        if x == a.piece_type_at(r.from_square):
            return ""                                          # a plain trade
        if VAL[x] >= 3 or VAL[x] and not a.is_attacked_by(not a.turn, r.to_square):
            return f"it attacks the {p} on {chess.square_name(r.from_square)}, but that {p} can leave with a capture: it takes the {PN[x]} on {chess.square_name(r.to_square)}"
    return ""


GOODVERB = re.compile(r"(?:attacks|defends|protects|threatens|takes|wins|blocks|opens|gives|pins|develops|covers|guards|puts|stops|prevents|makes|brings|keeps|challenges|frees|supports|castles|prepares|trades|occupies|moves|unpins)\b")


def _which(s: str) -> str:
    """'12...Nxe3 takes the bishop' -> '12...Nxe3, which takes the bishop'"""
    return re.sub(r"^(\d+\.+\S+) ", r"\1, which ", s)


def _purpose(fen: str, uci: str) -> str:
    from .review import move_purpose
    b = chess.Board(fen)
    if not uci or chess.Move.from_uci(uci) not in b.legal_moves:
        return ""
    w = re.sub(r" \([^()]*\)", "", move_purpose(b, chess.Move.from_uci(uci)).split(";")[0].strip(" ."))
    return w if GOODVERB.match(w) and len(w) < 110 else ""


def _was_there(q: dict, uci: str) -> bool:
    """The answer was already possible before the move: the move does not allow it, it does nothing against it."""
    b, m = chess.Board(q["fen"]), chess.Move.from_uci(uci)
    if b.is_check():
        return False
    b.push(chess.Move.null())
    if m not in b.legal_moves:
        return False
    a = chess.Board(q["fen_after"])
    return b.piece_type_at(m.to_square) == a.piece_type_at(m.to_square) and b.gives_check(m) == a.gives_check(m)


def what(q: dict, nx: dict | None) -> str:
    """What the move does wrong, in one sentence without the better move."""
    t, ref = _what(q, nx), _ref(q, nx)
    if ref and "far more than a pawn" in t:
        w = _result(q["fen_after"], ref, q["color"] == "b", base=q["fen"] if _took(q) else None)
        t = t.replace("far more than a pawn", w or "material")
    if ref and t.startswith("it allows ") and "mate" not in t and _was_there(q, ref[0]):
        t = "it does nothing against " + t[len("it allows "):]
    if ref and t.startswith(("it allows ", "it does nothing against ")) and "mate" not in t and "wins" not in t:
        w = _result(q["fen_after"], ref, q["color"] == "b", base=q["fen"] if _took(q) else None)
        if w:
            t = re.sub(r"(, which |; ).*$| \(it .*$", "", t) + f", which wins {w}"
    return t


def _what(q: dict, nx: dict | None) -> str:
    z = _attacks_runner(q, _ref(q, nx))
    if z:
        return z
    t = re.sub(r"^\S+: ", "", (q.get("short") or "").replace(" (missed chance)", ""), count=1)
    t = re.split(r"(?<=[a-z0-9)#+])\. (?=[A-Z0-9])", t)[0].rstrip(".")
    t = re.sub(r", and (?:White|Black) is (?:then|clearly|slightly|a little)[^;:]*", "", t)
    t = re.sub(r", and more follows \([^)]*\)|; \S+ was (?:clearly )?better.*$|; the pawn move \S+ was (?:clearly )?better.*$", "", t)
    if t and not POOR.search(t) and len(t) < 230:
        return t
    p = q.get("pattern") or {}
    x = (p.get("text") or "").rstrip(".")
    if x and p.get("how") == "allowed" and not x.startswith("Later") and len(x) < 170:
        return (x if re.match(r"[NBRQK][a-h1-8x]|O-O", x) else x[0].lower() + x[1:])
    m = q.get("main_reason") or {}
    if m.get("main") != "missed":
        s, _ = tell_line(q["fen_after"], _ref(q, nx), q["color"] == "b", 1, took=_took(q))
        if s:
            r = re.search(r"(\S+) pushes the passed pawn", s)
            if r:
                return f"it lets the passed pawn run ({re.sub(r'^[0-9]+[.]+', '', r[1])})"
            z = re.match(r"\d+\.+(\S+) (.*)$", s)
            if z and DULL.match(z[2]):                              # a trade is no reason: say what comes out of it
                t, _ = tell_line(q["fen_after"], _ref(q, nx), q["color"] == "b", 3, 8, took=_took(q))
                more = [x for x in t.split("; ")[1:] if not DULL.match(re.sub(r"^.*?\d+\.+\S+ ", "", x))]
                if more:
                    return f"it allows {z[1]}; {more[0]}"
                a0 = (q.get("alternatives") or [None])[0]
                w = _purpose(q["fen"], a0["uci"]) if a0 and a0["san"] != q["san"] else ""
                if w:
                    return f"{a0['san']} was more urgent: it {w}"
            if not s.startswith("after "):
                return "it allows " + re.sub(r"^\d+\.+(\S+) ", r"\1, which ", s)
    s, _ = tell_line(q["fen"], _best(q), q["color"] == "w", 1)
    if s and not s.startswith("after "):
        return "it lets a chance go: " + re.sub(r"^\d+\.+(\S+) ", r"\1, which ", s)
    w0, w1 = _purpose(q["fen"], q["uci"]), _purpose(q["fen"], (_best(q) or [""])[0])
    a = (q.get("alternatives") or [None])[0]
    if w1 and a and a["san"] != q["san"]:
        return f"{'it ' + w0 + ', but ' if w0 else ''}{a['san']} was more urgent: it {w1}"
    return ""


def _result(fen: str, line: list, who: bool, took: int | None = None, base: str | None = None) -> str:
    """What a line wins when all the taking is over: 'the exchange (a rook for a minor piece)'."""
    from .material import outcome
    if len(line) < 2:
        return ""
    o = outcome(fen, line[:11], who, base_fen=base)
    return re.sub(r" \([^)]*\)", "", o.words() or "") if o.net >= 1 and not o.mate else ""


def used(g: dict, i: int) -> str:
    """How the mistake was used, or that it was not."""
    t = _used(g, i)
    if not t and i + 1 < len(g["plies"]):
        t = f"{SIDE[OTHER[g['plies'][i]['color']]]} went on with {_nm(g['plies'][i + 1])}."
    q, nx = g["plies"][i], g["plies"][i + 1] if i + 1 < len(g["plies"]) else None
    ref = _ref(q, nx)
    if t and ref and ("used it: " in t or "found the answer: " in t or "It was there: " in t) and "mate" not in t:
        w = _result(q["fen_after"], ref, q["color"] == "b", base=q["fen"] if _took(q) else None)
        if w and f"wins {w}" not in t and not re.search(r"wins (?:the|a) (?:queen|rook|bishop|knight|pawn)", t) and w not in what(q, nx):
            t += f" With best play that wins {w}."
    return t


def _used(g: dict, i: int) -> str:
    ps = g["plies"]
    q, nx = ps[i], ps[i + 1] if i + 1 < len(ps) else None
    ref, opp = _ref(q, nx), SIDE[OTHER[q["color"]]]
    who = q["color"] == "b"
    if not ref:
        return ""
    chance = "misses" in what(q, nx) and (q.get("main_reason") or {}).get("main") != "answer"
    if chance and nx is not None and nx.get("cls") not in BAD:
        return f"After {_num(chess.Board(q['fen_after']))}{nx['san']} the chance was gone."
    if nx is None:
        s, _ = tell_line(q["fen_after"], ref, who, took=_took(q))
        return f"The game ended here. What would follow: {s}." if s else ""
    if nx["uci"] == ref[0]:
        run = []
        for z in ps[i + 1:i + 8]:
            if z["color"] != q["color"] and z.get("cls") in BAD:
                break
            run.append(z["uci"])
        s, n = tell_line(q["fen_after"], run, who, 3, took=_took(q))
        t, _ = tell_line(q["fen_after"], ref, who, 3, took=_took(q))
        if what(q, nx).startswith(("it misses", "it lets a chance go")) and re.fullmatch(r"\S+ (?:takes back|takes the \w+ in return.*|gives check|castles|brings .*|trades \w+)", s or ""):
            return f"After {_num(chess.Board(q['fen_after']))}{nx['san']} the chance was gone."
        if s and (len(s) >= 0.6 * len(t) or n >= 3):
            return f"{opp} used it: {s}."
        return f"{opp} found the answer: {t}." if t else f"{opp} used it with {_num(chess.Board(q['fen_after']))}{nx['san']}."
    s, _ = tell_line(q["fen_after"], ref, who, 3, took=_took(q))
    if nx.get("cls") in BAD:
        return f"{opp} answered with {_nm(nx)}, a mistake too." if chance or not s else f"{opp} missed it with {_nm(nx)}. It was there: {s}."
    mv, y = chess.Move.from_uci(nx["uci"]), chess.Board(q["fen_after"])
    if y.is_capture(mv) and VAL.get(y.piece_type_at(mv.to_square), 0) >= 3 and (nx.get("loss") or 0) < 2.5:
        return f"{opp} took the {PN[y.piece_type_at(mv.to_square)]}: {_nm(nx, False)}."
    return f"{opp} chose {_nm(nx, False)}; stronger was this: {s}." if s and (nx.get("loss") or 0) >= 2.5 else f"{opp} chose {_nm(nx, False)}, which works just as well." if (nx.get("loss") or 0) < 2.5 else ""


def solves(q: dict) -> str:
    """What the better move does."""
    best = _best(q)
    a = (q.get("alternatives") or [None])[0]
    if not best or not a or best[0] == q["uci"]:
        return ""
    s, _ = tell_line(q["fen"], best, q["color"] == "w", 2, 5)
    mv = f"{_num(chess.Board(q['fen']))}{a['san']}"
    me = SIDE[q["color"]]
    st = state(q["eval"], q["color"])
    end = f"{me} {'is' if st in ('winning', 'lost') else 'stays'} {st}"
    if not s or not s.startswith(mv):
        w = _purpose(q["fen"], best[0])
        if w or not s:
            y = chess.Board(q["fen"])
            y.push(chess.Move.from_uci(best[0]))
            s, _ = tell_line(y.fen(), best[1:], q["color"] == "w", 1, 3)
            s = "" if s.endswith("takes back") else s
            s = f"{mv}{' ' + w if w else ''}" + (f"; {s}" if s else "")
        else:
            s = s[0].upper() + s[1:]
    return f"{s}. {end}."


def card(g: dict, i: int) -> dict:
    ps = g["plies"]
    q, nx = ps[i], ps[i + 1] if i + 1 < len(ps) else None
    a, b = state(q["eval"], q["color"]), state(q["eval_after"], q["color"])
    w = what(q, nx)
    if not w and used(g, i):
        w = f"it gives {SIDE[OTHER[q['color']]]} the better play"
    return dict(idx=i, title=f"{_nm(q)}", turn=f"{SIDE[q['color']]}: {a} → {b}" if a != b else f"{SIDE[q['color']]}: {a}",
                what=w[0].upper() + w[1:] + "." if w and not re.match(r"[a-h][1-8x]", w) else w + "." if w else "", used=used(g, i), better=solves(q))


# ------------------------------------------------------------------ the story
def _clause(g: dict, i: int) -> str:
    ps = g["plies"]
    w = what(ps[i], ps[i + 1] if i + 1 < len(ps) else None)
    w = re.sub(r": after .*$|\s*\([^)]*\)|, and \w+ is then .*$", "", w)
    w = w.split("; ")[0]
    x = w.split(": ")[0]
    return x if len(x) > 18 and not x.startswith("it lets a chance go") else w


def story(g: dict, view: dict, picks: list) -> list:
    from .aspects import thread
    from .story import material
    ps, out = g["plies"], []
    win = {"1-0": "w", "0-1": "b"}.get(g.get("result"))
    k = min(min([v for v in (g.get("phase_start") or {}).values() if v] or [20]), len(ps))
    name = ((g.get("opening") or {}).get("name") or "").split(":")[0]
    idea = re.sub(r"^.*?\([A-E]\d\d\)\. ", "", (g.get("opening_summary") or {}).get("text") or "")
    idea = re.split(r"(?<=[a-z0-9)])\. ", idea)[0].rstrip(".") if not any(i < min(k, 12) for i in picks) or len(idea) < 140 else ""
    e = ps[k - 1]["eval_after"]
    st = state(e, "w")
    early = [i for i in picks if i < k]
    o = f"The opening was {'an' if name[:1] in 'AEIOU' else 'a'} {name}" if name else "The game began"
    toks = set(re.findall(r"\b(?:O-O|[NBRQK][a-h]?[a-h][1-8]|[a-h][1-8])\b", idea))
    did = [{re.sub(r"[+#x]", "", q["san"]) for q in ps[:24] if q["color"] == c} for c in "wb"]
    if idea and len(idea) < 170 and max(sum(any(d.endswith(t) for d in x) for t in toks) for x in did) * 2 >= len(toks):
        o += f": {idea if re.match(r'(?:Black|White|A |An )', idea) else idea[0].lower() + idea[1:]}"
    elif name:
        o += _centre(chess.Board(ps[k - 1]["fen_after"]))
    out.append(o + ("." if early else f". After {chess.Board(ps[k - 1]['fen']).fullmove_number} moves {'the position was about equal' if st == 'about equal' else 'White was ' + st if 'better' in st or st == 'winning' else 'Black was ' + state(e, 'b')}."))
    free = sorted(_free(ps))
    gains = _gains(ps, picks)
    gains = sorted(sorted(gains, key=lambda x: -("queen" in x[1]) * 3 - ("rook" in x[1]) * 2)[:3])
    free = sorted(free + [(i, i, t) for i, t in gains])
    ks = [next(((i, q["san"].rstrip("+#")) for i, q in enumerate(ps) if q["color"] == c and q["san"].startswith("O-O")), None) for c in "wb"]
    race = ""
    if all(ks) and ks[0][1] != ks[1][1]:
        rc = max(ks[0][0], ks[1][0])
        z = chess.Board(ps[rc + 1]["fen"]) if rc + 1 < len(ps) else None
        front = lambda c: sum(chess.square_distance(p, z.king(c)) <= 2 for p in z.pieces(chess.PAWN, c))      # noqa: E731
        if z and all(z.pieces(chess.QUEEN, c) for c in (True, False)) and min(front(True), front(False)) >= 2:
            race = f"The kings castled on opposite sides ({_nm(ps[ks[0][0]], False)}, {_nm(ps[ks[1][0]], False)}): then the pawns in front of the other king are the target, and speed counts for more than a pawn."
    prev, seen = None, _w(ps[k - 1]) if not early else 50.0
    at = k if not early else 0
    for i in sorted(picks):
        q = ps[i]
        if race and rc < i:
            out, race = out + [race], ""
        while free and free[0][0] < i:
            out.append(free.pop(0)[2])
        out += _bridge(ps, at, i, seen)
        seen, at = _w(q), i + 1
        nx = ps[i + 1] if i + 1 < len(ps) else None
        a, b, c = state(q["eval"], q["color"]), state(q["eval_after"], q["color"]), _clause(g, i)
        me = SIDE[q["color"]]
        dec = any(m.get("idx") == i and m["kind"] == "decisive" for m in view.get("moments") or [])
        if prev is not None and i == prev + 1 and not dec:
            t = f"But {SIDE[q['color']]} let the chance slip with {_nm(q)}"
            t += f": {c}" if c else ""
        else:
            t = f"{_nm(q)} {'decided the game' if dec else f'took {me} from {a} to {b}' if a != b else 'gave away part of the advantage' if 'better' in a or a == 'winning' else 'made things worse'}"
            t += f": {c}" if c else ""
        out.append(t + ".")
        prev = i
    out += ([race] if race else []) + [x[2] for x in free]
    th = re.sub(r"^The thread of the game: ", "", thread(g, win)) if win else ""
    last = max(picks) if picks else 0
    if th and "missing chances" not in th:
        th = re.sub(r"^(\w+'s passed [a-h]-pawn)\. (\S+) made it a passed pawn, and it", r"\1 became the main character: \2 made it a passed pawn, and it", th)
        out.append(th[0].upper() + th[1:].rstrip(".") + ".")
    elif win:
        mat = [(x, t) for x, y, t in material(ps) if y > last and y - x >= 9 and t.startswith(SIDE[win]) and ", " not in t]
        if mat and not gains:
            x, t = mat[-1]
            t = f"From move {chess.Board(ps[min(x, len(ps) - 1)]['fen']).fullmove_number} on {t}."
            out.insert(len(out) - 1, t) if x < last and len(out) > 2 else out.append(t)
    out.append(_end(g, win))
    return [x for x in out if x]


def _free(ps: list) -> list:
    """'The pawn on e4 was free from move 14 to move 20': the best move was to take it at least three times, and nobody did."""
    out = []
    for c in "wb":
        run: dict = {}
        for i, q in enumerate(ps):
            a = (q.get("alternatives") or [None])[0]
            if q["color"] != c or not a:
                continue
            m, b = chess.Move.from_uci(a["uci"]), chess.Board(q["fen"])
            if b.is_capture(m) and q["uci"][2:4] != a["uci"][2:4] and (q.get("loss") or 0) >= 3 and b.piece_type_at(m.to_square):
                key = (a["uci"][2:4], b.piece_type_at(m.to_square))
                got = run.setdefault(key, [])
                if got and i - got[-1] > 8:
                    got.clear()
                got.append(i)
                if len(got) >= 3 and not any(x[0] == key for x in out):
                    out.append((key, c, got))
    def later(s, c, i):
        z = next((q for q in ps[i:i + 8] if q["color"] == c and q["uci"][2:4] == s and "x" in q["san"]), None)
        return f"; it came only with {_nm(z, False)}." if z else ", and did not."
    return [(got[0], got[-1], f"{SIDE[c]} could have taken the {PN[p]} on {s} {['', '', 'twice', 'three times', 'four times', 'five times'][min(len(got), 5)]} between move {chess.Board(ps[got[0]]['fen']).fullmove_number} and move {chess.Board(ps[got[-1]]['fen']).fullmove_number}{later(s, c, got[-1])}") for (s, p), c, got in out]


def _gains(ps: list, told: list) -> list:
    """[(index, 'Black won a rook for a knight with 25...Nxf1.')]: every exchange of the game that ended at least two pawns in favour of
    one side, unless the mistake just before it is told already."""
    from .material import outcome
    out, i = [], 0
    while i < len(ps):
        if not chess.Board(ps[i]["fen"]).is_capture(chess.Move.from_uci(ps[i]["uci"])):
            i += 1
            continue
        j = i
        while j + 1 < len(ps) and chess.Board(ps[j + 1]["fen"]).is_capture(chess.Move.from_uci(ps[j + 1]["uci"])):
            j += 1
        ucis = [q["uci"] for q in ps[i:j + 1]]
        for c in "wb":
            o = outcome(ps[i]["fen"], ucis, c == "w", plies=len(ucis))
            if o.net >= 2 and o.words():
                k = next((x for x in range(i, j + 1) if ps[x]["color"] == c), i)
                if _w(ps[k], "eval", c) >= 35 and not any(-1 <= k - t <= 3 for t in told):      # the last captures of a lost side decide nothing
                    out.append((k, f"{SIDE[c]} won {re.sub(r' [(][^)]*[)]', '', o.words())} with {_nm(ps[k], False)}."))
        i = j + 1
    return out


def _bridge(ps: list, a: int, z: int, was: float) -> list:
    """How the evaluation got from the last told moment to the next one, when it changed on the way."""
    if z - a < 2:
        return []
    now = _w(ps[z], "eval")
    if abs(now - was) < 14 or state(dict(wp=was), "w") == state(dict(wp=now), "w"):
        return []
    c = "w" if now < was else "b"                                  # the side that let it slip
    qs = [(i, q) for i, q in enumerate(ps[a:z], a) if q["color"] == c and q.get("cls") in BAD]
    if not qs:
        return []
    i, q = max(qs, key=lambda x: float(x[1].get("loss") or 0))
    st = state(dict(wp=now), "w")
    say = "the game was about equal" if st == "about equal" else f"White was {st}" if "better" in st or st == "winning" else f"Black was {state(dict(wp=now), 'b')}"
    mv = chess.Board(ps[z]["fen"]).fullmove_number
    w = what(q, ps[i + 1] if i + 1 < len(ps) else None)
    w = re.sub(r": after .*$|\s*\([^)]*\)|, and \w+ is then .*$", "", w)
    more = len(qs) > 2 and float(q.get("loss") or 0) < 0.6 * sum(float(x.get("loss") or 0) for _, x in qs)
    return [f"By move {mv} {say}" + (f": {SIDE[c]} made several small mistakes, and the one that cost most was {_nm(q)}" if more else f"; {SIDE[c]} gave something away with {_nm(q)}") + (f": {w}." if w and len(w) < 120 else ".")]


def _centre(b: chess.Board) -> str:
    """'; White had pawns on d4 and c5, Black on d5 and e4, and they block each other'"""
    z = {c: [chess.square_name(s) for s in chess.scan_forward(b.pieces_mask(chess.PAWN, c)) if chess.square_file(s) in (2, 3, 4) and chess.square_rank(s) in (3, 4)] for c in (True, False)}
    say = lambda xs: "pawns on " + (", ".join(xs[:-1]) + " and " + xs[-1]) if len(xs) > 1 else f"a pawn on {xs[0]}"                 # noqa: E731
    if not z[True] and not z[False]:
        return ""
    lock = sum(chess.square_name(chess.parse_square(s) + 8) in z[False] for s in z[True])
    t = f"White had {say(z[True])} in the centre" + (f", Black {say(z[False])}" if z[False] else "") if z[True] else f"Black had {say(z[False])} in the centre"
    return "; " + t + (", and they block each other" if lock >= 2 else "")


def _end(g: dict, win: str | None) -> str:
    ps = g["plies"]
    q, b = ps[-1], chess.Board(ps[-1]["fen_after"])
    how = (g.get("headers", {}).get("Termination") or "").lower()
    if b.is_checkmate():
        return f"{_num(chess.Board(q['fen']))}{q['san']} was mate."
    if b.is_stalemate():
        return "The game ended in stalemate."
    if win is None:
        st = state(q["eval_after"], "w")
        return "The game ended in a draw" + (", with an equal position on the board." if st == "about equal" else f", although {'White' if 'better' in st or st == 'winning' else 'Black'} still stood {'better' if 'little' in st else 'much better' if 'clearly' in st else 'to win'}.")
    lose, st = SIDE[OTHER[win]], state(q["eval_after"], win)
    if "time" in how and "forfeit" in how:
        return f"{lose} lost on time" + (", in a position that was lost anyway." if st == "winning" else f", although {SIDE[win]} {'stood completely lost on the board' if st == 'lost' else 'was ' + st + ' on the board'}." if st != "about equal" else " in an equal position.")
    m = q["eval_after"].get("mate")
    return f"{lose} resigned" + (f", with mate in {abs(m)} on the board." if m else "." if st in ("winning", "clearly better") else f", although {SIDE[win]} was only {st}." if "better" in st else ", although the position was not lost.")


# ------------------------------------------------------------------ one aim per side
def aims(g: dict) -> dict:
    ps = g["plies"]
    k = (g.get("phase_start") or {}).get("middlegame")
    if not k or k + 2 >= len(ps):
        return {}
    out = {}
    for c in "wb":
        i = k if ps[k]["color"] == c else k + 1
        q = ps[i]
        a = (q.get("alternatives") or [None])[0]
        b, us = chess.Board(q["fen"]), c == "w"
        pv = [m["uci"] for m in (a or {}).get("moves") or []][:9]
        if len(pv) < 3:
            continue
        x, own, enemy_castled = b.copy(stack=False), [], False
        ln = dict(start=q["fen"], moves=_moves(q["fen"], pv))
        LN.annotate(ln, took=_took(ps[i - 1]) if i else None)
        for n, z in enumerate(ln["moves"]):
            m = chess.Move.from_uci(z["uci"])
            if n % 2 == 0:
                own.append((m, z["san"], z.get("note") or "", x.copy(stack=False)))
            elif x.is_castling(m):
                enemy_castled = True
            x.push(m)
        king, foe = b.king(us), b.king(not us)
        me_home = b.has_castling_rights(us) and king in (chess.E1, chess.E8)
        foe_home = foe in (chess.E1, chess.E8) and any(b.pieces(t, us) for t in (chess.QUEEN, chess.ROOK))
        steps = _steps(own, us)
        castle = next((n for n, (m, _, _, y) in enumerate(own) if y.is_castling(m)), None)
        head = ""
        soon = castle is not None and castle <= 1
        if foe_home and not (me_home and soon) and not enemy_castled:
            head = f"{SIDE[OTHER[c]]}'s king is still in the middle: play where lines can open before it {'castles' if b.has_castling_rights(not us) else 'finds a safe place'}"
        elif me_home and soon:
            head = "first get the king to safety, then start something"
        else:
            head = _target(b, own, us)
            if not head and sum(y.is_castling(m) or not y.is_capture(m) and y.piece_type_at(m.from_square) != chess.PAWN and not (n or "").startswith(("attacks", "threatens", "wins")) for m, _, n, y in own[:3]) >= 2:
                head = "nothing to attack yet: bring the last pieces to good squares and keep the centre protected"
        card = next((x for x in g.get("briefing") or [] if x.get("phase") == "middlegame"), None)
        rows = {x["k"]: x["t"] for x in ((card or {}).get("sides") or {}).get("white" if us else "black") or []}
        where = (((card or {}).get("place") or {}).get("white" if us else "black") or rows.get("Where to play") or "").rstrip(".")
        brk = (rows.get("Key pawn break") or "").split(". ")[0].rstrip(".")
        words = [f"play {where[0].lower() + where[1:]}"] if where else []
        if brk and brk.split(":")[0] not in where:
            words.append(f"the pawn break is {brk}")
        if words:
            head = (head + ". After that: " if head.startswith(("first", SIDE[OTHER[c]])) else "") + "; ".join(words)
        val = lambda s: sum(VAL[t] * len(b.pieces(t, s)) for t in (1, 2, 3, 4, 5))                 # noqa: E731, B023
        up, st = val(us) - val(not us), state(q["eval"], c)
        zb = b.copy(stack=False)                               # not in the middle of an exchange
        for u in pv[:4]:
            zb.push(chess.Move.from_uci(u))
        end = sum(VAL[t] * (len(zb.pieces(t, us)) - len(zb.pieces(t, not us))) for t in (1, 2, 3, 4, 5))
        up = 0 if up * end <= 0 else up if abs(up) < abs(end) else end
        dq, dr, dm = (len(b.pieces(5, us)) - len(b.pieces(5, not us)), len(b.pieces(4, us)) - len(b.pieces(4, not us)), sum(len(b.pieces(t, us)) - len(b.pieces(t, not us)) for t in (2, 3)))
        sg = 1 if up > 0 else -1
        big = "a queen" if dq * sg > 0 else "a rook" if dr * sg > 0 and abs(up) >= 5 else "a piece" if dm * sg > 0 else "so much material"
        if up >= 3 and st == "winning":
            head = f"with {big} more the plan is simple: king safe, trade pieces (not pawns), and take no risks"
        elif up <= -3 and st == "lost":
            head = f"with {big} less, avoid trades, keep the queen and rooks near the enemy king, and make every move a problem to solve"
        came = _came(ps, i, c, own, me_home)
        if steps or head:
            out["white" if us else "black"] = dict(idx=i, text=((f"{head[0].upper() + head[1:]}. " if head else "") + (f"First moves, from move {b.fullmove_number}: {steps}." if steps else "") + (f" {came}" if came else "")).replace("  ", " ").strip())
    return out


def _steps(own: list, us: bool) -> str:
    from .review import move_purpose
    out = []
    for m, san, note, b in own[:4]:
        w = note or move_purpose(b, m).split(";")[0].strip(" .")
        now = own[0][3]
        if b is not now:                                       # only what already holds on the board that the reader sees
            z = re.search(r"(?:attacks|traps|pins|wins|takes) .*?(pawn|knight|bishop|rook|queen) on ([a-h][1-8])", w)
            if re.search(r"check|wins|takes|trades|threatens", w) or z and (lambda p: p is None or p.color == us or PN[p.piece_type] != z[1])(now.piece_at(chess.parse_square(z[2]))):
                w = ""
            if re.search(r"(?:challenges|attacks) the \w* ?pawn on ([a-h][1-8])", w) and now.piece_type_at(chess.parse_square(re.search(r"pawn on ([a-h][1-8])", w)[1])) != chess.PAWN:
                w = ""
        w = re.sub(r"(\([^()]*)\([^()]*\)|(?<=[a-h]\d) \([^()]*\)$", r"\1", w)
        w = re.sub(r"^the \w+ gets a better square.*$|^improves the \w+$|^takes back$| \(a pawn lever\)", "", w)
        if b.is_castling(m):
            out.append(f"{san}")
        elif w and len(w) < 80:
            out.append(f"{san} ({w})")
        else:
            out.append(san)                                    # a preparing move is never left out
        if len(out) == 3:
            break
    return ", ".join(out)


def _target(b: chess.Board, own: list, us: bool) -> str:
    """What the moves are aimed at: a weak pawn, a passed pawn, a file, the king; read from where they go."""
    hits: dict = {}
    foe = b.king(not us)
    for m, _, note, y in own:
        z = re.search(r"attacks the (?:loose |weak |isolated |backward )?pawn on ([a-h][1-8])", note)
        if z:
            hits[f"the pawn on {z[1]} is the target"] = hits.get(f"the pawn on {z[1]} is the target", 0) + 2
        y2 = y.copy(stack=False)
        y2.push(m)
        near = [s for s in y2.attacks(m.to_square) if chess.square_distance(s, foe) <= 1]
        if len(near) >= 2 and y.piece_type_at(m.from_square) not in (chess.PAWN, chess.KING):
            hits["the attack goes against the king"] = hits.get("the attack goes against the king", 0) + 1
        if "passed pawn" in note:
            hits["the passed pawn has to run"] = hits.get("the passed pawn has to run", 0) + 3
        if y.piece_type_at(m.from_square) == chess.PAWN and (y.is_capture(m) or any(y.piece_type_at(s) == chess.PAWN and y.color_at(s) != us for s in y2.attacks(m.to_square))):
            f = "abcdefgh"[chess.square_file(m.to_square)]
            side = "queenside" if f in "abc" else "kingside" if f in "fgh" else "centre"
            t = f"open lines {'in the centre' if side == 'centre' else 'on the ' + side} with the pawn move {y.san(m)}"
            hits[t] = hits.get(t, 0) + 2
    t = max(hits, key=hits.get, default="")
    return t if hits.get(t, 0) >= 2 else ""


def _came(ps: list, i: int, c: str, own: list, me_home: bool) -> str:
    """What the player did with it."""
    mine = [q for q in ps[i:i + 24] if q["color"] == c]
    if me_home:
        z = next((q for q in ps[i:] if q["color"] == c and q["san"].startswith("O-O")), None)
        return f"In the game the king castled on move {_nm(z, False).split('.')[0]}." if z and ps.index(z) - i > 5 else "" if z else "In the game the king never castled."
    want = {m.uci(): san for m, san, _, _ in own[:3]}
    hit = next((q for q in mine[:8] if q["uci"] in want), None)
    if hit is mine[0]:
        return f"{_nm(hit, False)} was the right start."
    if hit:
        return f"In the game {want[hit['uci']]} came with {_nm(hit, False)}."
    first = mine[0]
    return f"In the game {SIDE[c]} chose {_nm(first)} instead." if (first.get("loss") or 0) >= 5 else ""


# ------------------------------------------------------------------ one habit per player
SURE = {"allowed": ("backrank", "net", "pinmove", "square", "opposition", "tradepawn", "ending", "promote", "tworook", "fork", "tempo"),
        "missed": ("backrank", "net", "promote", "fork", "trapped", "square", "opposition")}


def _rule(q: dict, ref: list, best: list, missed: bool, key: str) -> str:
    """The habit that would have prevented this mistake, read from what was played, what was better and what came."""
    from .patterns import NAMES
    b, a = chess.Board(q["fen"]), chess.Board(q["fen_after"])
    m = chess.Move.from_uci(q["uci"])
    if key and key in SURE["missed" if missed else "allowed"]:
        return NAMES[key][1]
    if missed and best:
        x = chess.Move.from_uci(best[0])
        if b.is_capture(x) and b.is_capture(m):
            return "When you can take in two ways, compare them: what is left on the board after each?" if x.to_square == m.to_square else "Before you take something, look at every other capture first: a bigger one may be there."
        if b.is_capture(x):
            return "Before your own plan, look at every capture on the board: something may be free."
        if b.gives_check(x):
            return "Look at every check before you choose a move, also when it does not win at once."
        if b.is_capture(m) or b.gives_check(m):
            return "A capture or a check is not always the strongest move: look also for the quiet move that attacks something or brings a rook in."
        return "When nothing can be taken, look for the move that attacks something: the other side has to answer it."
    if ref:
        r = chess.Move.from_uci(ref[0])
        if r in a.legal_moves:
            if r.to_square == m.to_square and a.is_capture(r):
                return "Before you let go of a piece, look at every enemy piece and pawn that can reach that square." if not b.is_capture(m) else "Before you take, count what comes back: who takes last, and what is each piece worth?"
            if a.is_capture(r) and _was_there(q, ref[0]):
                return "Before your own plan, look at what is under attack: yours first, then the opponent's."
            if a.is_capture(r):
                return "Before you move a piece, ask what it was protecting." if r.to_square in b.attacks(m.from_square) else "Before you play a move, look at every capture that it gives the other side."
            f = chess.square_file(r.to_square)
            pawn = b.is_capture(m) and b.piece_type_at(m.to_square) == chess.PAWN and chess.square_file(m.to_square) == f or b.piece_type_at(m.from_square) == chess.PAWN and chess.square_file(m.from_square) == f != chess.square_file(m.to_square)
            if pawn and a.piece_type_at(r.from_square) in (chess.ROOK, chess.QUEEN) and any(chess.square_file(z) == f for z in a.pieces(chess.QUEEN, a.turn ^ True) | a.pieces(chess.KING, a.turn ^ True)):
                return "Before you open a file, see who stands on it: your king or queen should not."
            if a.gives_check(r):
                return "Before you play a move, look at every check that the other side then has."
    return "After choosing a move, ask what the other side can attack next, and whether you can answer it."


def _lesson(g: dict, i: int) -> tuple[str, str]:
    """(rule, 'In this game: ...') for one mistake."""
    from .patterns import NAMES
    ps = g["plies"]
    q, nx = ps[i], ps[i + 1] if i + 1 < len(ps) else None
    p, ref, best = q.get("pattern") or {}, _ref(q, nx), _best(q)
    b, a = chess.Board(q["fen"]), chess.Board(q["fen_after"])
    r = a.san(chess.Move.from_uci(ref[0])) if ref and chess.Move.from_uci(ref[0]) in a.legal_moves else ""
    better = b.san(chess.Move.from_uci(best[0])) if best else ""
    mv = f"{_num(b)}{q['san']}"
    missed = what(q, nx).startswith(("it lets a chance go", "it misses", "it takes the")) or p.get("how") == "missed" and (q.get("main_reason") or {}).get("main") != "answer"
    if _attacks_runner(q, ref):
        return "Before you attack a piece, look at what it can take when it leaves.", f"{mv}, and the piece took with {r}"
    rule = _rule(q, ref, best, missed, p.get("key") if p.get("key") in NAMES and p.get("how") == ("missed" if missed else "allowed") else "")
    return rule, (f"{mv} instead of {better}" if missed and better else f"{mv}, and the answer was {r}" if r and nx and nx["uci"] == ref[0]
                  else f"{mv}, and {r} was possible" if r else mv)


OWN = "Before you choose, look at every check and every capture that you have yourself."


def _own_chance(q: dict, rule: str) -> str:
    """A move that let an own chance go is no example for 'watch what the other side can do'."""
    sh = q.get("short") or ""
    a = ((q.get("alternatives") or [{}])[0].get("san") or "")
    missed = "(missed chance)" in sh or "had to be taken" in sh
    return OWN if missed and ("x" in a or "+" in a) and rule.startswith(("When you are ahead", "Before you move, list the opponent", "After choosing a move", "Before every move, take ten")) else rule


def habit(g: dict, c: str) -> dict | None:
    """The habit that would have saved this player most in this game, with the moves where it was missing."""
    ps = g["plies"]
    fit = lambda q, cl: q["color"] == c and q.get("cls") in cl and _w(q, "eval", c) >= 25 and _w(q, "eval_after", c) <= 80        # noqa: E731
    qs = [i for i, q in enumerate(ps) if fit(q, SERIOUS)] or [i for i, q in enumerate(ps) if fit(q, BAD)] or [i for i, q in enumerate(ps) if q["color"] == c and q.get("cls") in BAD]
    if not qs:
        return None
    by: dict = {}
    for i in qs:
        rule, here = _lesson(g, i)
        rule = _own_chance(ps[i], rule)
        by.setdefault(rule, []).append((min(40.0, float(ps[i].get("loss") or 0)), i, here))
    dull = "After choosing a move, ask"
    rule = max(by, key=lambda k: sum(x[0] for x in by[k]) * (0.6 if k.startswith(dull) or k.startswith("When nothing can") else 1))
    xs = sorted(by[rule], reverse=True)
    more = [_nm(ps[i], False) for _, i, _ in sorted(xs[1:4], key=lambda x: x[1])]
    return dict(idx=xs[0][1], rule=rule, here=f"In this game: {xs[0][2]}." + (f" The same at {', '.join(more)}." if more else ""))


# ------------------------------------------------------------------ the opening of this game
def opening(g: dict, main: list = ()) -> str:
    """What the opening became in this game: centre, development, kings, material, and the mistake that cost most."""
    ps = g["plies"]
    k = min(min([v for v in (g.get("phase_start") or {}).values() if v] or [20]), len(ps))
    if k < 8:
        return ""
    b = chess.Board(ps[k - 1]["fen_after"])
    n = chess.Board(ps[k - 1]["fen"]).fullmove_number
    out = [t for t in (_centre(b).lstrip("; "),) if t]
    homes = {True: (chess.B1, chess.G1, chess.C1, chess.F1), False: (chess.B8, chess.G8, chess.C8, chess.F8)}
    home = {c: [x for x in homes[c] if b.piece_at(x) and b.color_at(x) == c and b.piece_type_at(x) == chess.Board().piece_type_at(x)] for c in (True, False)}
    cas = {c: any(q["color"] == ("w" if c else "b") and q["san"].startswith("O-O") for q in ps[:k]) for c in (True, False)}
    say = lambda c: ("all bishops and knights in play" if not home[c] else f"{['', 'one', 'two', 'three', 'four'][len(home[c])]} bishop{'s' if len(home[c]) > 1 else ''} or knight{'s' if len(home[c]) > 1 else ''} still on the first square{'s' if len(home[c]) > 1 else ''}") + (" and had castled" if cas[c] else " and had not castled")            # noqa: E731
    out.append(f"after {n} moves White had {say(True)}; Black had {say(False)}")
    val = {c: sum(VAL[t] * len(b.pieces(t, c)) for t in (1, 2, 3, 4, 5)) for c in (True, False)}
    d = val[True] - val[False]
    if abs(d) in (1, 2):
        out.append(f"{'White' if d > 0 else 'Black'} was {'a pawn' if abs(d) == 1 else 'two pawns'} ahead")
    t = ". ".join(x[0].upper() + x[1:] for x in out) + "."
    z = (g.get("opening_summary") or {}).get("plans") or {}
    want = []
    for sd in ("White", "Black"):
        p = ((z.get(sd) if isinstance(z, dict) else None) or [""])[0]
        toks = re.findall(r"(?:\.\.\.)?([NBRQK]?[a-h][1-8])\b", p)
        if not toks or len(p) > 90 or "odd move" in p:
            continue
        it = next((q for q in ps[:36] if q["color"] == sd[0].lower() and re.sub(r"[+#x]", "", q["san"]) in toks), None)
        q_ = p if re.match(r"\.\.\.|[NBRQK]?[a-h][1-8]|Queen", p) else p[0].lower() + p[1:]
        want.append(f"{sd}'s usual plan ({q_.rstrip('.')}) " + (f"began with {_nm(it, False)}." if it else "did not come in this game." if not any(re.sub(r"[+#x]", "", q["san"]) in toks for q in ps if q["color"] == sd[0].lower()) else "came much later."))
    t = t + (" " + " ".join(want) if want else "")
    said = ""
    for c in "wb":
        q = next((q for q in ps[:min(k, 16)] if q["color"] == c and (q.get("compare") or {}).get("text") and re.search(r" is rare| is not in the games", q["compare"]["text"][0])), None)
        x = re.sub(r"The engine prefers .*$", "", q["compare"]["text"][0]).strip().split("The difference: ", 1) if q else []
        if len(x) == 2 and len(x[1]) < 210:
            y = re.sub(r"^" + re.escape(q["san"].rstrip("+#")) + r"\+? ", "", x[1])
            said += f" {SIDE[c]}'s first unusual move, {_nm(q, False)}, {y}"
    t += said
    bad = [(i, q) for i, q in enumerate(ps[:k]) if q.get("cls") in SERIOUS]
    if bad and max(bad, key=lambda z: float(z[1].get("loss") or 0))[0] in main:
        bad = []                                               # that move has a card of its own just below
    if bad:
        i, q = max(bad, key=lambda z: float(z[1].get("loss") or 0))
        w = _clause(g, i)
        a = (q.get("alternatives") or [None])[0]
        pw = _purpose(q["fen"], a["uci"]) if a and a["san"] != q["san"] else ""
        pw = "" if "escape square" in pw else pw
        t += f" The mistake to remember is {_nm(q)}" + (f": {w}" if w else "") + "." + (f" Better was {_num(chess.Board(q['fen']))}{a['san']}{'' if pw.startswith('which') else ':'} {pw if pw.startswith('which') else 'it ' + pw}." if pw else "")
    return t


def choose(g: dict, view: dict, most: int = 3) -> list:
    """The moments worth a card: the decisive one and the biggest turns, only while there was something to lose; of one side at
    most one within four half-moves."""
    ps = g["plies"]
    dec = next((m["idx"] for m in view.get("moments") or [] if m["kind"] == "decisive" and m.get("idx") is not None), None)
    c = []
    for i, q in enumerate(ps):
        if q.get("cls") not in SERIOUS and i != dec:
            continue
        a, b = _w(q, "eval", q["color"]), _w(q, "eval_after", q["color"])
        if i != dec and (a < 25 or b > 80 or state(q["eval"], q["color"]) == state(q["eval_after"], q["color"]) and a - b < 15):
            continue
        c.append((i != dec, -(a - b), i))
    first = {i for _, _, i in c}
    c = [x for x in c if x[2] - 1 not in first or x[2] == dec]        # the reply that missed it is told with the mistake
    got: list = []
    for _, _, i in sorted(c):
        if len(got) < most and not any(abs(i - j) < 4 and ps[i]["color"] == ps[j]["color"] for j in got):
            got.append(i)
    return sorted(got)


def picks(g: dict, main: list, most: int = 5) -> list:
    """The moments of the story: those of the key moments, plus a mistake that was not punished right before one of them."""
    ps = g["plies"]
    got = list(main)
    for i in list(got):
        for j in (i - 1, i + 1):
            if 0 <= j < len(ps) and j not in got and ps[j].get("cls") in SERIOUS and len(got) < most:
                got.append(j)
    got.sort()
    while len(got) > 2 and any(got[n + 2] - got[n] == 2 for n in range(len(got) - 2)):          # not a ping-pong of three
        n = next(n for n in range(len(got) - 2) if got[n + 2] - got[n] == 2)
        got.remove(min((i for i in got[n:n + 3] if i not in main), key=lambda i: float(ps[i].get("loss") or 0), default=got[n]))
    return got


def _true(q: dict, c: dict) -> dict:
    from .reasons import plain_truth
    return {k: plain_truth(q, v) if k in ("what", "better") and isinstance(v, str) else v for k, v in c.items()}


def _said(x):
    """'castles' is no reason; 'Rxg6+ and 40.Rxg6+ take the pawn and the queen' is said in the order of the moves."""
    if isinstance(x, str):
        x = x.replace(", which no pawn protects", "")
        x = re.sub(r": ([A-Za-z][\w+#=-]*) and (?:\d+\.+)?([A-Za-z][\w+#=-]*) take the [^.;]*", lambda m: "" if m[1].strip("+") == m[2].strip("+") else f": first {m[1]}, then {m[2]}", x)
        return re.sub(r"(O-O(?:-O)?\+?) castles\b", r"\1 brings the king to safety", x.replace(", which castles", ", which brings the king to safety"))
    return [_said(y) for y in x] if isinstance(x, list) else {k: _said(y) for k, y in x.items()} if isinstance(x, dict) else x


def apply(g: dict, views: list) -> None:
    if len(g["plies"]) < 6:
        return
    a, ps = aims(g), g["plies"]
    for v in views:
        main = choose(g, v)
        for ls in (v.get("lessons") or {}).values():
            side_ = next(k for k, y in v["lessons"].items() if y is ls)[0]
            for x in ls or []:
                if x.get("cause") == "time" and not x.get("moves"):      # an own chance that was missed is the better example
                    j = max((i for i, q in enumerate(ps) if q["color"] == side_ and _own_chance(q, x.get("rule") or "") == OWN), key=lambda i: float(ps[i].get("loss") or 0), default=None)
                    if j is not None:
                        x["moves"] = [j + 1]
                if x.get("moves") and 0 < x["moves"][0] <= len(ps) and (n := _own_chance(ps[x["moves"][0] - 1], x.get("rule") or "")) != x.get("rule"):
                    x["rule"], x["text"] = n, n
        for m in v.get("moments") or []:
            m["main"] = m.get("idx") in main
        v["teach"] = _said(dict(story=story(g, v, picks(g, main)), opening=opening(g, main), moments=[_true(ps[i], card(g, i)) for i in main], aims=a,
                                habits={k: h for k, h in (("white", habit(g, "w")), ("black", habit(g, "b"))) if h}))
