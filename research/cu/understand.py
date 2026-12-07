"""Understanding layer (Phase 4): turns a fast game analysis into explanations of the critical moves.

Pipeline per move (roadmap v4, docs/architecture/understanding-pipeline.md):
  0 source     : opening book (Lichess openings list) in the opening, engine otherwise
  1 triage     : forced move / plain recapture -> one line, stop
  2 want       : what the move threatens (pass test: the mover moves again) and how the engine line ends
  3 contrast   : the natural alternatives (direct promotion, obvious captures, checks) and how THEY end
  4 move order : the mover's next game moves replayed as if this move had not been played
  5 task       : how many replies keep the balance for the opponent (forced recaptures excluded)
  6 mistakes   : refutation line, square count with pinned defenders, the better move
  7 text       : sentences built only from the facts above (every number/move in the text is in the facts)

Engine calls go through cu.engine.EnginePool (cached, node-limited). No LLM here; an LLM may only rephrase
`facts` (see docs/llm/grounding.md).
"""
from __future__ import annotations

import chess

from . import concepts as C
from .engine import EnginePool
from .knowledge import KnowledgeBase
from .solver import settle

ORDER = [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN]


# ---------------------------------------------------------------------------- small helpers
def after(b: chess.Board, uci: str) -> chess.Board:
    x = b.copy()
    x.push(chess.Move.from_uci(uci))
    return x


def inventory(b: chess.Board, c: chess.Color) -> dict:
    return {pt: len(b.pieces(pt, c)) for pt in ORDER}


def _list(ps: list[int]) -> str:
    out = []
    for p in ORDER:
        n = ps.count(p)
        if n:
            out.append(f"a {C.NAME[p]}" if n == 1 else f"{n} {C.NAME[p]}s")
    return " and ".join(out)


def instead(a: chess.Board, b: chess.Board, us: chess.Color) -> str:
    """'we end with a queen instead of a rook' (ending a compared with ending b)."""
    ia, ib = inventory(a, us), inventory(b, us)
    more = [p for p in ORDER for _ in range(max(0, ia[p] - ib[p]))]
    less = [p for p in ORDER for _ in range(max(0, ib[p] - ia[p]))]
    ta, tb = inventory(a, not us), inventory(b, not us)
    their_less = [p for p in ORDER for _ in range(max(0, tb[p] - ta[p]))]
    bits = []
    if more and less:
        bits.append(f"ends with {_list(more)} instead of {_list(less)}")
    elif more:
        bits.append(f"ends with {_list(more)} more")
    elif less:
        bits.append(f"ends with {_list(less)} less")
    if their_less:
        bits.append(f"the opponent has {_list(their_less)} less")
    return ", and ".join(bits)


def value_of(pool: EnginePool, b: chess.Board, uci: str, nodes: int) -> int:
    """Score of one move for the side to move (from the position after it)."""
    a = after(b, uci)
    if a.is_checkmate():
        return 10_000
    if a.is_game_over():
        return 0
    r = pool.analyse([a.fen()], nodes=nodes)[0]
    return -r.best.value if r.best else 0


def end_of(pool: EnginePool, b: chess.Board, uci: str, nodes: int) -> tuple[chess.Board, list[str]]:
    a = after(b, uci)
    if a.is_game_over():
        return a, [uci]
    r = pool.analyse([a.fen()], nodes=nodes)[0]
    line = [uci] + settle(pool, a, r.best.pv[:6] if r.best else [], nodes // 2)
    return C.boards_along(b, line)[-1], line


def san_line(b: chess.Board, ucis: list[str]) -> str:
    moves, x = [], b.copy()
    for u in ucis:
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            break
        moves.append(m)
        x.push(m)
    return b.variation_san(moves)


# ---------------------------------------------------------------------------- 1 triage
def triage(b: chess.Board, mv: chess.Move) -> str | None:
    legal = list(b.legal_moves)
    if len(legal) == 1:
        return "the only legal move"
    if b.move_stack:
        last = b.peek()
        prev = b.copy()
        prev.pop()
        if prev.is_capture(last) and mv.to_square == last.to_square and b.is_capture(mv):
            before = C.balance(prev, b.turn)
            x = after(b, mv.uci())
            if C.balance(x, b.turn) >= before:
                return "a recapture that restores the material"
    if b.is_check() and len([m for m in legal if m.from_square != b.king(b.turn)]) == 0 and len(legal) <= 2:
        return "one of very few ways out of check"
    return None


# ---------------------------------------------------------------------------- 2 what the move wants (pass test)
def threat_after(pool: EnginePool, b: chess.Board, mv: chess.Move, nodes: int) -> dict | None:
    """After our move, if we could move again: what would we play and what does it win?"""
    a = after(b, mv.uci())
    if a.is_game_over() or a.is_check():
        return None
    nb = a.copy()
    nb.push(chess.Move.null())
    if nb.is_check():
        return None
    r = pool.analyse([nb.fen()], nodes=nodes)[0]
    if not r.best:
        return None
    base = pool.analyse([a.fen()], nodes=nodes)[0]
    gain = r.best.value - (-base.best.value if base.best else 0)
    end = C.boards_along(nb, r.best.pv[:6])[-1]
    mat = C.balance(end, b.turn) - C.balance(a, b.turn)
    if gain < 150 and mat < 2 and r.best.mate is None:
        return None
    return dict(move=nb.san(chess.Move.from_uci(r.best.pv[0])), line=san_line(nb, r.best.pv[:5]),
                wins_material=mat, mate=r.best.mate is not None and r.best.mate > 0)


# ---------------------------------------------------------------------------- 3 contrast with natural alternatives
def natural_alternatives(b: chess.Board, best: chess.Move, k: int = 4) -> list[chess.Move]:
    cands = []
    for m in b.legal_moves:
        if m == best or (m.promotion and m.promotion != chess.QUEEN):
            continue
        s = 0
        if m.promotion:
            s += 100
        if b.gives_check(m):
            s += 30
        if b.is_capture(m) and b.piece_at(m.to_square):
            s += 10 * C.VAL[b.piece_type_at(m.to_square)]
        if s:
            cands.append((s, m))
    cands.sort(key=lambda x: -x[0])
    return [m for _, m in cands[:k]]


def contrast(pool: EnginePool, b: chess.Board, best: chess.Move, nodes: int, min_cp: int = 60,
             silly_cp: int = 400, max_out: int = 2) -> list[dict]:
    us = b.turn
    s_best = value_of(pool, b, best.uci(), nodes)
    e_best, l_best = end_of(pool, b, best.uci(), nodes)
    out = []
    for alt in natural_alternatives(b, best):
        s_alt = value_of(pool, b, alt.uci(), nodes)
        diff = s_best - s_alt
        if diff < min_cp or (diff > silly_cp and not alt.promotion):
            continue
        e_alt, l_alt = end_of(pool, b, alt.uci(), nodes)
        out.append(dict(alt=b.san(alt), alt_line=san_line(b, l_alt), best=b.san(best), best_line=san_line(b, l_best),
                        worse_cp=diff, outcome=instead(e_best, e_alt, us)))
        if len(out) >= max_out:
            break
    return out


# ---------------------------------------------------------------------------- 4 move order
def enables_next(pool: EnginePool, b: chess.Board, mv: chess.Move, game: list[chess.Move], ply: int,
                 nodes: int, min_cp: int = 120, horizon: int = 4) -> dict | None:
    real = after(b, mv.uci())
    cf = b.copy()
    cf.push(chess.Move.null())
    if cf.is_check() or b.is_check():
        return None
    played = []
    for k, m in enumerate(game[ply + 1: ply + 1 + horizon]):
        if m not in cf.legal_moves or m not in real.legal_moves:
            return None
        if k % 2 == 1:
            s_real = value_of(pool, real, m.uci(), nodes)
            s_cf = value_of(pool, cf, m.uci(), nodes)
            if s_real - s_cf >= min_cp:
                cb = after(cf, m.uci())
                r = pool.analyse([cb.fen()], nodes=nodes)[0]
                return dict(prepares=san_line(after(b, mv.uci()), [x.uci() for x in played + [m]]),
                            move=real.san(m), cost_without=s_real - s_cf,
                            refutation_without=san_line(cb, r.best.pv[:5]) if r.best else "")
        played.append(m)
        real.push(m)
        cf.push(m)
    return None


# ---------------------------------------------------------------------------- 5 the opponent's task
def opponent_task(pool: EnginePool, b: chess.Board, mv: chess.Move, nodes: int, window: int = 60) -> dict | None:
    a = after(b, mv.uci())
    if a.is_game_over():
        return None
    r = pool.analyse([a.fen()], nodes=nodes, multipv=5)[0]
    if not r.lines or len(list(a.legal_moves)) < 2:
        return None
    top = r.lines[0].value
    ok = [ln for ln in r.lines if top - ln.value <= window]
    first = chess.Move.from_uci(r.lines[0].pv[0])
    # forced situations are not "hard": a plain recapture or a check evasion
    trivial = a.is_check() or (b.is_capture(mv) and first.to_square == mv.to_square)
    return dict(good_replies=[a.san(chess.Move.from_uci(ln.pv[0])) for ln in ok], trivial=trivial,
                only_one=len(ok) == 1 and len(r.lines) > 1 and not trivial)


# ---------------------------------------------------------------------------- 6 mistakes
def square_count(b: chess.Board, sq: int) -> dict | None:
    p = b.piece_at(sq)
    if not p:
        return None
    att = list(b.attackers(not p.color, sq))
    dfn = list(b.attackers(p.color, sq))
    paper = []
    for d in dfn:
        if b.is_pinned(p.color, d):
            paper.append((d, "pinned to the king"))
            continue
        q = b.copy()
        q.remove_piece_at(d)
        for qs in b.pieces(chess.QUEEN, p.color):
            for a2 in q.attackers(not p.color, qs):
                if q.piece_type_at(a2) in C.SLIDERS and d in chess.SquareSet(chess.between(a2, qs)) \
                        and not b.is_attacked_by(not p.color, qs):
                    paper.append((d, f"pinned to the queen by the {C.NAME[b.piece_type_at(a2)]} on {chess.square_name(a2)}"))
    fmt = lambda s: f"{C.NAME[b.piece_type_at(s)]} on {chess.square_name(s)}"  # noqa: E731
    return dict(square=chess.square_name(sq), unit=C.NAME[p.piece_type], attackers=[fmt(s) for s in att],
                defenders=[fmt(s) for s in dfn], paper=[(fmt(s), w) for s, w in paper],
                falls=len(att) > len(dfn) - len(paper))


def mistake(pool: EnginePool, b: chess.Board, mv: chess.Move, best: chess.Move, nodes: int) -> dict:
    a = after(b, mv.uci())
    r = pool.analyse([a.fen()], nodes=nodes)[0]
    line = settle(pool, a, r.best.pv[:6], nodes // 2) if r.best else []
    end = C.boards_along(a, line)[-1]
    lost = C.balance(a, b.turn) - C.balance(end, b.turn)
    out = dict(refutation=san_line(a, line), material_lost=lost, mate_against=bool(r.best and r.best.mate and r.best.mate > 0))
    # the square where the refutation first captures (attackers vs defenders, pinned defenders)
    x = a.copy()
    for u in line[:4]:
        m = chess.Move.from_uci(u)
        if x.is_capture(m) and x.piece_at(m.to_square):
            out["square"] = square_count(x, m.to_square)
            break
        x.push(m)
    out["better"] = b.san(best)
    e_best, l_best = end_of(pool, b, best.uci(), nodes)
    out["better_line"] = san_line(b, l_best)
    out["better_gain"] = C.balance(e_best, b.turn) - C.balance(b, b.turn)
    out["motifs_against"] = [e.as_dict() for e in C.detect_tactics(a, line)][:2]
    return out


# ---------------------------------------------------------------------------- the whole move
def explain_move(pool: EnginePool, kb: KnowledgeBase, game_moves: list[chess.Move], ply: int, p: dict,
                 nodes: int = 300_000, opening_book: dict | None = None) -> dict:
    """p = one ply record of cu.gameanalysis.analyse_game."""
    b = chess.Board()
    for m in game_moves[:ply]:
        b.push(m)
    mv = game_moves[ply]
    best = chess.Move.from_uci(p["best_uci"]) if p.get("best_uci") else mv
    facts: dict = dict(ply=ply, san=p["san"], mover=p["mover"], cls=p["cls"], reasons=p["reasons"])
    # 0 opening book
    if opening_book is not None and ply < 30:
        x = b.copy()
        x.push(mv)
        k = " ".join(x.fen().split(" ")[:4])
        facts["book"] = k in opening_book
        if not facts["book"]:
            kb_before = " ".join(b.fen().split(" ")[:4])
            facts["book_moves_here"] = opening_book.get(("moves", kb_before), [])
    # 1 triage
    t = triage(b, mv)
    if t:
        facts["forced"] = t
        return facts
    critical = bool(p["reasons"])
    if not critical:
        return facts
    # 2 what it wants
    facts["threat"] = threat_after(pool, b, mv, nodes)
    # line motifs of the move played (when it is good) or of the best move
    good = p["cls"] is None
    line_root = mv if good else best
    a = after(b, line_root.uci())
    r = pool.analyse([a.fen()], nodes=nodes)[0]
    line = [line_root.uci()] + (settle(pool, a, r.best.pv[:6], nodes // 2) if r.best else [])
    facts["motifs"] = [e.as_dict() for e in C.detect_tactics(b, line)][:3]
    facts["line"] = san_line(b, line)
    # 3 contrast
    if good:
        facts["contrast"] = contrast(pool, b, mv, nodes)
    # 4 move order
    if good and not b.is_capture(mv):
        facts["prepares"] = enables_next(pool, b, mv, game_moves, ply, nodes)
    # 5 opponent's task
    if good:
        facts["task"] = opponent_task(pool, b, mv, nodes)
    # 6 mistakes
    if not good:
        facts["mistake"] = mistake(pool, b, mv, best, nodes)
    lever = C.det_pawn_lever(b, mv)
    if lever:
        facts["lever"] = lever.as_dict()
    return facts


def render(f: dict) -> str:
    """Coach-style sentences built only from the facts."""
    s = []
    if f.get("forced"):
        return f"{f['san']}: {f['forced']}."
    if "book" in f and f["book"]:
        s.append("A book move.")
    elif f.get("book_moves_here"):
        s.append(f"Out of the book here; the opening list has {', '.join(f['book_moves_here'][:3])}.")
    if not f.get("reasons"):
        return " ".join(s)
    m = f.get("mistake")
    if m:
        lost = m["material_lost"]
        what = "it allows mate" if m["mate_against"] else (f"it loses {lost} point{'s' if lost != 1 else ''} of material" if lost >= 1 else "the position gets worse")
        s.append(f"{f['san']} is a {f['cls']}: {what} after {m['refutation']}.")
        sq = m.get("square")
        if sq and (sq["paper"] or sq["falls"]):
            txt = (f"The {sq['unit']} on {sq['square']} is attacked by {len(sq['attackers'])} unit(s) and defended by {len(sq['defenders'])}")
            if sq["paper"]:
                txt += ", but " + "; ".join(f"the {d} is {w}, so it only defends on paper" for d, w in sq["paper"])
            s.append(txt + ".")
        for e in m.get("motifs_against", [])[:1]:
            s.append(f"The opponent's idea is a {e['concept'].replace('-', ' ')}: {e['detail']}.")
        s.append(f"Better was {m['better']} ({m['better_line']})" + (f", which wins {m['better_gain']} point(s) of material." if m["better_gain"] >= 1 else "."))
        return " ".join(s)
    for c in f.get("contrast") or []:
        s.append(f"Why not {c['alt']}? After {c['alt_line']} the position is worse; with {c['best']} the line {c['outcome'] or 'keeps a better position'}.")
    pr = f.get("prepares")
    if pr:
        s.append(f"{f['san']} prepares {pr['prepares']}: without it, {pr['move']} fails to {pr['refutation_without']}.")
    th = f.get("threat")
    if th:
        s.append(f"It threatens {th['line']}" + (", which mates" if th["mate"] else (f", winning {th['wins_material']} point(s)" if th["wins_material"] >= 1 else "")) + ".")
    for e in (f.get("motifs") or [])[:2]:
        s.append(f"{e['concept'].replace('-', ' ').capitalize()}: {e['detail']}.")
    tk = f.get("task")
    if tk and tk["only_one"]:
        s.append(f"After it the opponent has only one good reply ({tk['good_replies'][0]}).")
    if "only_move" in (f.get("reasons") or []):
        s.append("It was the only good move.")
    return " ".join(s)
