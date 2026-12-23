"""Plans for both sides in quiet stretches, and what became of them.

A plan is something the engine wants again and again: for every position of a quiet stretch its best line is read, and
each piece is followed to the square where it ends up. A destination that comes back from several different positions is
a plan; one that shows up once is just a move. Each plan gets a reason that can be checked on the board (no reason: it is
not shown), and is compared with what the player really did.
"""
from __future__ import annotations

import re
from collections import defaultdict

import chess

from .basics import fl, sn
from .long_view import _rk, _safe_from_pawns, _weak
from .positional import PN, _passed

BAD = ("mistake", "blunder")


def windows(plies: list, first: int = 12, least: int = 8, most: int = 18) -> list:
    """Quiet stretches [i, j): no mistake or blunder, the game still open, at most a few captures."""
    out, i, n = [], first, len(plies)
    wp = lambda k: (plies[k].get("eval") or {}).get("wp", 50)
    ok = lambda k: plies[k].get("cls") not in BAD and 20 <= wp(k) <= 80 and plies[k].get("pv") and not plies[k].get("theory_only")
    while i < n:
        if not ok(i) or plies[i].get("cls") == "book":
            i += 1
            continue
        j = i
        while j < n and ok(j) and j - i < most:
            j += 1
        # a stretch full of exchanges is no quiet play
        caps = sum("x" in plies[k]["san"] for k in range(i, j))
        checks = sum("+" in plies[k]["san"] for k in range(i, j))
        if j - i >= least and caps <= (j - i) * 0.3 and checks <= 1:
            out.append((i, j))
            i = j
        else:
            i = max(i + 1, j if j - i < least else i + 4)
    return out


def _origin(boards: list, moves: list, i: int, j: int) -> list:
    """For each ply in [i, j]: {square now: square at ply i} for the pieces that are still there."""
    cur = {s: s for s in boards[i].piece_map()}
    out = [dict(cur)]
    for k in range(i, j):
        b, m = boards[k], moves[k]
        if b.is_en_passant(m):
            cur.pop(m.to_square + (-8 if b.turn else 8), None)
        o = cur.pop(m.from_square, None)
        cur[m.to_square] = o
        if b.is_castling(m):
            r = chess.square_rank(m.from_square)
            a, z = (chess.square(7, r), chess.square(5, r)) if fl(m.to_square) == 6 else (chess.square(0, r), chess.square(3, r))
            cur[z] = cur.pop(a, None)
        out.append(dict(cur))
    return out


def _reason(b: chess.Board, frm: int, to: int, c: bool) -> tuple[str, int]:
    """Why the piece on frm belongs on to (weight 0: no good reason)."""
    pt = b.piece_type_at(frm)
    x = b.copy(stack=False)
    x.remove_piece_at(frm)
    x.set_piece_at(to, chess.Piece(pt, c))
    f = fl(to)
    foe = [p for p in x.pieces(chess.PAWN, not c)]
    weak = {p: k for p, k in _weak(x, not c).items() if k == "isolated" or not any(q in x.pieces(chess.PAWN, not c) for q in x.attackers(not c, p))}
    if pt == chess.PAWN:
        if _passed(b, frm):
            return "to bring the passed pawn closer to promotion", 5
        hit = [p for p in foe if p in x.attacks(to)]
        if hit:
            h = min(hit, key=lambda p: abs(fl(p) - 3.5))
            return f"to challenge the pawn on {sn(h)} and open a file", 5
        ek = b.king(not c)
        if ek is not None and fl(ek) not in (3, 4) and f not in (3, 4) and _rk(ek, not c) <= 2 and abs(fl(ek) - f) <= 1 and _rk(to, c) >= 4 and b.pieces(chess.QUEEN, c):
            return "to go at the enemy king with the pawns", 4
        step = to + (8 if c else -8)
        direct = _rk(frm, c) == 2 and abs(step - frm) == 16      # it could go there in one move
        if 0 <= step < 64 and x.piece_at(step) is None and not direct and any(p in chess.SquareSet(chess.BB_PAWN_ATTACKS[c][step]) for p in foe):
            return f"to prepare the pawn break {sn(step)}", 3
        if _rk(to, c) == 5 and 1 <= f <= 6:
            return "to gain space", 3
        return "", 0
    if pt == chess.KING:
        if b.queens:
            return "", 0
        cen = lambda s: max(abs(fl(s) - 3.5), abs(chess.square_rank(s) - 3.5))
        near = [p for p in weak if chess.square_distance(to, p) <= 2 < chess.square_distance(frm, p)]
        if near:
            return f"to attack the pawn on {sn(near[0])}", 5
        pas = [p for p in foe if _passed(x, p) and chess.square_distance(to, p) <= 2 < chess.square_distance(frm, p)]
        if pas:
            return f"to stop the passed pawn on {sn(pas[0])}", 5
        return ("to bring the king into play", 4) if cen(to) < cen(frm) or _rk(to, c) > _rk(frm, c) + 1 else ("", 0)
    if pt == chess.ROOK:
        own = [p for p in x.pieces(chess.PAWN, c) if fl(p) == f]
        if _rk(to, c) == 7 and _rk(frm, c) != 7:
            return "to get a rook to the 7th rank", 5
        pas = [p for p in own if _passed(x, p) and _rk(p, c) > _rk(to, c)]
        if pas and f != fl(frm):
            return f"to stand behind the passed pawn on {sn(pas[0])}", 5
        if f == fl(frm):
            return "", 0
        tg = [p for p in weak if fl(p) == f and not own]
        if tg:
            return f"to attack the weak pawn on {sn(tg[0])}", 5
        if not own:
            return (f"to take the open {chess.FILE_NAMES[f]}-file" if not any(fl(p) == f for p in foe) else f"to use the half-open {chess.FILE_NAMES[f]}-file"), 4
        return "", 0
    hit = [p for p in weak if p in x.attacks(to) and p not in b.attacks(frm)]
    if pt in (chess.KNIGHT, chess.BISHOP):
        blk = to + (8 if c else -8)
        if 0 <= blk < 64 and blk in foe and _passed(x, blk):
            return f"to block the passed pawn on {sn(blk)}", 5
        if _safe_from_pawns(x, to, c) and 4 <= _rk(to, c) <= 6 and x.is_attacked_by(c, to) and 1 <= f <= 6:
            return "where no pawn can attack it", 5
        if hit:
            return f"to attack the weak pawn on {sn(hit[0])}", 4
        if _rk(frm, c) == 1 and _rk(to, c) > 1:
            return "to bring it into play", 3
        if x.attackers(c, to) and any(x.piece_at(s) == chess.Piece(pt, not c) for s in x.attacks(to)):
            return f"to offer a trade of {PN[pt]}s", 3
        return "", 0
    if hit:
        return f"to attack the weak pawn on {sn(hit[0])}", 4
    return "", 0


def as_verb(r: str) -> str:
    """'to use the open c-file' as what a move does: 'uses the open c-file'."""
    if r.startswith("where "):
        return "goes " + r
    m = re.match(r"to (\w+) (.*)$", r)
    if not m:
        return r
    s = lambda v: "goes" if v in ("go", "stand") else v + "s"
    return f"{s(m[1])} " + re.sub(r"\band open\b", "and opens", m[2])


def key(p: dict) -> str:
    return f"{p['at']}:{p['frm']}{p['to']}"


def test(plies: list, pool, nodes: int) -> dict:
    """{plan: win-chance the first step costs}: from each position that wants the plan (at most two), the piece's next step in
    the engine's line is played at once and judged. A plan whose first step costs something is not told."""
    jobs = []
    for w in find(plies, None, 5):
        for side in ("white", "black"):
            for p in w[side]:
                if not p["at_all"]:
                    continue
                for k in sorted({p["at_all"][0], p["at_all"][len(p["at_all"]) // 2], p["at_all"][-1]}):
                    b = chess.Board(plies[k]["fen"])
                    st = p["steps"].get(k)
                    m = chess.Move.from_uci(st) if st else None
                    if m is None or m not in b.legal_moves:
                        continue
                    b.push(m)
                    if not b.is_game_over():
                        jobs.append((key(p), k, b.fen()))
    if not jobs:
        return {}
    fens = list(dict.fromkeys(f for _, _, f in jobs))
    got = dict(zip(fens, pool.analyse(fens, nodes=nodes)))
    from .review import ev
    out: dict = {}
    for kk, k, f in jobs:
        r = got.get(f)
        if not r or not r.best:
            continue
        w0, w1 = (plies[k].get("eval") or {}).get("wp", 50), ev(r.best, " w " in f)["wp"]
        d = (w0 - w1) if plies[k]["color"] == "w" else (w1 - w0)
        out[kk] = max(out.get(kk, 0.0), round(d, 1))
    return out


def castle_test(plies: list, pool, nodes: int) -> dict:
    """{ply index: win-chance castling costs} at the serious mistakes of a player who could still castle there."""
    from .review import ev
    jobs = []
    for k, q in enumerate(plies):
        if q.get("cls") not in ("inaccuracy",) + BAD or len(jobs) >= 10:
            continue
        b = chess.Board(q["fen"])
        for m in b.legal_moves:
            if b.is_castling(m):
                a = b.copy(stack=False)
                a.push(m)
                jobs.append((k, a.fen()))
    if not jobs:
        return {}
    out: dict = {}
    for (k, f), r in zip(jobs, pool.analyse([f for _, f in jobs], nodes=nodes)):
        if r and r.best:
            w0, w1 = (plies[k].get("eval") or {}).get("wp", 50), ev(r.best, " w " in f)["wp"]
            d = (w0 - w1) if plies[k]["color"] == "w" else (w1 - w0)
            out[str(k)] = min(out.get(str(k), 999), round(d, 1))
    return out


def find(plies: list, tests: dict | None = None, keep_n: int = 2) -> list:
    """[{start, end, white: [plan...], black: [plan...]}]; plan = {what, why, w, seen, done (move) or None}."""
    if len(plies) < 20:
        return []
    boards = [chess.Board(q["fen"]) for q in plies]
    last = boards[-1].copy(stack=False)
    moves = [chess.Move.from_uci(q["uci"]) for q in plies]
    last.push(moves[-1])
    boards.append(last)
    out = []
    for i, j in windows(plies):
        end = min(len(plies), j + 6)
        org = _origin(boards, moves, i, end)
        votes, step = {True: defaultdict(set), False: defaultdict(set)}, {}
        for k in range(i, j):
            here = dict(org[k - i])
            x = boards[k].copy(stack=False)
            goes = {}
            for u in plies[k]["pv"]:
                m = chess.Move.from_uci(u)
                if m not in x.legal_moves:
                    break
                o = here.pop(m.from_square, None)
                if o is not None and x.turn == boards[k].turn:
                    step.setdefault((o, k), u)              # the piece's first step from this position
                here.pop(m.to_square, None)
                here[m.to_square] = o
                if o is not None and not x.is_capture(m):
                    goes[o] = (x.turn, m.to_square)
                elif o is not None:
                    goes.pop(o, None)                      # ended in an exchange: a tactic, not a plan
                x.push(m)
            alive = {o for o in here.values() if o is not None}
            for o, (c, t) in goes.items():
                if o in alive and t != o:
                    votes[c][(o, t)].add(k)
        w = dict(start=i, end=j, white=[], black=[])
        for c in (True, False):
            cand = []
            for (o, t), ks in votes[c].items():
                # wanted from at least three positions, spread over the stretch: not one line seen twice
                if len(ks) < 3 or max(ks) - min(ks) < 3:
                    continue
                k0 = min(ks)
                fr = next((s for s, oo in org[k0 - i].items() if oo == o), None)
                if fr is None or boards[k0].piece_at(fr) is None or fr == t or boards[k0].color_at(fr) != c:
                    continue
                why, wt = _reason(boards[k0], fr, t, c)
                if not wt:
                    continue
                pt = boards[k0].piece_type_at(fr)
                done = next((k for k in range(k0, end) if moves[k].to_square == t and org[k - i].get(moves[k].from_square) == o), None)
                what = (f"the pawn to {sn(t)}" if pt == chess.PAWN else f"the {PN[pt]} from {sn(fr)} to {sn(t)}")
                if done is not None:
                    # praised only if nothing on the way there was a mistake, and a prepared break really came
                    way = [q for q in range(k0, done + 1) if org[q - i].get(moves[q].from_square) == o]
                    if any(plies[q].get("cls") in ("inaccuracy",) + BAD for q in way):
                        continue
                    pb = re.search(r"pawn break ([a-h][1-8])", why)
                    if pb and not any(moves[q].to_square == chess.parse_square(pb[1]) and boards[q].turn == c for q in range(done, min(len(plies), done + 16))):
                        continue
                cost = (tests or {}).get(f"{k0}:{sn(fr)}{sn(t)}")
                if tests is not None and (cost is None or cost > 3):
                    continue
                own = [q for q in sorted(ks) if boards[q].turn == c]
                cand.append(dict(at_all=own, steps={q: step[(o, q)] for q in own if (o, q) in step}, what=what, why=why, w=wt, seen=len(ks), done=None if done is None else f"{plies[done]['num']}{plies[done]['san']}",
                                 done_idx=done, piece=o, to=sn(t), frm=sn(fr), at=k0))
            cand.sort(key=lambda p: (-(p["w"] + min(p["seen"], 8) / 2), p["at"]))
            used, keep = set(), []
            for p in cand:
                if p["piece"] in used or any(p["why"] == q["why"] for q in keep):
                    continue
                used.add(p["piece"])
                keep.append(p)
            w["white" if c else "black"] = keep[:keep_n]
        if w["white"] or w["black"]:
            out.append(w)
    return out

