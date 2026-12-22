"""Last check before the text goes out: statements that the board, the evaluation or the game itself contradicts are
corrected or dropped, and moves that lose a piece are named also in positions where the result no longer changes."""
from __future__ import annotations

import re

import chess

from .positional import PN, VAL
from .tactic_words import see_square

WORTH = {"pawn": 1, "knight": 3, "bishop": 3, "rook": 5, "queen": 9}
BAD = ("inaccuracy", "mistake", "blunder")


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
            return f"misses {m.group(1)}, which forces mate" + ("" if "(" not in m.group(3) else "")
        x, y = _cp(a["eval"], c), _cp(q.get("eval_after"), c)
        if x is None or y is None:
            return m.group(0)
        val = sum(WORTH.get(w, 0) * (2 if n == "two" else 3 if n == "three" else 1)
                  for n, w in re.findall(r"(a|the|two|three)? ?(pawn|knight|bishop|rook|queen)s?", m.group(2).split(" for ")[0]))
        back = sum(WORTH.get(w, 0) for w in re.findall(r"(pawn|knight|bishop|rook|queen)", m.group(2).split(" for ")[1])) if " for " in m.group(2) else 0
        need = 60 * max(1, val - back)
        if x - y >= need or (abs(x) > 700 and abs(y) > 500):
            return m.group(0)
        return f"misses {m.group(1)}, which was clearly better"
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


def apply(g: dict, views: list) -> None:
    plies = g["plies"]
    for i, q in enumerate(plies):
        q.pop("slip", None)
        t = q.get("short") or f"{q['san']}."
        for f in (lambda x: wins(q, x), lambda x: future(plies, i, x), lambda x: near(q, x), lambda x: prepares(q, x)):
            t = f(t)
        c = q["color"]
        if q.get("cls") not in BAD:
            t = attacks(q, t)
            a, d = _best(q), None
            x, y = _cp((a or {}).get("eval"), c), _cp(q.get("eval_after"), c)
            lost = x is not None and y is not None and x - y >= 150 or (y is None and (_mate(q.get("eval_after"), c) or 0) < 0)
            if a and a.get("san") != q["san"] and lost:
                d = dropped(q)
            if d:
                q["slip"] = True
                t = f"{q['san']}: {d[1]}; {a['san']} was better" + (", although the position was already lost." if (x is not None and x < -400) else ", but the win is not in danger." if y is not None and y > 400 else ".")
            elif a and a.get("san") != q["san"] and "#" not in q["san"]:
                mt, mn = _mate(a["eval"], c), _mate(q.get("eval_after"), c)
                if mt and 0 < mt <= 4 and not (mn and mn > 0):
                    q["slip"] = True
                    t = f"{q['san']}: there was a forced mate with {a['san']} ({'mate in one' if mt == 1 else f'mate in {mt}'})."
        q["short"] = t
        for v in views:
            for m in v["moments"]:
                if m.get("idx") == i:
                    m["text"] = future(plies, i, wins(q, m["text"]))
    for v in views:
        for L in (v.get("lessons") or {}).values():
            for x in L:
                m = re.search(r"Example, (\d+\.+)(\S+): ", x["text"])
                q = next((q for q in plies if m and q["num"] == m[1] and q["san"] == m[2].rstrip(":")), None)
                if q:
                    x["text"] = wins(q, x["text"])
