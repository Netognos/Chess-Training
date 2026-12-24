"""Last check before the text goes out: statements that the board, the evaluation or the game itself contradicts are
corrected or dropped, and moves that lose a piece are named also in positions where the result no longer changes."""
from __future__ import annotations

import re

import chess

from .basics import BAD, PN as _N, VAL as _V, passed
from .positional import PN, VAL
from .reasons import fits
from .tactic_words import see_square

WORTH = {n: _V[t] for t, n in _N.items() if _V[t]}
SAN = r"(?:(?:[KQRBN][a-h1-8]{0,2}x?|[a-h]x)?[a-h][1-8](?:=[QRBN])?|O-O(?:-O)?)[+#]?"


def _cp(e: dict | None, c: str) -> int | None:
    if not e or e.get("cp") is None:
        return None
    return e["cp"] if c == "w" else -e["cp"]


def _mate(e: dict | None, c: str) -> int | None:
    """Moves to mate for side c (negative: c is mated)."""
    m = (e or {}).get("mate")
    return None if m in (None, 0) else (m if c == "w" else -m)


def _best(q: dict) -> dict | None:
    return (q.get("alternatives") or [None])[0]


def _idea(q: dict) -> str:
    """The point of the better move when it wins nothing by force: 'if 13.Nxc3, Bxd1 wins a queen for a bishop'."""
    ln = next((x for x in q.get("lines", []) if x["kind"] == "best"), None)
    ms = (ln or {}).get("moves", [])
    if len(ms) < 3 or ms[2].get("w", 0) < 5 or not re.match(r"wins|traps|threatens|forks|takes the \w+ in return, and", ms[2].get("note", "")):
        return ""
    b = chess.Board(ln["start"])
    b.push(chess.Move.from_uci(ms[0]["uci"]))
    return f"if {b.fullmove_number}{'.' if b.turn else '...'}{ms[1]['san']}, {ms[2]['san']} {ms[2]['note']}"


def wins(q: dict, t: str) -> str:
    """'it misses X, which wins the queen': only when the evaluation shows about that much."""
    a = _best(q)
    if not a:
        return t
    c = q["color"]

    def fix(m):
        if m.group(1) != a["san"]:
            return m.group(0)
        if (_mate(a["eval"], c) or 0) > 0:
            return f"misses {m.group(1)}, which forces mate"
        x, y = _cp(a["eval"], c), _cp(q.get("eval_after"), c)
        if x is None or y is None:
            return m.group(0)
        val = sum(WORTH.get(w, 0) * (2 if n == "two" else 3 if n == "three" else 1)
                  for n, w in re.findall(r"(a|the|two|three)? ?(pawn|knight|bishop|rook|queen)s?", m.group(2).split(" for ")[0]))
        back = sum(WORTH.get(w, 0) for w in re.findall(r"(pawn|knight|bishop|rook|queen)", m.group(2).split(" for ")[1])) if " for " in m.group(2) else 0
        need = 60 * max(1, val - back)
        if x - y >= need or (abs(x) > 700 and abs(y) > 500) or fits(q, val - back):
            return m.group(0)
        why = _idea(q)
        return f"misses {m.group(1)}: {why}" if why else f"misses {m.group(1)}, which was clearly better"
    return re.sub(r"misses (\S+), which wins (?:back )?([^(;.]+?)( \([^)]*\))?(?=[;.]|$)", fix, t)


def future(plies: list, i: int, t: str) -> str:
    """'the checks drive the enemy king to f6': only if the king went there in the game."""
    m = re.search(r"(?:; |, )?the checks drive the enemy king to ([a-h][1-8]), out in the open", t)
    if m:
        c = plies[i]["color"]
        if not any(q["color"] != c and q["uci"][2:4] == m.group(1) and q["san"].startswith("K") for q in plies[i + 1:i + 9]):
            t = t.replace(m.group(0), "")
    return t


def attacks(q: dict, t: str) -> str:
    """'it attacks the knight on e5' must be new: made by the piece that moved or by a line it opened, and not by a piece that is lost."""
    m = re.match(r"^([^:]+): (?:it )?attacks the (\w+) on ([a-h][1-8])(?=[.;,]| twice| once)", t)
    if not m or m.group(2) not in WORTH:
        return t
    b = chess.Board(q["fen"])
    mv = chess.Move.from_uci(q["uci"])
    a = b.copy(stack=False)
    a.push(mv)
    s = chess.parse_square(m.group(3))
    new = set(a.attackers(b.turn, s)) - set(b.attackers(b.turn, s))
    if mv.to_square in a.attackers(b.turn, s) or new:
        return t
    return m.group(1) + "."


def prepares(q: dict, t: str) -> str:
    """A pawn move that hits an enemy pawn challenges it; that is the point, not what it 'prepares'."""
    if not re.search(r": (it )?prepares ", t):
        return t
    b = chess.Board(q["fen"])
    m = chess.Move.from_uci(q["uci"])
    if b.piece_type_at(m.from_square) != chess.PAWN:
        return t
    hit = [s for s in chess.SquareSet(chess.BB_PAWN_ATTACKS[b.turn][m.to_square]) if b.piece_at(s) == chess.Piece(chess.PAWN, not b.turn)]
    return f"{q['san']}: challenges the pawn on {chess.square_name(hit[0])} (a pawn lever)." if hit else t


def near(q: dict, t: str) -> str:
    m = re.search(r"brings the king closer to the passed pawn on ([a-h][1-8])", t)
    if m and chess.square_distance(chess.parse_square(q["uci"][2:4]), chess.parse_square(m.group(1))) > 3:
        return f"{q['san']}."
    return t


def dropped(q: dict) -> tuple[int, str] | None:
    """(value lost, words) when the move leaves a piece of 3+ points to be taken, net of what it captured."""
    b = chess.Board(q["fen"])
    m = chess.Move.from_uci(q["uci"])
    if b.legal_moves.count() < 2:
        return None
    a = b.copy(stack=False)
    a.push(m)
    if a.is_check() or a.is_game_over():
        return None
    got = VAL.get(chess.PAWN if b.is_en_passant(m) else b.piece_type_at(m.to_square) or 0, 0)
    best = None
    for s in chess.SquareSet(a.occupied_co[b.turn]):
        pt = a.piece_type_at(s)
        if pt == chess.KING or not a.is_attacked_by(a.turn, s):
            continue
        v = see_square(a, s, a.turn) - got
        if v < 3 or not any(x.to_square == s for x in a.legal_moves):
            continue
        before = see_square(b, m.from_square if s == m.to_square else s, not b.turn)
        if before >= v:
            continue                                   # it was already lost before the move
        if best is None or v > best[0]:
            best = (v, f"leaves the {PN[pt]} on {chess.square_name(s)} to be taken")
    return best


def _net(plies: list, i: int, j: int, c: str) -> int:
    """Material won by side c from before ply i to after ply j."""
    def bal(b):
        s = sum(v * (len(b.pieces(t, True)) - len(b.pieces(t, False))) for t, v in VAL.items() if t != chess.KING)
        return s if c == "w" else -s
    z = chess.Board(plies[j]["fen"])
    z.push(chess.Move.from_uci(plies[j]["uci"]))
    return bal(z) - bal(chess.Board(plies[i]["fen"]))


def really_won(plies: list, i: int, t: str) -> str:
    """'it wins the queen' for a move of the game: counted from before the opponent's last move to after his answer."""
    m = re.search(r": (?:takes the \w+, and |takes back the \w+, and )?(?:it )?wins (?:back )?(?:a|the|two|three) (pawn|knight|bishop|rook|queen)", t)
    if not m or i == 0 or i + 1 >= len(plies):
        return t
    n = [_net(plies, i - 1, min(len(plies) - 1, i + k), plies[i]["color"]) for k in (1, 3)]
    return t if min(n) >= min(WORTH[m[1]], 3) else f"{plies[i]['san']}."


def loses(q: dict, t: str) -> str:
    """'it loses a pawn' while the evaluation falls by a rook: say that it is far more, and what goes."""
    m = re.search(r"it loses (a pawn|two pawns)\b(?!'s)", t, re.I)
    a = _best(q)
    if not m or not a:
        return t
    x, y = _cp(a["eval"], q["color"]), _cp(q.get("eval_after"), q["color"])
    if x is None or y is None or x - y < 350:
        return t
    ln = next((x_ for x_ in q.get("lines", []) if x_["kind"] == "refutation"), {"moves": []})
    big = next((z["note"].split(",")[0] for z in ln["moves"][1::2] if re.match(r"wins (the|a) (rook|queen|knight|bishop)|promotes|traps", z.get("note", ""))), "")
    return t.replace(m[0], m[0][:3] + f"loses far more than {m[1]}" + (f" ({ln['moves'][next(k for k, z in enumerate(ln['moves']) if z.get('note', '').startswith(big))]['san']} {big})" if big else ""), 1)


UNIT = {1: "a pawn", 2: "two pawns' worth of material", 3: "a piece", 4: "a piece and a pawn", 5: "a rook", 6: "a rook and more", 7: "a rook and more", 8: "a queen", 9: "a queen"}


def one_loss(q: dict, t: str) -> str:
    """The material lost is counted once, at the end of the punishing line, and said the same way everywhere."""
    m = re.search(r"\bit loses ((?:a|the|two|three|\d+) (?:pawns?' worth of material|pawns?|knight|bishop|rook|queen|exchange)[^:;.(]*)", t)
    ln = next((x for x in q.get("lines", []) if x["kind"] == "refutation"), None)
    if not m or not ln or len(ln["moves"]) < 3:
        return t
    from .material import outcome
    net = outcome(ln["start"], [x["uci"] for x in ln["moves"]], q["color"] != "w").net
    w = m[1].split(" for ")
    val = lambda s: sum(WORTH.get(k, 0) * {"two": 2, "three": 3}.get(n, int(n) if n.isdigit() else 1)
                        for n, k in re.findall(r"(a|the|two|three|\d+) (pawn|knight|bishop|rook|queen)", s)) + (2 if "exchange" in s else 0)
    said = val(w[0]) - (val(w[1]) if len(w) > 1 else 0)
    x = chess.Board(ln["start"])                               # the first piece that is taken for nothing is the one to name
    for k, z in enumerate(ln["moves"][:6]):
        u = chess.Move.from_uci(z["uci"])
        if u not in x.legal_moves:
            break
        v = x.piece_type_at(u.to_square)
        if x.turn != (q["color"] == "w") and v in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            nx = ln["moves"][k + 1]["uci"] if k + 1 < len(ln["moves"]) else ""
            if nx[2:4] != z["uci"][2:4] and WORTH[chess.piece_name(v)] >= said + 2 and net >= 2 and len(w) == 1:
                return t.replace(m[0].rstrip(), f"it loses a {chess.piece_name(v)}", 1)
            break
        x.push(u)
    if net <= 0 or abs(said - net) <= 1:
        return t
    return re.sub(re.escape(m[0].rstrip()) + r"(?: \(a rook for a minor piece\))?", f"it loses {UNIT.get(min(net, 9))}", t, count=1)


def pawn_ending(q: dict, t: str) -> str:
    if "goes into a pawn ending that is lost" not in t:
        return t
    b = chess.Board(q["fen"])
    if any(b.pieces(k, c) for k in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN) for c in (True, False)):
        return t
    return t.replace("it goes into a pawn ending that is lost", "it loses the pawn ending").replace("goes into a pawn ending that is lost", "loses the pawn ending")


def long_run(plies: list, i: int, t: str) -> str:
    """'in the long run it leaves Black with an isolated pawn on the c-file' must be seen in the game itself within the next moves;
    a piece that 'settles' somewhere too, unless there is no other reason."""
    k = min(i + 12, len(plies) - 1)
    if k - i < 4 or "n the long run" not in t:
        return t
    late = [chess.Board(plies[j]["fen"]) for j in range(i + 3, k + 1)]
    m = re.search(r"it (?:gives|leaves) (White|Black) (?:with )?(an isolated pawn|doubled pawns|a passed pawn) on the ([a-h])-file", t)
    if m:
        c, f = m[1] == "White", "abcdefgh".index(m[3])
        on = lambda b: [p for p in b.pieces(chess.PAWN, c) if chess.square_file(p) == f]
        sides = lambda b: any(abs(chess.square_file(p) - f) == 1 for p in b.pieces(chess.PAWN, c))
        ok = {"an isolated pawn": lambda b: on(b) and not sides(b), "doubled pawns": lambda b: len(on(b)) > 1, "a passed pawn": lambda b: any(passed(b, p, c) for p in on(b))}[m[2]]
        seen = any(ok(b) for b in late)
    else:
        m = re.search(r"it lets (White|Black)'s (knight|bishop|rook) (?:settle on ([a-h][1-8])|reach the 7th rank)", t)
        if not m:
            return t
        c, pt = m[1] == "White", {"knight": chess.KNIGHT, "bishop": chess.BISHOP, "rook": chess.ROOK}[m[2]]
        seen = any(b.piece_at(chess.parse_square(m[3])) == chess.Piece(pt, c) if m[3] else any(chess.square_rank(s) == (6 if c else 1) for s in b.pieces(pt, c)) for b in late)
    if seen:
        return t
    x = re.sub(r"[Ii]n the long run [^;]*?(?:; |(?=\.(?:\s|$)))", "", t, count=1).replace("; .", ".")
    if m[0].startswith("it lets") and not re.search(r"it (?:allows|loses|leaves|takes|does not)|better: ", x):
        return t
    return x[:1].upper() + x[1:] if t[:1].isupper() and not re.match(r"[a-h][1-8x]", x) else x


def walks_in(q: dict, t: str) -> str:
    """'the king can walk in there (d3-c2-b3)': only if the punishing line really brings the king to that square."""
    m = re.search(r"it takes away the pawn guard of ([^;]*?), and the (?:white|black) king can walk in there \(([a-h1-8-]+)\)", t, re.I)
    if not m:
        return t
    to = m[2].split("-")[-1]
    ln = next((x["moves"] for x in q.get("lines", []) if x["kind"] == "refutation"), [])
    if any(x["san"].startswith("K") and x["uci"][2:4] == to for x in ln[1::2]):
        return t
    from .line_notes import critical
    c = critical(q, False, "", most=2)
    a = _best(q)
    r = (c or (f"{a['san']} was clearly better" if a else "it makes the position worse"))
    r = r[:1].upper() + r[1:] if m[0][0].isupper() else r
    return t.replace(m[0], r, 1)


def sequence(plies: list, t: str) -> str:
    """A praised line stops before the first move that was itself a mistake."""
    m = re.search(r"(starts (?:a|the) sequence [^(]*)\(([^)]*)\)", t)
    if not m:
        return t
    keep, bad = [], {f"{q['num']}{q['san']}" for q in plies if q.get("cls") in BAD}
    num = ""
    for w in m[2].split():
        r = re.match(r"(\d+\.+)(\S+)$", w)
        full = w if r else None
        if r:
            num = r[1]
        else:
            full = f"{num.rstrip('.')}...{w}"
        if full in bad:
            break
        keep.append(w)
    return t.replace(m[2], " ".join(keep), 1) if len(keep) >= 2 else t.replace(f" ({m[2]})", "", 1)


def same_reply(q: dict, t: str) -> str:
    """'it allows M' is no reason when M is also the answer to the better move; 'X was better: attacks Y' only if Y was not attacked already."""
    ls = {x["kind"]: x["moves"] for x in q.get("lines", []) if x["kind"] in ("best", "refutation")}
    r, b = ls.get("refutation") or [], ls.get("best") or []
    if len(r) > 1 and len(b) > 1 and r[1]["uci"] == b[1]["uci"]:
        s = re.escape(r[1]["san"])
        t = re.sub(rf"(?i)it allows {s}(?: \([^)]*\))?(?:, and \w+ is then [^;.]*)?(?:; {s} [^;.]*)?; (\S)", lambda m: m[1], t)
    m = re.search(r"was (?:clearly )?better: attacks the (\w+) on ([a-h][1-8])", t)
    if m and b:
        x = chess.Board(q["fen"])
        mv = chess.Move.from_uci(b[0]["uci"])
        if mv in x.legal_moves:
            was = mv.from_square in x.attackers(x.turn, chess.parse_square(m[2]))
            if was:
                t = t.replace(m[0], m[0].split(":")[0], 1)
    m = re.search(r"was (?:clearly )?better: (?:it )?((?:defends|protects|guards|attacks) [^;.]*)", t)
    if m:
        from .move_order import fits_both
        if fits_both(q, m[1]):                                  # both moves do that: no reason
            t = t.replace(m[0], m[0].split(":")[0], 1)
    return t


def at_once(q: dict, t: str) -> str:
    """A big, immediate loss is explained by what happens at once, not by the long run."""
    if float(q.get("loss") or 0) < 15 or "in the long run it" not in t:
        return t
    from .line_notes import critical
    c = critical(q, False, "", most=2)
    if not c:
        return t
    t = re.sub(r"in the long run it (?:[^;(.]|\([^)]*\))*(?:; )?", "", t, count=1)
    return t if c in t or "Critical" in t else re.sub(r"[;.\s]*$", "", t) + ("; " if not re.search(r": *$", t) else " ") + c + "."


def lever(q: dict, t: str) -> str:
    if not re.search(r": a pawn break\.$", t):
        return t
    b = chess.Board(q["fen"])
    hit = [s for s in chess.SquareSet(chess.BB_PAWN_ATTACKS[b.turn][chess.parse_square(q["uci"][2:4])]) if b.piece_at(s) == chess.Piece(chess.PAWN, not b.turn)]
    return t if hit else f"{q['san']}."


def even_trade(q: dict, t: str) -> str:
    """'it allows Bxe4' when Bxe4 is just answered by a recapture: name the move that really hurts, later in the line."""
    ln = next((x for x in q.get("lines", []) if x["kind"] == "refutation"), None)
    if not ln or len(ln["moves"]) < 5:
        return t
    m = ln["moves"]
    r = re.escape(m[1]["san"])
    k = re.search(rf"it allows {r}, and (White|Black) is then ([^;.]*)", t, re.I)
    if not k or "x" not in m[1]["san"] or m[2]["uci"][2:4] != m[1]["uci"][2:4] or not m[3].get("note"):
        return t
    b = chess.Board(ln["start"])
    n = lambda j: f"{b.fullmove_number + (j + (0 if b.turn else 1)) // 2}{'.' if (j % 2 == 0) == b.turn else '...'}{m[j]['san']}"
    lead = "After" if k[0][0].isupper() else "after"
    said = re.escape(m[3]["note"])
    t = re.sub(rf"; after [^:;]*: [^;]*?{said}(?=[.;])", "", t)          # the same point, said a second time
    return t.replace(k[0], f"{lead} {n(1)} {m[2]['san']}, {n(3)} {m[3]['note']}, and {k[1]} is {k[2]}", 1)


def stops(plies: list, i: int, t: str) -> str:
    """'it stops X': X must be good for the opponent if the move is not played, and no longer his best answer after it."""
    m = re.search(r": (?:it )?stops (\S+?)(?: \([^)]*\)|,|\.|$)", t)
    if not m or m[1] in ("the", "guarding"):
        return t
    q = plies[i]
    if i + 1 < len(plies):
        a = _best(plies[i + 1])
        if a and a["san"].rstrip("+#") == m[1].rstrip("+#"):
            return f"{q['san']}."
    from .engine import quick_here
    b = chess.Board(q["fen"])
    now = (q.get("eval") or {}).get("cp")
    if now is None or b.is_check():
        return t
    b.turn, b.ep_square = not b.turn, None
    try:
        b.push_san(m[1].rstrip("+#"))
    except ValueError:
        return f"{q['san']}."
    then = quick_here([b.fen()], depth=12)[0]
    gain = (now - then) if q["color"] == "w" else (then - now)
    return t if gain >= 120 else f"{q['san']}."


def castling(q: dict, t: str) -> str:
    """A king move that gives up castling says just that."""
    if not q["san"].startswith("K"):
        return t
    b = chess.Board(q["fen"])
    t2 = re.sub(r" ?\(later K\w+ is needed, and the king can no longer castle\)", "", t)
    if t2 != t and b.has_castling_rights(b.turn):
        t2 = re.sub(r"it allows \S+?(?=[;,.]|$)", "it gives up castling", t2, count=1, flags=re.I)
    return t2


def also_fine(q: dict, better: str | None) -> str:
    """Other moves within a third of a pawn, the simplest one first: the player need not find the engine's favourite."""
    al = q.get("alternatives") or []
    if len(al) < 2 or not better:
        return ""
    w = lambda a: a["eval"]["wp"] if q["color"] == "w" else 100 - a["eval"]["wp"]
    ok = [a["san"] for a in al[1:] if w(al[0]) - w(a) <= 3 and a["san"] not in (q["san"], better)]
    ok.sort(key=lambda s: not s.startswith("O-O"))
    if not ok:
        return ""
    if ok[0].startswith("O-O"):
        return f"Simply castling ({ok[0]}) was a good alternative."
    return f"{' and '.join(ok[:2])} {'was a good alternative' if len(ok[:2]) == 1 else 'were good alternatives'}."


def polish(q: dict, t: str) -> str:
    """The same facts in better words; a reason that also holds for the move played is no reason."""
    t = re.sub(r"([Ii]t allows) (\S+); \2 (\w+s\b[^;.]*)", r"\1 \2, which \3", t)
    best = next((x["moves"] for x in q.get("lines", []) if x["kind"] == "best"), [])
    for z in best[1:4:2] if re.search(r"was (?:clearly )?better|was more precise", t) else ():     # the same answer comes after the better move too
        t = re.sub(r"[Ii]t allows " + re.escape(z["san"]) + r"(?: \([^)]*\))?(?:, and [^;.]*|, which [^;.]*)?; ", "", t)
    # the better move prepares the very move that was played
    t = re.sub(r"(?:[Tt]he (?:pawn )?move )?(\S+) was (?:clearly )?better(?: \([^)]*\))?: threatens " + re.escape(q["san"]) + r"[^.;]*",
               lambda m: f"too early: {m[1]} first, and then {q['san']} is a real threat", t)
    # the move in brackets is the same one, or one that comes later
    t = re.sub(r"(it (?:allows|misses) (" + SAN + r"), which wins [^;.(]*)\(\2 (\w+s\b)", r"\1(it \3", t)
    t = re.sub(r"(?<![\w(])(" + SAN + r") \((" + SAN + r") (forks|pins|attacks|opens|wins|takes|traps|gives|threatens|pulls|unpins|discovers|deflects)\b",
               lambda m: f"{m[1]} (it {m[3]}" if m[1].rstrip("+#") == m[2].rstrip("+#") else f"{m[1]} (then {m[2]} {m[3]}", t)
    t = re.sub(r"(was (?:clearly )?better(?: \([^)]*\))?|was a little more precise): (?:check|gains a little space[^.;]*)(?=[.;])", r"\1", t)
    t = re.sub(r"\((attacks [^()]*?) \(((?:not defended|defended)[^()]*)\)\)", r"(\1, \2)", t)
    if re.search(r"the position (?:is already lost; nothing changes that|stays lost whatever is played)", t):
        a = _best(q)                                           # nothing to learn from it
        return f"{q['san']}{q.get('symbol') or ''}: {a['san']} was better, but the position was already lost." if q.get("cls") in BAD and a and a["san"] != q["san"] else f"{q['san']}."
    al = (q.get("alternatives") or [{}])[0].get("uci") or ""
    if al[:2] == q["uci"][:2]:
        t = re.sub(r"(was (?:clearly )?better|more precise): moves the attacked \w+ to safety", r"\1", t)
    t = re.sub(r"it sends the (\w+) [a-h1-8-]+ on the ([a-h])-file, which opens in the line", r"puts the \1 on the \2-file, which opens in the line", t)
    return re.sub(r"^(\S+): it sends the \w+ [a-h1-8-]+(?=[.;])(; )?", lambda m: f"{m[1]}: " if m[2] else m[1], t)


def apply(g: dict, views: list) -> None:
    plies, once = g["plies"], set()
    for i, q in enumerate(plies):
        q.pop("slip", None)
        t = q.get("short") or f"{q['san']}."
        for f in (lambda x: wins(q, x), lambda x: future(plies, i, x), lambda x: near(q, x), lambda x: prepares(q, x), lambda x: lever(q, x), lambda x: loses(q, x),
                  lambda x: same_reply(q, x), lambda x: at_once(q, x), lambda x: one_loss(q, x), lambda x: pawn_ending(q, x),
                  lambda x: walks_in(q, x), lambda x: sequence(plies, x), lambda x: even_trade(q, x), lambda x: castling(q, x), lambda x: stops(plies, i, x), lambda x: long_run(plies, i, x), lambda x: x.replace("##", "#")):
            t = f(t)
        c = q["color"]
        if q.get("cls") not in BAD:
            t = really_won(plies, i, attacks(q, t))
            a, d = _best(q), None
            x, y = _cp((a or {}).get("eval"), c), _cp(q.get("eval_after"), c)
            lost = x is not None and y is not None and x - y >= 150 or (y is None and (_mate(q.get("eval_after"), c) or 0) < 0)
            mt, mn = _mate((a or {}).get("eval"), c), _mate(q.get("eval_after"), c)
            mated = mn is not None and -5 <= mn < 0 and not (mt and mt < 0)
            if a and a.get("san") != q["san"] and lost and not mated:
                d = dropped(q)
            if d:
                q["slip"] = True
                t = f"{q['san']}: {d[1]}; {a['san']} was better" + (", although the position was already lost." if (x is not None and x < -400) else ", but the win is not in danger." if y is not None and y > 400 else ".")
            elif a and a.get("san") != q["san"] and "#" not in q["san"]:
                if mt and 0 < mt <= 4 and (mt == 1 or not (mn and mn > 0)):
                    q["slip"] = True
                    t = f"{q['san']}: there was a forced mate with {a['san']} ({'mate in one' if mt == 1 else f'mate in {mt}'})."
                elif mated:
                    q["slip"] = True
                    nx = _best(plies[i + 1]) if i + 1 < len(plies) else None
                    how = f" ({plies[i + 1]['num']}{nx['san']})" if nx and _mate(nx.get("eval"), "b" if c == "w" else "w") == -mn else ""
                    t = f"{q['san']}: allows {'mate in one' if mn == -1 else f'a forced mate in {-mn}'}{how}; {a['san']} held out longer."
                    if q.get("cls") in ("best", "good"):
                        q["cls"] = "inaccuracy"                    # a "Good" badge next to "allows a forced mate" contradicts itself
                elif i and plies[i - 1].get("cls") in ("mistake", "blunder") and x is not None and y is not None and x - y >= 60 and x - y >= 0.5 * abs(x) and x > 30:
                    pv = plies[i - 1]
                    t = f"{q['san']}: does not punish {pv['num']}{pv['san']}; {a['san']} was the move."
        r = re.search(r": (the mate can no longer be stopped|keeps the forced mate going|the pawn can no longer be stopped)\.$", t)
        if r:
            t = t if (c, r[1]) not in once else f"{q['san']}."     # said once
            once.add((c, r[1]))
        b_ = _best(q)
        if q.get("cls") in ("inaccuracy", "mistake", "blunder") and b_ and b_.get("san") != q["san"] and re.fullmatch(r"\S+\.", t.strip()):
            t = f"{q['san']}: {'not the most precise' if q.get('cls') == 'inaccuracy' else 'this costs a lot'}; {b_['san']} was better."   # never a mark without a word
        q["short"] = t = polish(q, t)
        x, y = _cp((_best(q) or {}).get("eval"), c), _cp(q.get("eval_after"), c)
        r = re.search(r"(Better was \S+?), which wins ([^.(]*)", q.get("text") or "")
        if r and x is not None and y is not None:
            val = max([WORTH[k] for k in WORTH if k in r[2].split(" for ")[0]] or [1]) - (max([WORTH[k] for k in WORTH if k in r[2].split(" for ")[1]] or [0]) if " for " in r[2] else 0)
            if x - y < 60 * max(1, val):
                q["text"] = q["text"].replace(r[0], r[1])
        for v in views:
            for m in v["moments"]:
                if m.get("idx") == i:
                    m["text"] = at_once(q, same_reply(q, loses(q, future(plies, i, wins(q, m["text"])))))
                    m["text"] = long_run(plies, i, castling(q, even_trade(q, m["text"])))
                    if m["kind"] == "good":
                        al = q.get("alternatives") or []
                        w2 = (al[1]["eval"]["wp"] if c == "w" else 100 - al[1]["eval"]["wp"]) if len(al) > 1 else 100
                        w1 = (q.get("eval_after") or {}).get("wp", 50)
                        w1 = w1 if c == "w" else 100 - w1
                        if w1 >= 75 and w2 <= 60:
                            m["text"] += " It was the only move that kept the win."
                    else:
                        f_ = also_fine(q, m.get("better"))
                        if f_ and "good alternative" not in m["text"] and "about as good" not in m["text"] and "fine too" not in m["text"]:
                            m["text"] = m["text"].rstrip() + " " + f_
                    m["text"] = sequence(plies, walks_in(q, pawn_ending(q, one_loss(q, m["text"].replace("It loses", "it loses", 1)))))
                    m["text"] = polish(q, (m["text"][:1].upper() + m["text"][1:]).replace("##", "#"))
                    cr = m.get("critical") or ""
                    core = lambda t: re.sub(r"\W+", " ", t.lower())
                    if cr and any(len(x) > 12 and core(x) in core(m["text"]) for x in (cr, cr.split(": ", 1)[-1])):
                        m.pop("critical")                      # it became the reason itself
    for v in views:
        # a plan for the side that is losing on the board is no help
        keep = []
        for e in v.get("endgame_types") or []:
            w = (plies[min(len(plies) - 1, e.get("idx", 0) + 2)].get("eval_after") or {}).get("wp", 50)
            if not (e.get("stronger") == "White" and w < 35 or e.get("stronger") == "Black" and w > 65):
                keep.append(e)
        v["endgame_types"] = keep
        for side in list((v.get("lessons") or {})):
            v["lessons"][side] = [x for x in v["lessons"][side] if not ("Before trading the last pieces" in x["text"] and "loses the pawn ending" in x["text"])]
