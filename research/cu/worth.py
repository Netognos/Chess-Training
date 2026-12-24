"""What every man on the board is worth now, and what each of its moves costs. Both are measured with real, short searches.

Worth: the position is searched with and without the piece, the same side to move. So a knight that wins a rook next move, or that
helps a pawn to queen, is worth a lot at once, and a piece that will be lost is worth little. The scale is the usual 1, 3, 3, 5, 9:
a man that does as much as most of its kind has that number. But the last pawn that wins an ending is worth nearly a queen: without it
the game is a draw (`decides`). Pawns get a number too. A number that jumps up and down for one single
half-move while nothing happened is noise of a short search: then the neighbours decide (`steady`).

Moves: for every legal move the evaluation after it, compared with the best move of that side. A square that looks nice but where the
move loses something elsewhere (a rook left hanging, a pawn no longer supported) is thus shown as bad, with the reply that proves it.
The side that is not to move gets the same, as if it were its turn."""
from __future__ import annotations

import math

import chess

from .basics import sn
from . import mates as MT
from .tactic_words import see_square

N, B, R, Q, K, P = chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING, chess.PAWN
NOMINAL = {P: 1, N: 3, B: 3, R: 5, Q: 9}
# what most pieces of a kind cost when they disappear, in pawns of the engine (scripts/worth_check.py --typical)
TYPICAL = {P: 1.3, N: 5.0, B: 5.4, R: 5.2, Q: 7.1}
UP = {P: 3.0, N: 1.0, B: 1.0, R: 0.8, Q: 0.45}              # how far above its usual worth a man can come: a pawn about to queen most of all
CAP = 1500


def _cp(r) -> int | None:
    """Evaluation for the side to move, mate as the cap."""
    if not r or not r.best:
        return None
    x = r.best
    return (CAP if x.mate > 0 else -CAP) if x.mate is not None else max(-CAP, min(CAP, x.cp))


def _turn(b: chess.Board, t: bool) -> chess.Board:
    x = b.copy(stack=False)
    x.turn, x.ep_square = t, None
    x.castling_rights = x.clean_castling_rights()
    return x


def points(pt: int, r: float) -> float:
    """Worth in points of a man that does r times what most of its kind do; the ends are bent."""
    if r >= 1:
        return NOMINAL[pt] * (1 + UP[pt] * math.tanh((r - 1) / UP[pt]))
    return NOMINAL[pt] * max(0.0, r) ** 0.85


def _win(cp: float) -> float:
    return 100 / (1 + math.exp(-0.00368208 * cp))


def decides(w0: float, w1: float) -> tuple:
    """(points, words) of a man on which the result hangs: with it w0, without it w1 (hundredths of a pawn, its own side's view).
    Going from a win to a draw is as much as losing the queen; an ordinary pawn up or down stays below the bar."""
    d = _win(w0) - _win(w1)
    if d <= 15:
        return 0.0, ""
    res = [("won" if x >= 220 else "lost" if x <= -220 else "drawn" if abs(x) <= 90 else "") for x in (w0, w1)]
    return min(9.0, 9 * (d - 15) / 25), f"{res[0]}-{res[1]}" if all(res) and res[0] != res[1] else ""


def _shown(q: dict) -> int | None:
    e = q.get("eval") or {}
    return (CAP if e["mate"] > 0 else -CAP) if e.get("mate") is not None else e.get("cp")


def shields(b: chess.Board, s: int) -> bool:
    """Does the man on s only stand in a line or guard a man that is attacked? Then the number says something about that man, not about this one."""
    c = b.color_at(s)
    if b.attackers(not c, s) and not b.attackers(c, s) or any(b.piece_type_at(q) not in (P, K) for q in b.attacks(s) & chess.SquareSet(b.occupied_co[not c])):
        return True                                            # it falls next move, or it takes something: a matter of one move, not of the pawn
    x = b.copy(stack=False)
    x.remove_piece_at(s)
    own = chess.SquareSet(x.occupied_co[c])
    return any(len(x.attackers(not c, q)) > len(b.attackers(not c, q)) for q in own) or any(q != s and b.piece_type_at(q) not in (P, K) and b.attackers(not c, q) for q in b.attacks(s) & own)


def raw_jobs(boards: list) -> tuple:
    """The positions that raw() needs (with and without every man) and what belongs to which."""
    fens, index, jobs = [], {}, []

    def ask(b):
        f = b.fen()
        if f not in index:
            index[f] = len(fens)
            fens.append(f)
        return index[f]

    for b in boards:
        job = {}
        for s, pc in b.piece_map().items():
            if pc.piece_type == K:
                continue
            for t in (b.turn, not b.turn):                      # the real side to move; the other one when that is not a legal position
                y, x = (b if t == b.turn else _turn(b, t)), _turn(b, t)
                x.remove_piece_at(s)
                x.castling_rights = x.clean_castling_rights()
                if y.is_valid() and x.is_valid() and any(y.legal_moves) and any(x.legal_moves):
                    job[s] = (ask(y), ask(x), t)
                    break
            else:
                x = _turn(b, not pc.color)                      # pinned and in check at once: compare across the turn, better than no number
                x.remove_piece_at(s)
                y = b
                if any(y.legal_moves) and any(x.legal_moves) and not x.was_into_check():
                    job[s] = (ask(y), ask(x), None)
            if s not in job:
                job[s] = None
        jobs.append(job)
    return fens, jobs


def raw(pool, boards: list, nodes: int, fate: list | None = None) -> list:
    """[{square: (share of the usual worth)}] for every board. fate gets [{square: decides()}] for pawns and for the last piece of a side."""
    fens, jobs = raw_jobs(boards)
    ask = [f for f in fens if not chess.Board(f).is_insufficient_material()]      # two bare kings are a draw: the engine gives no line for them
    got = dict(zip(ask, pool.analyse(ask, nodes=nodes))) if ask else {}
    e = [_cp(got[f]) if f in got else 0 for f in fens]
    out = []
    for b, job in zip(boards, jobs):
        row, ft = {}, {}
        if fate is not None:
            fate.append(ft)
        for s, z in job.items():
            if z is None:
                row[s] = 1.0
                continue
            i, j, t = z
            if e[i] is None or e[j] is None:
                row[s] = 1.0                                    # no search possible: no opinion
                continue
            c, pt = b.color_at(s), b.piece_type_at(s)
            w0 = e[i] * (1 if chess.Board(fens[i]).turn == c else -1)
            w1 = e[j] * (1 if chess.Board(fens[j]).turn == c else -1)
            r = (w0 - w1) / 100 / TYPICAL[pt]
            if t is not None and (pt == P or chess.popcount(b.occupied_co[c]) == 2) and not shields(b, s):
                ft[s] = decides(w0, w1)
            if w0 * w1 > 0:                                     # decided with and without it: the evaluation hardly moves any more
                k = max(0.0, min(1.0, (min(abs(w0), abs(w1)) - 700) / 800))
                r = (1 - k) * r + k
            row[s] = r
        out.append(row)
    return out


def steady(boards: list, moves: list, rows: list) -> list:
    """The middle of three when a man stood still, nothing was taken, and before and after agree with each other."""
    out = []
    for i, row in enumerate(rows):
        new = dict(row)
        if 0 < i < len(rows) - 1:
            m0, m1 = moves[i - 1], moves[i]
            quiet = not boards[i - 1].is_capture(m0) and not boards[i].is_capture(m1)
            for s, v in row.items():
                if quiet and s != m0.to_square and s != m1.from_square and s in rows[i - 1] and s in rows[i + 1]:
                    a, z = rows[i - 1][s], rows[i + 1][s]
                    if abs(a - z) < 0.6 and abs(v - (a + z) / 2) > abs(a - z):
                        new[s] = (a + z) / 2
        out.append(new)
    for i, row in enumerate(out):                               # pawns change slowly: the middle of five, as long as they stand still
        for s in row:
            if boards[i].piece_type_at(s) == P:
                w = [out[j][s] for j in _near(boards, i, s)]
                row[s] = max(sorted(w)[len(w) // 2], _runner(boards[i], s))
    return out


def _near(boards: list, i: int, s: int) -> list:
    """The positions up to two half-moves away in which the pawn on s stood there too and nothing was taken in between."""
    n = chess.popcount(boards[i].occupied)
    return [j for j in range(max(0, i - 2), min(len(boards), i + 3)) if boards[j].piece_at(s) == boards[i].piece_at(s) and chess.popcount(boards[j].occupied) == n]


def _runner(b: chess.Board, s: int) -> float:
    """What a passed pawn is worth at least, by its distance from promotion, unless it can be taken for nothing."""
    c = b.color_at(s)
    f, rk = chess.square_file(s), chess.square_rank(s) if c else 7 - chess.square_rank(s)
    for e in b.pieces(P, not c):
        er = chess.square_rank(e) if c else 7 - chess.square_rank(e)
        if abs(chess.square_file(e) - f) <= 1 and er > rk:
            return 0.0
    if b.attackers(not c, s) and not b.attackers(c, s):
        return 0.0
    return {6: 2.0 if b.is_attacked_by(not c, s) else 2.6, 5: 1.7, 4: 1.2}.get(rk, 0.0)


def cost_jobs(boards: list) -> tuple:
    """The positions after every legal move of both sides, what belongs to which, and where the list of each board ends."""
    fens, index, jobs, cuts = [], {}, [], [0]

    def ask(b):
        f = b.fen()
        if f not in index:
            index[f] = len(fens)
            fens.append(f)
        return index[f]

    for b in boards:
        for t in (b.turn, not b.turn):
            y = b if t == b.turn else _turn(b, t)
            job = {}
            if y.is_valid():                                    # not when the other side is in check: it cannot be skipped
                for m in y.legal_moves:
                    if m.promotion and m.promotion != Q:
                        continue
                    x = y.copy(stack=False)
                    x.push(m)
                    job[m] = -CAP * 0 if x.is_stalemate() or x.is_insufficient_material() else CAP if x.is_checkmate() else (ask(x),)
            jobs.append(job)
        cuts.append(len(fens))
    return fens, jobs, cuts


def costs(pool, boards: list, nodes: int, known: list | None = None, played: dict | None = None) -> list:
    """[{square: [[target, cost in tenths of a pawn, reply line], ...]}]: every legal move of both sides. The line only when the
    move costs something. known[i]: {uci: win for the side to move in centipawns} from the deeper search of the review."""
    fens, jobs, cuts = cost_jobs(boards)
    if getattr(pool, "own_lists", False):                       # in the app these lists are asked beforehand, one per position
        res = [r for a, z in zip(cuts, cuts[1:]) for r in pool.analyse(fens[a:z], nodes=nodes)]
    else:
        res = pool.analyse(fens, nodes=nodes) if fens else []
    # moves that look playable are searched again, longer, and those that would get a tick once more: a tick must be right
    done: set = set()
    light = nodes < 500                                         # the quick review: fewer rounds
    # the position itself, much longer: the best move must not be missed, or every other move looks harmless
    ask2 = [(n, b.fen() if n % 2 == 0 else _turn(b, not b.turn).fen()) for n, b in ((2 * i + k, b) for i, b in enumerate(boards) for k in (0, 1)) if jobs[n]]
    own_known = {n for n, _ in ask2 if n % 2 == 0 and known and known[n // 2]}
    ask2 = [x for x in ask2 if x[0] not in own_known]
    whole = {n: x for (n, _), x in zip(ask2, pool.analyse([f for _, f in ask2], nodes=16 * nodes) if ask2 else []) if _cp(x) is not None}
    for wide, most, f_own, f_other in ((150, 9, 4, 2), (45, 4, 16, 5), (45, 4, 16, 5), (45, 4, 16, 5), (99, 6, 5, 2))[:3 if light else None]:
        for own, factor in ((0, f_own), (1, f_other)):
            again = set()
            for n, job in enumerate(jobs):
                if n % 2 != own or not factor:
                    continue
                deep = (known[n // 2] if known and not own else None) or {}
                v = {z[0]: -_cp(res[z[0]]) for m, z in job.items() if isinstance(z, tuple) and _cp(res[z[0]]) is not None}
                ref = max(list(v.values()) + ([max(deep.values())] if deep else []) + ([_cp(whole[n])] if n in whole else []), default=0)
                again |= {i for i, e in [x for x in sorted(v.items(), key=lambda x: -x[1]) if x[1] >= ref - wide and x[0] not in done][:most]}
            again = sorted(again)
            for i, x in zip(again, pool.analyse([fens[i] for i in again], nodes=factor * nodes) if again else []):
                res[i] = x
            if wide < 100:
                done |= set(again)
    # the clearly bad moves of the side to move: long enough to show the real answer
    again = set()
    for n in range(0, 0 if light else len(jobs), 2):
        v = [(-_cp(res[z[0]]), z[0]) for z in jobs[n].values() if isinstance(z, tuple) and _cp(res[z[0]]) is not None]
        top = max((x for x, _ in v), default=0)
        again |= {i for x, i in v if i not in done and x < top - 90}
        near = {i for x, i in v if i in again and x >= top - 350}
        for i in near:
            again.discard(i)
        close = (close if n else set()) | near
    for some, factor in ((again, 3), (close if jobs and not light else set(), 7)):
        some = sorted(some)
        for i, x in zip(some, pool.analyse([fens[i] for i in some], nodes=factor * nodes) if some else []):
            res[i] = x
    out = []
    for n, b in enumerate(boards):
        mp: dict = {}
        for k in (0, 1):
            job = jobs[2 * n + k]
            y = b if not k else _turn(b, not b.turn)
            val, rep = {}, {}
            for m, z in job.items():
                if isinstance(z, tuple):
                    r = res[z[0]]
                    e = _cp(r)
                    if e is None:
                        continue
                    val[m], rep[m] = -e, r.best.pv[:5]
                else:
                    val[m] = z
            deep = (known[n] if known and not k else None) or {}
            if not val:
                continue
            top = max(val.values())
            mine = dict(val)                                    # the scale of these searches themselves
            w = whole.get(2 * n + k)
            if w is not None:
                m = chess.Move.from_uci(w.best.pv[0]) if w.best.pv else None
                if m in val:
                    val[m] = max(val[m], _cp(w))
                top = max(top, _cp(w))
            if deep:                                            # the deeper search knows these moves better
                low = min(deep.values()) if len(deep) > 1 else max(deep.values())
                for m in val:                                   # two searches, and the more careful one counts; no other move is better than those it named
                    val[m] = max(-CAP, deep[m.uci()] if m.uci() in deep else min(val[m], low, max(deep.values()) - (max(mine.get(x, -CAP) for x in val if x.uci() in deep) - mine[m]) if any(x.uci() in deep for x in val) else low))      # one truth: what the review says about a move counts here too
                top = max(max(val.values()), max(deep.values()))
                u, x = (played or {}).get(n, (None, 0))
                for m in val:
                    if m.uci() == u:
                        val[m] = min(top, x)
            # a move that allows a forced mate by checks is that bad, whatever a short search says
            if top > -CAP:
                look = MT.suspects(y)
                for m in val:
                    if -CAP < val[m] < CAP and (not k or val[m] >= top - 90) and (look is None or m in look):
                        x = y.copy(stack=False)
                        x.push(m)
                        z = MT.by_checks(x)
                        if z:
                            val[m], rep[m] = -CAP, [u.uci() for u in z]
                top = max(val.values())
            hang = {}                                           # what can simply be taken after the move: a lost position hides it in the evaluation
            for m in val:
                x = y.copy(stack=False)
                x.push(m)
                hang[m] = max((see_square(x, s, x.turn) for s in chess.SquareSet(x.occupied_co[y.turn]) if x.piece_type_at(s) != K and x.is_attacked_by(x.turn, s)), default=0)
            base = min((hang[m] for m, v in val.items() if v >= top - 30), default=0)
            for m, v in val.items():
                c = int(round((top - v) / 10)) if top > -CAP or v > -CAP else 0
                took = {P: 1, N: 3, B: 3, R: 5, Q: 9}.get(y.piece_type_at(m.to_square), 0)
                if c >= 5 and hang[m] - base - took >= 2:
                    c = max(c, 8 * (hang[m] - base - took))
                c = 200 if v <= -CAP < top else max(0, min(150, c))     # 200: it runs into mate
                e = [sn(m.to_square), c]
                if rep.get(m) and (c >= 4 or not k):                      # the answer, and how it goes on
                    x = y.copy(stack=False)
                    x.push(m)
                    try:
                        e.append(" ".join(x.san_and_push(chess.Move.from_uci(u)) for u in rep[m]))
                    except (ValueError, AssertionError):
                        pass
                mp.setdefault(sn(m.from_square), []).append(e)
        out.append(mp)
    return out


def _known(e: dict, sg: int) -> int:
    x = e.get("mate")
    if x is not None:
        return CAP if x == 0 or (x > 0) == (sg > 0) else -CAP      # 0: the move played gave mate
    return max(-CAP, min(CAP, sg * (e.get("cp") or 0)))


def _boards(plies: list, end_fen: str) -> list:
    return [chess.Board(q["fen"]) for q in plies] + [chess.Board(end_fen)]


def squares(plies: list, end_fen: str, pool, nodes_m: int, ks=None) -> dict:
    """{index of the position: its moves with their cost}, for some positions or all. Every position stands on its own."""
    boards = _boards(plies, end_fen)
    ks = list(range(len(boards))) if ks is None else [k for k in ks if 0 <= k < len(boards)]
    known, played = [], {}
    for j, k in enumerate(ks):
        q = plies[k] if k < len(plies) else {}
        sg = 1 if q.get("color") == "w" else -1
        known.append({x["uci"]: _known(x["eval"], sg) for x in q.get("alternatives") or [] if x.get("eval")} if q else None)
        if known[-1] and q.get("eval_after"):                   # the move that was played has the evaluation of the review: one truth
            played[j] = (q["uci"], _known(q["eval_after"], sg))
    return dict(zip(ks, costs(pool, [boards[k] for k in ks], nodes_m, known, played)))


def values(plies: list, end_fen: str, pool, nodes_v: int) -> list:
    """[{v: worth of every man, x: square of a trade that is going on}] for every position."""
    boards = _boards(plies, end_fen)
    moves = [chess.Move.from_uci(q["uci"]) for q in plies]
    fate = []
    rows = steady(boards, moves, raw(pool, boards, nodes_v, fate))
    out = []
    for i, (b, row) in enumerate(zip(boards, rows)):
        big = [min(2.0, max(0.0, r)) for s, r in row.items() if b.piece_type_at(s) != P]
        if len(big) >= 6:                                       # in some positions every piece counts for more: compare within the position
            k = max(0.8, min(1.3, sum(big) / len(big))) ** 0.8
            row = {s: r if b.piece_type_at(s) == P else r / k for s, r in row.items()}
        for pt in (N, B, R):                                    # rooks may all count for more in this position: then none of them is special
            xs = [r for s, r in row.items() if b.piece_type_at(s) == pt]
            if len(xs) >= 3:
                k = max(0.75, min(1.4, sum(xs) / len(xs))) ** 0.6
                row = {s: r / k if b.piece_type_at(s) == pt else r for s, r in row.items()}
        v, hang = {sn(s): round(points(b.piece_type_at(s), r), 1) for s, r in row.items()}, {}
        for s in fate[i]:                                       # the middle one of the neighbours, so that one short search does not decide
            z = sorted(fate[j][s] for j in _near(boards, i, s) if s in fate[j])
            x, w = z[len(z) // 2] if len(z) % 2 else z[len(z) // 2 - 1]
            men = sum(len(b.pieces(q, c)) for q in (N, B, R, Q) for c in (True, False))
            x *= max(0.0, min(1.0, (8 - men) / 4))             # with many pieces on the board no pawn decides the game
            cp = _shown(plies[i]) if i < len(plies) else None
            if cp is not None and w:                            # the words agree with the evaluation that the page shows
                cp = cp if b.color_at(s) else -cp
                w = w if {"won": cp > 150, "lost": cp < -150, "drawn": abs(cp) < 180}[w.split("-")[0]] else ""
            if x > v[sn(s)]:
                v[sn(s)] = round(x, 1)
                if x >= 4 and w:
                    hang[sn(s)] = w
        out.append(dict(v=v, hang=hang) if hang else dict(v=v))
    for i in range(1, len(out)):                                # in the middle of a trade the numbers mean nothing: keep those of before
        m = moves[i - 1]
        a = ((plies[i].get("alternatives") or [{}])[0].get("uci") or "") if i < len(plies) else ""
        if boards[i - 1].is_capture(m) and a[2:4] == sn(m.to_square) and boards[i].piece_type_at(m.to_square) != P:
            old = out[i - 1]["v"]
            for s in out[i]["v"]:
                if s != sn(m.to_square) and s in old:
                    out[i]["v"][s] = old[s]
            out[i]["x"] = sn(m.to_square)
    return out


def add(plies: list, end_fen: str, pool, nodes_v: int, nodes_m: int) -> dict:
    """Puts the new numbers into the map of every position: v (worth of every man) and mv (its moves). Returns those of the last position.
    nodes_m = 0: only v."""
    out, mv = values(plies, end_fen, pool, nodes_v), squares(plies, end_fen, pool, nodes_m) if nodes_m else {}
    for k, z in enumerate(out if mv else []):
        z["mv"] = mv[k]
    for q, z in zip(plies, out):
        m = q.setdefault("map", {}) or {}
        m.pop("hang", None)
        m.update(z)
        q["map"] = m
    return out[-1]
