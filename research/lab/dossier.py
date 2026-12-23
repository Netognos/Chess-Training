"""Position dossier: every raw engine fact the coach needs, at a base and a deep node count.

The coach's decisions (is there a tactic, is a plan ready or premature, does a move hand over a tactic, which trade
is wanted, which plan to present) are functions of these numbers and of the knowledge layer. Keeping the raw numbers
lets the decisions be tuned and re-rendered offline, and the deep numbers are the referee: a claim made from the base
search is checked against the deep search (about ten times more nodes).

    d = collect(pool, board, game_move=None, game_next=[], base=150_000, deep=1_500_000)
"""
from __future__ import annotations

import chess

from lab import plan_play as PP
from lab import structures as ST
from cu.engine import EnginePool
from cu.scoring import win_pct


def wp(line) -> float:
    if line is None:
        return 50.0
    if line.mate is not None:
        return 100.0 if line.mate > 0 else 0.0
    return win_pct(line.cp)


def _lines(res, b: chess.Board):
    return [dict(move=x.pv[0], san=b.san(chess.Move.from_uci(x.pv[0])), wp=round(wp(x), 2), cp=x.cp, mate=x.mate,
                 pv=x.pv[:12]) for x in res.lines if x.pv]


def _after_value(res, a: chess.Board) -> float:
    """Mover's win% after a move (from the opponent-to-move search)."""
    if a.is_checkmate():
        return 100.0
    if a.is_game_over():
        return 50.0
    return round(100 - wp(res.best), 2) if res and res.best else 50.0


def _candidate_moves(b: chess.Board, max_items: int = 10) -> list[dict]:
    """Moves that carry out the side to move's plans (named first), with the plan they belong to."""
    plans = ST.analyse(b)["plans"][b.turn]
    plans = [p for p in plans if not p["source"].startswith("generic")] + \
            [p for p in plans if p["source"].startswith("generic")]
    out, seen = [], set()
    for p in plans:
        if p["kind"] not in ("break", "outpost", "file", "target", "majority", "blockade", "passed"):
            continue
        key = (p["kind"], p.get("to"), tuple(p.get("squares") or []), tuple(p.get("files") or []))
        if key in seen:
            continue
        seen.add(key)
        ms, note = PP._candidates(b, p)
        out.append(dict(kind=p["kind"], source=p["source"], text=p["text"], note=note,
                        moves=[m.uci() for m in ms[:3]]))
        if len(out) >= max_items:
            break
    return out


def collect(pool: EnginePool, b: chess.Board, game_move: str | None = None, game_next: list[str] | None = None,
            base: int = 150_000, deep: int = 1_500_000) -> dict:
    deep = deep or base                    # production: no referee search, the deep entries equal the base ones
    d = dict(fen=b.fen(), turn="white" if b.turn else "black", phase=PP.phase(b), game_move=game_move,
             game_next=game_next or [], base=base, deep=deep)
    depths = sorted({base, deep})
    # root: MultiPV 5 at both depths
    r = {n: pool.analyse([b.fen()], nodes=n, multipv=5)[0] for n in depths}
    d["root"] = {str(n): _lines(r[n], b) for n in r}
    # null move: what the opponent would do with a free move (threat), and the opponent's plan moves
    nb = None
    if not b.is_check():
        nb = b.copy(stack=False)
        nb.push(chess.Move.null())
        nb.ep_square = None
        if not nb.is_valid():
            nb = None
    if nb is not None:
        rn = {n: pool.analyse([nb.fen()], nodes=n, multipv=2)[0] for n in depths}
        d["null"] = dict(fen=nb.fen(), lines={str(n): _lines(rn[n], nb) for n in rn})
    # plan candidate moves for the side to move and (null move) for the opponent
    afters = {}

    def plan_block(board):
        cands = _candidate_moves(board)
        for c in cands:
            for u in c["moves"]:
                a = board.copy(stack=False)
                a.push(chess.Move.from_uci(u))
                afters[(board.fen(), u)] = a
        return cands
    d["plans"] = plan_block(b)
    if nb is not None:
        d["opp_plans"] = plan_block(nb)
    if game_move:
        a = b.copy(stack=False)
        a.push(chess.Move.from_uci(game_move))
        afters[(b.fen(), game_move)] = a
    keys = list(afters)
    fens = [afters[k].fen() for k in keys]
    vals = {}
    for n in depths:
        res = pool.analyse([f for f, k in zip(fens, keys) if not afters[k].is_game_over()], nodes=n, multipv=2)
        it = iter(res)
        for k in keys:
            a = afters[k]
            rr = None if a.is_game_over() else next(it)
            v = _after_value(rr, a)
            reply = _lines(rr, a) if rr else []
            vals.setdefault(k, {})[str(n)] = dict(value=v, reply=reply)
    d["move_values"] = {f"{k[0]}|{k[1]}": v for k, v in vals.items()}
    # trades: the pawn-balance trade wishes, internal-scale values at both depths
    from lab.piece_values import Evaluator, PieceValues, without
    bal = ST.pawn_balance(b)
    pv = PieceValues(Evaluator(pool, nodes=(base, deep)), b)
    need = []
    for side, wishes in bal["trades"].items():
        col = chess.WHITE if side == "white" else chess.BLACK
        for w in wishes:
            if w["what"] == "queens":
                prs = [(a, c) for a in b.pieces(chess.QUEEN, col) for c in b.pieces(chess.QUEEN, not col)]
            else:
                mins = [s for pt in (chess.KNIGHT, chess.BISHOP) for s in b.pieces(pt, col)]
                om = [s for pt in (chess.KNIGHT, chess.BISHOP) for s in b.pieces(pt, not col)]
                prs = [(a, c) for a in mins for c in om]
            need.append((side, w, prs))
    pv.ev.prefetch([b] + [without(b, [a, c]) for _, _, prs in need for a, c in prs])
    d["trades"] = []
    for side, w, prs in need:
        gs = [pv.trade(a, c) for a, c in prs]
        gs = [g for g in gs if g]
        if gs:
            col = chess.WHITE if side == "white" else chess.BLACK
            # gain at the base depth recomputed from the short values (trade() reports the long one)
            sgn = 1 if col == chess.WHITE else -1
            now = pv.E()
            short = []
            for a, c in prs:
                e = pv.E((a, c))
                if e:
                    short.append(sgn * (e[0][0] - now[0][0]))
            d["trades"].append(dict(side=side, what=w["what"], want=w["want"], why=w["why"],
                                    conflict=w.get("conflict", False),
                                    gain_deep=round(sum(g["gain"] for g in gs) / len(gs), 2),
                                    gain_base=round(sum(short) / len(short), 2) if short else None))
    return d
