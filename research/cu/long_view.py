"""The long-term meaning of a move, read from what later happened in the game itself.

A trade, a pawn capture, a pawn advance or a piece landing on a square changes something that lasts. Each note names the
change and the later move of the game that shows it (never an engine route the players did not follow), and is only given
when the change really lasted. Nothing lasting: no note.
"""
from __future__ import annotations

import chess

from .positional import PN

SIDE = {True: "White", False: "Black"}
MINOR = (chess.KNIGHT, chess.BISHOP)
sn, fl = chess.square_name, chess.square_file


def _rk(s: int, c: bool) -> int:
    return chess.square_rank(s) + 1 if c else 8 - chess.square_rank(s)


def _dark(s: int) -> bool:
    return (fl(s) + chess.square_rank(s)) % 2 == 0


def _safe_from_pawns(b: chess.Board, s: int, c: bool) -> bool:
    """No pawn of the other side can ever attack s, where a piece of colour c stands."""
    return not any(abs(fl(p) - fl(s)) == 1 and _rk(p, c) > _rk(s, c) for p in b.pieces(chess.PAWN, not c))


def _wp(p: dict, key: str) -> float:
    return ((p.get(key) or {}).get("wp")) if (p.get(key) or {}).get("wp") is not None else 50.0


def _weak(b: chess.Board, c: bool) -> dict:
    """{square: 'isolated' | 'doubled'} for the pawns of colour c."""
    ps = list(b.pieces(chess.PAWN, c))
    fs = [fl(p) for p in ps]
    return {p: "isolated" if fl(p) - 1 not in fs and fl(p) + 1 not in fs else "doubled" for p in ps
            if (fl(p) - 1 not in fs and fl(p) + 1 not in fs) or fs.count(fl(p)) > 1}


class Game:
    def __init__(self, plies: list):
        self.p = plies
        self.b = [chess.Board(q["fen"]) for q in plies]
        last = self.b[-1].copy(stack=False)
        last.push(chess.Move.from_uci(plies[-1]["uci"]))
        self.b.append(last)                                 # b[i]: before ply i; b[i + 1]: after it
        self.m = [chess.Move.from_uci(q["uci"]) for q in plies]

    def num(self, k: int) -> str:
        return f"{self.p[k]['num']}{self.p[k]['san']}"

    def stays(self, k: int) -> int:
        """How many plies the piece that moved at ply k stays where it went."""
        s, pc = self.m[k].to_square, self.b[k + 1].piece_at(self.m[k].to_square)
        j = k + 1
        while j < len(self.b) and self.b[j].piece_at(s) == pc:
            j += 1
        return j - k - 1

    def lands(self, i: int, c: bool, ok, within: int = 22, keep: int = 6) -> int | None:
        """The first later move of c with a minor piece to a square that no pawn can attack and where it stays."""
        for k in range(i + 1, min(len(self.p), i + 1 + within)):
            b, m = self.b[k], self.m[k]
            s = m.to_square
            if b.turn == c and b.piece_type_at(m.from_square) in MINOR and not b.is_capture(m) and 4 <= _rk(s, c) <= 6 and 1 <= fl(s) <= 6 \
                    and ok(s, b.piece_type_at(m.from_square)) and _safe_from_pawns(self.b[k + 1], s, c) and self.stays(k) >= keep:
                return k
        return None


def notes(plies: list) -> dict:
    """{ply index: (weight, text)}; text continues 'the move: ...'."""
    if len(plies) < 12:
        return {}
    g, out = Game(plies), {}

    def put(i, w, t):
        if i not in out or out[i][0] < w:
            out[i] = (w, t)

    said: set = set()                                          # one piece on one square is explained once
    n = len(plies)
    for i in range(n):
        b, m, a = g.b[i], g.m[i], g.b[i + 1]
        c = b.turn
        if not 8 <= _wp(plies[i], "eval_after") <= 92 or not 8 <= _wp(plies[i], "eval") <= 92:
            continue
        pt = b.piece_type_at(m.from_square)
        if b.is_capture(m):
            k0 = i                                              # where the exchange began
            while k0 > 0 and g.b[k0 - 1].is_capture(g.m[k0 - 1]) and g.m[k0 - 1].to_square == m.to_square:
                k0 -= 1
            goes_on = i + 1 < n and a.is_capture(g.m[i + 1]) and g.m[i + 1].to_square == m.to_square
            if not goes_on and i > k0:
                b0 = g.b[k0]
                parts, w = [], 0
                if b0.pieces(chess.QUEEN, True) and b0.pieces(chess.QUEEN, False) and not a.queens:
                    t = _majorities(a, g.b[min(n, i + 9)])
                    if t:
                        parts.append(f"the queens are off, and what counts now is {t}")
                        w = 4
                for d in (not c, c):                             # who lost a bishop, and which squares it leaves
                    for col in (True, False):
                        had = [s for s in b0.pieces(chess.BISHOP, d) if _dark(s) == col]
                        if had and not [s for s in a.pieces(chess.BISHOP, d) if _dark(s) == col] and not parts:
                            k = g.lands(i, not d, lambda s, t: _dark(s) == col and t == chess.KNIGHT)
                            if k is not None and (k, "sq") not in said:
                                said.add((k, "sq"))
                                parts.append(f"{SIDE[d]}'s {'dark' if col else 'light'}-squared bishop is gone, so {SIDE[not d]}'s knight "
                                             f"later finds a safe square on {sn(g.m[k].to_square)} ({g.num(k)})")
                                w = 6
                if pt == chess.PAWN:
                    t = _new_weak(g, i, b0, a, c)
                    if t:
                        parts.append(t)
                        w = max(w, 5)
                if parts:
                    put(i, w, "; ".join(parts[:2]))
                    continue
            if pt == chess.PAWN:
                s = m.from_square                                # the square the pawn leaves
                k = g.lands(i, c, lambda x, t: x == s)
                if k is not None and (k, "sq") not in said:
                    said.add((k, "sq"))
                    put(i, 6, f"it clears {sn(s)} for {SIDE[c]}'s {PN[g.b[k].piece_type_at(g.m[k].from_square)]}, which gets there with {g.num(k)}")
            continue
        s = m.to_square
        if pt in MINOR and 4 <= _rk(s, c) <= 6 and 1 <= fl(s) <= 6 and _safe_from_pawns(a, s, c) and a.is_attacked_by(c, s) \
                and g.stays(i) >= 6 and len(a.pieces(chess.PAWN, not c)) >= 3 and i >= 16:
            front = s + (8 if c else -8)
            blk = a.piece_at(front) == chess.Piece(chess.PAWN, not c)
            iso = blk and _weak(a, not c).get(front) == "isolated"
            put(i, 5, f"the {PN[pt]} settles on {sn(s)}, where no pawn can attack it"
                + (f", and blocks the {'isolated ' if iso else ''}pawn on {sn(front)}" if blk else ""))
        elif pt == chess.PAWN and _rk(s, c) == 5 and 2 <= fl(s) <= 5 and g.stays(i) >= 14 and i >= 6:
            sq = [x for x in a.attacks(s) if 0 <= x < 64]
            seen = [x for x in sq if any(g.b[j].piece_at(x) and g.b[j].piece_at(x).color != c and g.b[j].piece_type_at(x) in MINOR for j in range(max(0, i - 6), i + 2))]
            if not a.is_attacked_by(not c, s) or a.is_attacked_by(c, s):
                put(i, 4 if seen else 3, f"it gains space for a long time: from {sn(s)} the pawn keeps {SIDE[not c]}'s pieces off {' and '.join(sn(x) for x in sorted(sq))}")
    return out


def _majorities(b: chess.Board, later: chess.Board) -> str:
    """'White's 4 against 3 on the kingside and Black's passed c-pawn': the pawn facts that decide a queenless position."""
    from .positional import _passed
    out = []
    for c in (True, False):
        ps = [p for p in b.pieces(chess.PAWN, c) if _passed(b, p) and any(fl(x) == fl(p) and _rk(x, c) >= _rk(p, c) for x in later.pieces(chess.PAWN, c))]   # not one that falls at once
        if ps:
            out.append(f"{SIDE[c]}'s passed {' and '.join(chess.FILE_NAMES[fl(p)] for p in sorted(ps, key=fl)[:2])}-pawn{'s' if len(ps) > 1 else ''}")
            continue
        for nm, fs in (("queenside", range(0, 4)), ("kingside", range(4, 8))):
            x, y = (sum(fl(p) in fs for p in b.pieces(chess.PAWN, d)) for d in (c, not c))
            if x > y >= 1:
                out.append(f"{SIDE[c]}'s {x} pawns against {y} on the {nm}")
                break
    return " and ".join(out)


def _new_weak(g: Game, i: int, b0: chess.Board, a: chess.Board, c: bool) -> str:
    """A pawn takes back and is now weak: only if that lasts and the opponent attacks it, or its open file is used."""
    was, now = _weak(b0, c), _weak(a, c)
    from .positional import _passed
    new = [s for s in now if s not in was and not _passed(a, s)]       # a passed pawn is an asset, not a weakness
    if not new:
        return ""
    end = min(len(g.b) - 1, i + 13)
    new = [s for s in new if g.b[min(end, i + 9)].piece_at(s) == chess.Piece(chess.PAWN, c)]
    hit = next(((s, k) for k in range(i + 1, end) for s in new if now[s] == "isolated" and g.b[k].turn != c and not g.b[k].is_capture(g.m[k]) and not g.b[k].gives_check(g.m[k]) and g.b[k + 1].piece_at(s) == chess.Piece(chess.PAWN, c)
                and g.m[k].to_square in g.b[k + 1].attackers(not c, s) and g.b[k + 1].piece_type_at(g.m[k].to_square) != chess.PAWN), None)
    f0 = fl(g.m[i].from_square)
    rook = next((k for k in range(i + 1, end) if g.b[k].turn == c and g.b[k].piece_type_at(g.m[k].from_square) == chess.ROOK and
                 fl(g.m[k].to_square) == f0 and fl(g.m[k].from_square) != f0 and g.p[k].get("cls") not in ("inaccuracy", "mistake", "blunder")), None)
    if any(fl(p) == f0 for p in a.pieces(chess.PAWN, c)):
        rook = None
    if hit:
        t = f"{SIDE[c]} now has {'an isolated' if now[hit[0]] == 'isolated' else 'a doubled'} pawn on {sn(hit[0])}, which {g.num(hit[1])} attacks"
        return t + (f"; in return the {chess.FILE_NAMES[f0]}-file is open for the rook ({g.num(rook)})" if rook is not None else "")
    if rook is not None and new:
        return (f"{SIDE[c]} accepts {'an isolated' if now[new[0]] == 'isolated' else 'a doubled'} pawn on {sn(new[0])} and gets the "
                f"{chess.FILE_NAMES[f0]}-file for the rook ({g.num(rook)})")
    return ""


def apply(g: dict, views: list, most: int = 3) -> None:
    """The notes go to the move list; the most important ones, away from the other key moments, become key moments."""
    plies = g["plies"]
    ns = notes(plies)
    for i, (w, t) in ns.items():
        p = plies[i]
        p["long"] = t
        sh = p.get("short") or f"{p['san']}."
        if p.get("cls") in ("inaccuracy", "mistake", "blunder"):
            continue
        bare = ": " not in sh
        p["short"] = f"{p['san']}: {t}." if bare or w >= 5 else sh.rstrip(".") + f"; {t}."
    for v in views:
        have = [m["idx"] for m in v["moments"] if m.get("idx") is not None]
        got = []
        for i, (w, t) in sorted(ns.items(), key=lambda kv: (-kv[1][0], kv[0])):
            if len(got) >= most or w < 4 or plies[i].get("cls") in ("inaccuracy", "mistake", "blunder") or any(abs(i - j) < 3 for j in have + got):
                continue
            got.append(i)
            p = plies[i]
            v["moments"].append(dict(ply=p["ply"], idx=i, side="White" if p["color"] == "w" else "Black", kind="plan", title=f"{p['num']}{p['san']}",
                                     text=f"Long term: {t}.", better=None, line="", rule="", cause="plan", loss=0.0, puzzle=None))
        v["moments"].sort(key=lambda m: int(m["ply"]))
