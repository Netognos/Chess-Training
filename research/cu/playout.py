"""Is a plan more than the tail of an engine line? The moves of one side are played one after another against the best replies;
each of them must be about as good as the best move at that moment. What does not hold is left out of the texts.
"""
from __future__ import annotations

import chess

SLACK, SLACK_WP, SLACK_MAX = 45, 3.0, 120                   # a step may cost 45 centipawns; in a decided position 3% win chance, never more than 120


def _score(line, turn: bool) -> tuple:
    """(centipawns, win chance) from White's view."""
    from .review import ev
    e = ev(line, turn)
    cp = e.get("cp")
    if cp is None:
        cp = 3000 if (e.get("mate") or 0) > 0 or e["wp"] > 50 else -3000
    return max(-3000, min(3000, cp)), e["wp"]


def _fine(cp: float, wp: float) -> bool:
    return cp <= SLACK or wp <= SLACK_WP and cp <= SLACK_MAX


def play(pool, jobs: list, nodes: int, plies: int = 10, spare: int = 2) -> list:
    """jobs: [{fen, c: the side with the plan, want: [its moves in order], reply: the known best move if the other side is to move}].
    -> [{line: [moves of both sides], held: [the wanted moves that were played and cost nothing]}]. When a wanted move does not work
    yet, the best move is played first (at most `spare` times)."""
    st = [dict(x=chess.Board(j["fen"]), c=j["c"], want=[u for u in j["want"]], first=j.get("reply"), line=[], held=[], own=0, on=bool(j["want"])) for j in jobs]

    def push(s, u):
        s["x"].push(chess.Move.from_uci(u))
        s["line"].append(u)
        if not s["want"] or s["x"].is_game_over() or len(s["line"]) >= plies:
            s["on"] = False

    for _ in range(plies):
        for s in st:
            if s["on"] and s["x"].turn != s["c"] and s["first"]:
                m = chess.Move.from_uci(s["first"])
                s["first"] = None
                if m in s["x"].legal_moves:
                    push(s, m.uci())
        mine = [s for s in st if s["on"] and s["x"].turn == s["c"]]
        theirs = [s for s in st if s["on"] and s["x"].turn != s["c"]]
        if not mine and not theirs:
            break
        got = pool.analyse([s["x"].fen() for s in mine], nodes=nodes, multipv=3) if mine else []
        rep = pool.analyse([s["x"].fen() for s in theirs], nodes=max(min(4000, nodes), nodes // 2)) if theirs else []
        for s, r in zip(theirs, rep):
            if r and r.best and r.best.pv:
                push(s, r.best.pv[0])
            else:
                s["on"] = False
        # the next one or two wanted moves that can be played here
        ask = []
        for s, r in zip(mine, got):
            s["cand"] = [u for u in dict.fromkeys(s["want"]) if chess.Move.from_uci(u) in s["x"].legal_moves][:2]
            s["known"] = {z.pv[0]: _score(z, s["x"].turn) for z in r.lines if z.pv} if r else {}
            for u in s["cand"]:
                if u not in s["known"]:
                    a = s["x"].copy(stack=False)
                    a.push(chess.Move.from_uci(u))
                    if not a.is_game_over():
                        ask.append((s, u, a.fen()))
        for (s, u, f), r in zip(ask, pool.analyse([f for _, _, f in ask], nodes=nodes) if ask else []):
            if r and r.best:
                s["known"][u] = _score(r.best, " w " in f)
        for s, r in zip(mine, got):
            if not r or not r.best or not r.best.pv:
                s["on"] = False
                continue
            sg, top = (1 if s["c"] else -1), s["known"][r.best.pv[0]]
            ok = next((u for u in s["cand"] if u in s["known"] and _fine(sg * (top[0] - s["known"][u][0]), sg * (top[1] - s["known"][u][1]))), None)
            if ok:
                s["want"].remove(ok)
                s["held"].append(ok)
                push(s, ok)
            elif s["own"] < spare:
                s["own"] += 1
                push(s, r.best.pv[0])
            else:
                s["on"] = False
    return [dict(line=s["line"], held=s["held"]) for s in st]


def possible(b: chess.Board, routes: list, c: bool) -> list:
    """The routes [([from, square, ...], captures or not, castles or not)] of side c that can be walked on this board, one after
    another, while the other side stands still: nobody has to imagine a piece away to understand the plan."""
    x, keep = b.copy(stack=False), []
    for path, takes, castle in routes:
        y, good = x.copy(stack=False), True
        if castle:
            r = path[0] - path[0] % 8
            short = path[-1] > path[0]
            rook = r + 7 if short else r
            good = y.piece_at(path[0]) == chess.Piece(chess.KING, c) and y.piece_at(rook) == chess.Piece(chess.ROOK, c) and \
                not any(y.piece_at(s) for s in range(min(path[0], rook) + 1, max(path[0], rook)))
            if good:
                y.set_piece_at(path[-1], y.remove_piece_at(path[0]))
                y.set_piece_at(r + 5 if short else r + 3, y.remove_piece_at(rook))
                x = y
                keep.append(path)
            continue
        for k, (a, t) in enumerate(zip(path, path[1:])):
            pc = y.piece_at(a)
            last = k == len(path) - 2
            if pc is None or pc.color != c or y.piece_at(t) is not None and not (takes and last and y.color_at(t) != c):
                good = False
                break
            if pc.piece_type == chess.PAWN:
                step = 8 if c else -8
                if takes and last and y.piece_at(t) is not None:
                    good = t in chess.SquareSet(chess.BB_PAWN_ATTACKS[c][a])
                else:
                    good = t == a + step or t == a + 2 * step and chess.square_rank(a) == (1 if c else 6) and y.piece_at(a + step) is None
            elif pc.piece_type == chess.KING:
                good = t in y.attacks(a) and not y.is_attacked_by(not c, t)
            else:
                good = t in y.attacks(a)
            if not good:
                break
            y.set_piece_at(t, y.remove_piece_at(a))
        if good:
            x = y
            keep.append(path)
    return keep
