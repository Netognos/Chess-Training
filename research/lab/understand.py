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

from lab import concepts as C
from cu.engine import EnginePool
from lab.knowledge import KnowledgeBase
from lab.solver import settle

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
            # walk back over the whole exchange on this square (cxd4 exd4 Nxd4 wins a pawn overall)
            start = prev.copy()
            while start.move_stack:
                m0 = start.peek()
                q = start.copy()
                q.pop()
                if q.is_capture(m0) and m0.to_square == mv.to_square:
                    start = q
                else:
                    break
            before = C.balance(start, b.turn)
            x = after(b, mv.uci())
            if C.balance(x, b.turn) == before:
                return "a recapture that restores the material"
            if C.balance(x, b.turn) < before:
                return "a recapture"
            return None   # takes back and wins material: worth a real note
    if b.is_check() and len([m for m in legal if m.from_square != b.king(b.turn)]) == 0 and len(legal) <= 2:
        return "one of very few ways out of check"
    return None


# ---------------------------------------------------------------------------- 2 what the move wants (pass test)
def threat_after(pool: EnginePool, b: chess.Board, mv: chess.Move, nodes: int) -> dict | None:
    """After our move, if we could move again: what would we play and what does it win?"""
    a = after(b, mv.uci())
    if a.is_game_over() or a.is_check() or b.is_capture(mv):
        return None   # after a capture the opponent recaptures first: a "threat" would assume they pass
    nb = a.copy()
    nb.push(chess.Move.null())
    if nb.is_check():
        return None
    r = pool.analyse([nb.fen()], nodes=nodes)[0]
    if not r.best:
        return None
    line = settle(pool, nb, r.best.pv[:6], nodes // 2)
    end = C.boards_along(nb, line)[-1]
    mat = C.balance(end, b.turn) - C.balance(a, b.turn)
    mate = end.is_checkmate() and end.turn != b.turn
    if not mate and mat < 2:
        return None
    first = chess.Move.from_uci(line[0])
    if first in b.legal_moves and not b.is_check():
        # the same move was already possible (and good) before our move: our move did not create this threat
        if value_of(pool, b, first.uci(), nodes) >= value_of(pool, b, mv.uci(), nodes) - 50:
            return None
    return dict(move=nb.san(chess.Move.from_uci(r.best.pv[0])), line=san_line(nb, line[:5]),
                wins_material=mat, mate=mate, material=material_text(a, end, not b.turn, would=True))



def material_text(start: chess.Board, end: chess.Board, us: chess.Color, would: bool = False) -> str:
    """'White gives a bishop for a pawn' / 'White loses a pawn' (no point values; like-for-like trades cancel)."""
    a0, a1 = inventory(start, us), inventory(end, us)
    t0, t1 = inventory(start, not us), inventory(end, not us)
    lo = {p: max(0, a0[p] - a1[p]) for p in ORDER}
    lt = {p: max(0, t0[p] - t1[p]) for p in ORDER}
    for p in ORDER:
        c = min(lo[p], lt[p])
        lo[p] -= c
        lt[p] -= c
    ours = [p for p in ORDER for _ in range(lo[p])]
    theirs = [p for p in ORDER for _ in range(lt[p])]
    give, lose = ("would give", "would lose") if would else ("gives", "loses")
    if ours and theirs:
        return f"{side(us)} {give} {_list(ours)} for {_list(theirs)}"
    if ours:
        return f"{side(us)} {lose} {_list(ours)}"
    return ""


def attacked_by_reply(a: chess.Board, reply: chess.Move) -> list[str]:
    """Units of the side NOT making `reply` that the moved unit attacks and that are loose or worth more."""
    x = after(a, reply.uci())
    them = not a.turn
    mover_val = C.VAL[x.piece_type_at(reply.to_square)]
    out = []
    for sq in x.attacks(reply.to_square):
        if x.color_at(sq) == them and x.piece_type_at(sq) != chess.KING:
            if not x.is_attacked_by(them, sq) or C.VAL[x.piece_type_at(sq)] > mover_val:
                out.append(f"the {C.NAME[x.piece_type_at(sq)]} on {chess.square_name(sq)}")
    return out


# ---------------------------------------------------------------------------- 1b the problem on the board (pass test)
def side(c: chess.Color) -> str:
    return "White" if c == chess.WHITE else "Black"


def problem_before(pool: EnginePool, b: chess.Board, nodes: int) -> dict | None:
    """What would the opponent do if the mover passed? Names the attacked unit when the threat wins material."""
    us = b.turn
    if b.is_check():
        return dict(kind="check")
    nb = b.copy()
    nb.push(chess.Move.null())
    if nb.is_check():
        return None
    r = pool.analyse([nb.fen()], nodes=nodes)[0]
    if not r.best:
        return None
    line = settle(pool, nb, r.best.pv[:6], nodes // 2)
    bs = C.boards_along(nb, line)
    end = bs[-1]
    # the loss once our recapture is in (opponent to move): a long line may win something back later for other reasons
    losses = [C.balance(b, us) - C.balance(x, us) for x in bs[2::2]]
    lost = max(losses or [0])
    k_end = 2 + 2 * losses.index(lost) if losses else len(line)
    mate = end.is_checkmate() and end.turn == us
    r0 = pool.analyse([b.fen()], nodes=nodes)[0]
    if not mate and lost < 2:
        # no material threat; but if passing still costs a lot, the opponent has the initiative
        if r0.best and r.best.mate is None and r0.best.mate is None and r0.best.value + r.best.value >= 150 \
                and -r.best.value < 150:
            return dict(kind="pressure", line=san_line(nb, r.best.pv[:5]))
        return None
    # confirm with the engine: passing must really cost (otherwise the "threat" is a horizon artefact)
    if not mate and r0.best and r0.best.value - (-r.best.value) < 80 * lost:
        return None
    first = chess.Move.from_uci(line[0])
    out = dict(kind="threat", move=nb.san(first), line=san_line(nb, line[:max(2, k_end)] if not mate else line[:6]),
               loses=lost, mate=mate, material=material_text(b, bs[min(k_end, len(bs) - 1)], us, would=True),
               by=f"{C.NAME[nb.piece_type_at(first.from_square)]} on {chess.square_name(first.from_square)}")
    tgt = None
    if nb.is_capture(first) and nb.piece_at(first.to_square):
        tgt = first.to_square
    else:
        x = after(nb, first.uci())
        hit = [sq for sq in x.attacks(first.to_square) if x.color_at(sq) == us and x.piece_type_at(sq) != chess.KING]
        hit.sort(key=lambda sq: -C.VAL[x.piece_type_at(sq)])
        tgt = hit[0] if hit else None
    if tgt is not None:
        out["target"] = f"{C.NAME[b.piece_type_at(tgt)]} on {chess.square_name(tgt)}"
        out["target_sq"] = chess.square_name(tgt)
    return out


# ---------------------------------------------------------------------------- 3b real alternatives (engine runner-ups)
def real_alternatives(pool: EnginePool, b: chess.Board, best: chess.Move, top: list, nodes: int,
                      prob: dict | None, min_cp: int = 80, max_out: int = 2) -> list[dict]:
    """Why not the engine's runner-up / another square for the attacked piece? Answer with the opponent's idea."""
    us = b.turn
    cands: list[chess.Move] = []
    if prob and prob.get("target_sq"):
        sq = chess.parse_square(prob["target_sq"])
        same = [m for m in b.legal_moves if m.from_square == sq and m != best]
        same.sort(key=lambda m: -value_of(pool, b, m.uci(), nodes // 2))
        cands += same[:2]
    for ln in top[1:4]:
        m = chess.Move.from_uci(ln.pv[0])
        if m != best and m not in cands:
            cands.append(m)
    s_best = value_of(pool, b, best.uci(), nodes)
    out = []
    for alt in cands:
        s_alt = value_of(pool, b, alt.uci(), nodes)
        diff = s_best - s_alt
        if diff < min_cp:
            continue
        e_alt, l_alt = end_of(pool, b, alt.uci(), nodes)
        lost = C.balance(b, us) - C.balance(e_alt, us)
        a = after(b, alt.uci())
        ideas = [e for e in C.detect_tactics(a, l_alt[1:]) if e.concept not in ("quiet-move",) and e.ply % 2 == 0
                 and not (e.concept == "hanging-piece" and e.squares and e.squares[0] == chess.square_name(alt.to_square))]
        mt = material_text(b, e_alt, us)
        reply = chess.Move.from_uci(l_alt[1]) if len(l_alt) > 1 else None
        hits = attacked_by_reply(a, reply) if reply and reply in a.legal_moves and not a.is_capture(reply) else []
        ignores = prob and prob.get("target_sq") and alt.from_square != chess.parse_square(prob["target_sq"]) \
            and prob["move"] in [a.san(m) for m in a.legal_moves]
        if e_alt.is_checkmate():
            outcome = "it runs into mate"
        elif ignores and lost >= 1:
            outcome = f"the {prob['target']} is still attacked and {prob['move']} comes anyway" + (f": {mt}" if mt else "")
        elif len(hits) >= 2:
            outcome = f"REPLY:{'...' if a.turn == chess.BLACK else ''}{a.san(reply)} attacks {' and '.join(hits[:2])} at once" + (f", and after the line {mt}" if mt else "")
        elif ideas:
            e = ideas[0]
            outcome = f"the opponent answers with a {e.concept.replace('-', ' ')}: {e.detail}"
            if mt:
                outcome += f"; {mt}"
        elif mt and lost >= 1:
            outcome = mt
        elif diff >= 150:
            outcome = "the position gets clearly worse"
        else:
            continue
        out.append(dict(alt=b.san(alt), alt_line=san_line(b, l_alt[:6]), outcome=outcome, worse_cp=diff))
        if len(out) >= max_out:
            break
    return out


# ---------------------------------------------------------------------------- 3c plan when several moves are equal
def plan_step(b: chess.Board, top: list, window_wp: float = 3.0) -> dict | None:
    """Several moves within 3% win chance of the best (Lichess win%): explain the shared plan, not one move."""
    from cu.scoring import win_pct
    us = b.turn
    if not top:
        return None
    if top[0].mate is not None:
        m0 = top[0].mate
        near = [ln for ln in top if ln.mate is not None and (ln.mate > 0) == (m0 > 0) and abs(abs(ln.mate) - abs(m0)) <= 2]
    else:
        near = [ln for ln in top if ln.mate is None and win_pct(top[0].value) - win_pct(ln.value) <= window_wp]
    if len(near) < 3:
        return None
    count: dict[str, int] = {}
    for ln in top:
        x = b.copy()
        seen = set()
        for k, u in enumerate(ln.pv[:8]):
            m = chess.Move.from_uci(u)
            if m not in x.legal_moves:
                break
            if x.turn == us and k > 0 or (k == 0 and x.turn == us):
                key = x.san(m).replace("+", "").replace("#", "")
                if key not in seen:
                    count[key] = count.get(key, 0) + 1
                    seen.add(key)
            x.push(m)
    firsts = {b.san(chess.Move.from_uci(ln.pv[0])).replace("+", "") for ln in top}
    shared = [(k, n) for k, n in sorted(count.items(), key=lambda t: -t[1]) if n >= 2 and k not in firsts][:3]
    boxed = []
    for sq in chess.SquareSet(b.occupied_co[us]):
        pt = b.piece_type_at(sq)
        if pt in (chess.PAWN, chess.KING):
            continue
        if chess.Board().piece_at(sq) == b.piece_at(sq):
            continue   # undeveloped pieces are not "boxed in"
        n = sum(1 for m in b.pseudo_legal_moves if m.from_square == sq and not b.is_attacked_by(not us, m.to_square))
        if n <= 2:
            # does the plan free it? the first move of this piece in the engine lines
            exits = []
            for ln in top:
                x = b.copy()
                cur = sq
                for u in ln.pv[:8]:
                    m = chess.Move.from_uci(u)
                    if m not in x.legal_moves:
                        break
                    if m.from_square == cur and x.turn == us:
                        exits.append(x.san(m).replace("+", ""))
                        break
                    x.push(m)
            boxed.append(dict(unit=f"{C.NAME[pt]} on {chess.square_name(sq)}", safe_squares=n,
                              exit=max(exits, key=lambda e: (exits.count(e), -exits.index(e))) if exits else None, exit_lines=len(exits)))
    ev = top[0].value
    phase = "won" if ev >= 300 else "lost" if ev <= -300 else "balanced"
    if top[0].mate is not None:
        phase = "mating" if top[0].mate > 0 else "mated"
    return dict(equal_moves=[b.san(chess.Move.from_uci(ln.pv[0])) for ln in near], shared=shared, boxed=boxed,
                outlook=phase)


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
        if b.is_capture(alt) and b.piece_at(alt.to_square) and not alt.promotion and not b.gives_check(alt):
            if C.VAL[b.piece_type_at(alt.from_square)] > C.VAL[b.piece_type_at(alt.to_square)] and b.is_attacked_by(not us, alt.to_square):
                continue   # a capture that simply loses material teaches nothing
        s_alt = value_of(pool, b, alt.uci(), nodes)
        diff = s_best - s_alt
        if diff < min_cp or (diff > silly_cp and not alt.promotion):
            continue
        e_alt, l_alt = end_of(pool, b, alt.uci(), nodes)
        ia, ib = inventory(e_best, us), inventory(e_alt, us)
        more = [p for p in ORDER if ia[p] > ib[p]]
        less = [p for p in ORDER if ib[p] > ia[p]]
        them_same = inventory(e_best, not us) == inventory(e_alt, not us)
        alt_loss = C.balance(b, us) - C.balance(e_alt, us)
        if len(more) == 1 and len(less) == 1 and them_same:
            outcome = f"ends with {_list(more)} instead of {_list(less)}"
        elif alt_loss >= 2 and material_text(b, e_alt, us):
            outcome = material_text(b, e_alt, us)
        else:
            continue   # no clear, checkable difference: say nothing
        out.append(dict(alt=b.san(alt), alt_line=san_line(b, l_alt), best=b.san(best), best_line=san_line(b, l_best),
                        worse_cp=diff, outcome=outcome))
        if len(out) >= max_out:
            break
    return out


# ---------------------------------------------------------------------------- 4 move order
def enables_next(pool: EnginePool, b: chess.Board, mv: chess.Move, game: list[chess.Move], ply: int,
                 nodes: int, min_cp: int = 120, horizon: int = 4) -> dict | None:
    real = after(b, mv.uci())
    cf = b.copy()
    cf.push(chess.Move.null())
    if cf.is_check() or b.is_check() or b.is_attacked_by(not b.turn, mv.from_square):
        return None   # a piece that was attacked simply moved away: not preparation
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
                if not r.best:
                    return None
                rf = chess.Move.from_uci(r.best.pv[0])
                if not (cb.is_capture(rf) or cb.gives_check(rf)) or (cf.is_capture(m) and rf.to_square == m.to_square):
                    return None
                # relevance: the prepared move must be forcing (capture/check/promotion) or its failure must cost material
                end_cf = C.boards_along(cb, settle(pool, cb, r.best.pv[:6], nodes // 2))[-1]
                lost_cf = C.balance(cb, b.turn) - C.balance(end_cf, b.turn)
                forcing = real.is_capture(m) or real.gives_check(m) or m.promotion
                if not forcing and lost_cf < 2:
                    return None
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
    lost = C.balance(b, b.turn) - C.balance(end, b.turn)   # compared with BEFORE our move
    out = dict(refutation=san_line(a, line), material_lost=lost, mate_against=bool(r.best and r.best.mate and r.best.mate > 0))
    # the square where the refutation first captures (attackers vs defenders, pinned defenders)
    x = a.copy()
    for k, u in enumerate(line[:4]):
        m = chess.Move.from_uci(u)
        if x.is_capture(m) and x.piece_at(m.to_square):
            # a plain recapture of the unit we just used to capture is an exchange, not a weak square
            if not (k == 0 and b.is_capture(mv) and m.to_square == mv.to_square):
                out["square"] = square_count(x, m.to_square)
            break
        x.push(m)
    out["better"] = b.san(best)
    e_best, l_best = end_of(pool, b, best.uci(), nodes)
    out["better_line"] = san_line(b, l_best)
    gain = C.balance(e_best, b.turn) - C.balance(b, b.turn)
    # a material claim must agree with the engine: the better move's score must reflect the gain
    s_best = value_of(pool, b, best.uci(), nodes * 2)
    s_now = value_of(pool, b, mv.uci(), nodes * 2)
    out["better_gain"] = gain if gain >= 1 and s_best - s_now >= 80 * gain and s_best >= 100 else 0
    lost_ok = s_best - s_now >= 80 * max(1, out.get("material_lost", 0))
    if not lost_ok:
        out["material_lost"] = 0
    out["motifs_against"] = [e.as_dict() for e in C.detect_tactics(a, line)
                             if not (e.concept == "hanging-piece" and b.is_capture(mv) and e.squares == [chess.square_name(mv.to_square)])][:2]
    return out


# ---------------------------------------------------------------------------- the whole move
def book_moves(path: str, b: chess.Board) -> list[tuple[str, int]]:
    """Moves of a polyglot opening book (optional; e.g. a GM-games book) with their weights."""
    import chess.polyglot
    try:
        with chess.polyglot.open_reader(path) as r:
            es = sorted(r.find_all(b), key=lambda e: -e.weight)
            return [(b.san(e.move), e.weight) for e in es]
    except (OSError, IndexError):
        return []


def explain_move(pool: EnginePool, kb: KnowledgeBase, game_moves: list[chess.Move], ply: int, p: dict,
                 nodes: int = 300_000, opening_book: dict | None = None, polyglot: str | None = None,
                 deep: bool = False, start_fen: str | None = None) -> dict:
    """p = one ply record of cu.gameanalysis.analyse_game. start_fen: the game starts from this position."""
    b = chess.Board(start_fen) if start_fen else chess.Board()
    for m in game_moves[:ply]:
        b.push(m)
    mv = game_moves[ply]
    best = chess.Move.from_uci(p["best_uci"]) if p.get("best_uci") else mv
    facts: dict = dict(ply=ply, san=p["san"], mover=p["mover"], cls=p["cls"], reasons=p["reasons"], best_san=p.get("best_san"))
    # 0 opening book
    if opening_book is not None and ply < 30:
        x = b.copy()
        x.push(mv)
        k = " ".join(x.fen().split(" ")[:4])
        if k in opening_book:
            facts["book"] = True          # position of a named opening line (Lichess list)
    if polyglot is not None and ply < 30:
        entries = book_moves(polyglot, b)
        if entries:
            facts["master_book"] = entries[:3]
            facts["in_master_book"] = b.san(mv) in [e[0] for e in entries]
    # 1 triage
    t = triage(b, mv)
    if t and not p["cls"]:
        facts["forced"] = t
        return facts
    critical = bool(p["reasons"])
    if not critical and not deep:
        return facts
    # 1b the problem on the board before the move, and the engine's candidate moves
    takes = b.is_capture(mv) and b.piece_at(mv.to_square) and C.VAL[b.piece_type_at(mv.to_square)] >= 3
    facts["problem"] = None if takes else problem_before(pool, b, nodes)
    top = pool.analyse([b.fen()], nodes=nodes, multipv=5)[0].lines
    # 2 what it wants
    facts["threat"] = threat_after(pool, b, mv, nodes)
    # line motifs of the move played (when it is good) or of the best move
    good = p["cls"] is None
    line_root = mv if good else best
    a = after(b, line_root.uci())
    r = pool.analyse([a.fen()], nodes=nodes)[0]
    line = [line_root.uci()] + (settle(pool, a, r.best.pv[:6], nodes // 2) if r.best else [])
    ev = C.detect_tactics(b, line)
    facts["motifs"] = [e.as_dict() for e in ev if (critical or e.ply == 0) and e.concept != "quiet-move"][:3]
    # knowledge base: attach the definition and decision rule of every named concept (for the text / an LLM)
    facts["concepts"] = {m["concept"]: dict(name=kb.concepts[m["concept"]]["name"],
                                            definition=kb.concepts[m["concept"]]["definition"],
                                            decision=kb.concepts[m["concept"]]["decision"])
                         for m in facts["motifs"] if m["concept"] in kb.concepts}
    facts["line"] = san_line(b, line)
    # 3 contrast
    if good:
        facts["alternatives"] = real_alternatives(pool, b, mv, top, nodes, facts["problem"])
        named = {a["alt"] for a in facts["alternatives"]}
        facts["contrast"] = [c for c in contrast(pool, b, mv, nodes) if c["alt"] not in named][:max(0, 2 - len(named))]
        if not facts["problem"] and not facts.get("book") and not facts.get("in_master_book"):
            facts["plan"] = plan_step(b, top)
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
    # 7 pawn structure: which plan the move serves (or not), what it changes; engine verdict decides the tone
    from lab import structures as ST
    from lab.plan_play import phase
    sv = ST.move_vs_plans(b, mv)
    if phase(b) == "middlegame" and (sv["serves"] or sv["changes"] or sv["prevents_levers"]):
        facts["structure"] = dict(named=sv["named"], serves=sv["serves"][:2], prevents=sv["prevents_levers"][:2],
                                  changes=sv["changes"][:2], good=good)
    return facts


def render(f: dict) -> str:
    """Coach-style sentences built only from the facts."""
    s = []
    if f.get("forced"):
        return f"{f['san']}: {f['forced']}."
    if f.get("master_book"):
        if f.get("in_master_book"):
            s.append("Theory (master games).")
        else:
            s.append(f"Leaves master theory; masters played {', '.join(m for m, _ in f['master_book'][:3])} here.")
    elif f.get("book"):
        s.append("A named opening position.")
    if not f.get("reasons") and not any(f.get(k) for k in ("contrast", "prepares", "threat", "task", "motifs", "problem", "alternatives", "plan")):
        return " ".join(s)
    m = f.get("mistake")
    if m:
        lost = m["material_lost"]
        what = "it allows mate" if m["mate_against"] else ("it loses material" if lost >= 1 else "the position gets worse")
        s.append(f"{f['san']} is {'an' if f['cls'][0] in 'aeiou' else 'a'} {f['cls']}: {what} after {m['refutation']}.")
        sq = m.get("square")
        if sq and (sq["paper"] or sq["falls"]):
            txt = (f"The {sq['unit']} on {sq['square']} is attacked by {len(sq['attackers'])} unit(s) and defended by {len(sq['defenders'])}")
            if sq["paper"]:
                txt += ", but " + "; ".join(f"the {d} is {w}, so it only defends on paper" for d, w in sq["paper"])
            s.append(txt + ".")
        for e in m.get("motifs_against", [])[:1]:
            s.append(f"The opponent's idea is a {e['concept'].replace('-', ' ')}: {e['detail']}.")
        s.append(f"Better was {m['better']} ({m['better_line']})" + (", which wins material." if m["better_gain"] >= 1 else "."))
        return " ".join(s)
    pb = f.get("problem")
    mover = "White" if f.get("mover") == "white" else "Black"
    if pb and pb.get("kind") == "threat":
        if pb.get("mate"):
            s.append(f"The first thing to see: if {mover} did nothing, {pb['line']} would be mate.")
        elif pb.get("target"):
            s.append(f"The first thing to see: the {pb['target']} is attacked by the {pb['by']}. If {mover} did nothing, "
                     f"{pb['line']} would follow" + (f", and {pb['material']}" if pb.get('material') else "") + ".")
        else:
            s.append(f"The first thing to see: if {mover} did nothing, {pb['line']} would win material.")
        if not f.get("mistake"):
            s.append(f"{f['san']} deals with that.")
    if pb and pb.get("kind") == "pressure":
        s.append(f"There is no direct threat, but the opponent has the initiative: if {mover} did nothing, {pb['line']} "
                 f"would follow and the position would get clearly worse. This move is about defending, not improving.")
    pl = f.get("plan")
    if pl:
        head = {"won": "The position is won, so the question is how to convert",
                "lost": "The position is lost, so the question is how to resist",
                "balanced": "There is no immediate tactic",
                "mating": "The engine sees a forced mate",
                "mated": "The engine sees a forced mate against it, so the task is to resist as long as possible"}[pl["outlook"]]
        tail = "so the plan matters more than the exact move" if pl["outlook"] in ("won", "lost", "balanced") else "so look at the idea they share"
        s.append(f"{head}: {', '.join(pl['equal_moves'])} are about equally good, {tail}.")
        for bx in pl["boxed"][:1]:
            t = f"The {bx['unit']} is boxed in"
            if bx["exit"]:
                t += f"; in the engine lines it gets out with {bx['exit']}"
            s.append(t + ".")
        if pl["shared"]:
            s.append("Moves that come back in several engine lines: " + ", ".join(k for k, _ in pl["shared"]) + ".")
    for a in f.get("alternatives") or []:
        if a["outcome"].startswith("REPLY:"):
            s.append(f"Why not {a['alt']}? The answer {a['outcome'][6:]} ({a['alt_line']}).")
        else:
            s.append(f"Why not {a['alt']}? After {a['alt_line']}, {a['outcome']}.")
    for c in f.get("contrast") or []:
        if c["outcome"].startswith("ends with"):
            s.append(f"Why not {c['alt']}? With {c['best']} the line {c['outcome']}; after {c['alt_line']} it does not.")
        else:
            s.append(f"Why not {c['alt']}? After {c['alt_line']}, {c['outcome']}.")
    pr = f.get("prepares")
    if pr:
        s.append(f"{f['san']} makes {pr['move']} possible later (in the game: {pr['prepares']}): without {f['san']}, "
                 f"{pr['move']} would fail to {pr['refutation_without']}.")
    th = f.get("threat")
    if th:
        s.append(f"The threat: if the opponent ignored it, {th['line']} would follow" + (", ending in mate" if th["mate"] else (f" and {th['material']}" if th.get("material") else ", winning material")) + ".")
    for e in (f.get("motifs") or [])[:2]:
        if e["concept"] == "sacrifice":
            s.append("It is a sacrifice: material is given first and won back with interest at the end of the line.")
        else:
            s.append(f"{e['concept'].replace('-', ' ').capitalize()}: {e['detail']}.")
    tk = f.get("task")
    if tk and tk["only_one"] and (f.get("reasons") or f.get("contrast") or f.get("prepares")):
        s.append(f"After it the opponent has only one good reply ({tk['good_replies'][0]}).")
    stf = f.get("structure")
    if stf:
        if stf["named"] and not m:
            s.append(f"Structure: {stf['named'][0]}.")
        for x in stf["serves"][:1]:
            if stf["good"]:
                s.append(f"In plan terms, {f['san']} {x['why']}: {x['plan']}.")
            else:
                s.append(f"The idea fits the structure ({x['why']}: {x['plan']}), but the move fails concretely.")
        for c in stf["changes"][:1]:
            s.append(f"Structurally it {c}.")
        if stf["prevents"] and stf["good"]:
            s.append(f"It also stops the opponent's pawn lever {stf['prevents'][0]}.")
    if "missed_mate_in_one" in (f.get("reasons") or []):
        s.insert(0, f"Missed mate in one: {f.get('best_san')} was checkmate.")
    if "only_move" in (f.get("reasons") or []):
        s.append("It was the only good move.")
    return " ".join(s)
