"""Teaching layer v3: the checks added after the user's review of the v2 game notes.

Every claim here comes from a board count or an engine counterfactual, never from wording alone:
- key_idea          opening rule book: the critical idea against an opening (e.g. ...c5 vs the London)
- trade_check       an offered trade: is taking good for the opponent, what it changes (files, structure)
- square_battle     attackers vs defenders on a square, with pinned defenders that only count on paper
- refutation_risk   the opponent's best reply wins material even if they missed it in the game
- pawn_lever        a pawn attacks a pawn: what happens to the opponent's structure after the exchanges
- quiet_plan        a quiet move: what it prevents (pass test) and what it prepares (follow-up test)
- compare_lines     why the engine's move is better: how the two lines end (material, structure, pieces)
- enables_next      counterfactual: our next move works only because of this move (Kg2 -> Rb7)
- practical_choice  in a lost position: how many good replies the opponent has, blockade kept
"""
from __future__ import annotations

import chess

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook",
        chess.QUEEN: "queen", chess.KING: "king"}
SIDE = {True: "White", False: "Black"}

# ------------------------------------------------------------------ opening key ideas (rule book)
KEY_IDEAS = {   # ideas for the side that faces the opening system (Black vs the London, etc.)
    "London System": {
        "c5": "the critical idea against the London: it hits d4 before White has c3 in place, so White must "
              "decide about d4 at once (dxc5, c3 or e3), and ...Qb6 against b2 and d4 follows",
        "Qb6": "hits b2 and d4 at the same time: the bishop on f4 has left the queenside",
        "Bd6": "challenges the f4 bishop, the best piece of the London",
        "e5": "the central break: only good when White cannot take on e5",
    },
    "Queen's Gambit": {"c5": "hits the centre from the side", "dxc4": "takes the pawn and plays ...c5 or ...b5 next"},
    "French Defence": {"c5": "hits the base of White's pawn chain", "f6": "hits the head of the chain"},
}


KEY_SIDE = {"London System": chess.BLACK, "Queen's Gambit": chess.BLACK, "French Defence": chess.BLACK}


def key_idea(opening: str | None, san: str, color: chess.Color | None = None) -> str | None:
    if not opening:
        return None
    if color is not None and KEY_SIDE.get(opening, color) != color:
        return None
    return KEY_IDEAS.get(opening, {}).get(san.rstrip("+#"))


def material(b: chess.Board, color: chess.Color) -> int:
    return sum(VAL[p.piece_type] for p in b.piece_map().values() if p.color == color)


def net(b0: chess.Board, b1: chess.Board, us: chess.Color) -> int:
    return (material(b1, us) - material(b1, not us)) - (material(b0, us) - material(b0, not us))


def line_san(b: chess.Board, ucis: list[str]) -> str:
    moves, bb = [], b.copy()
    for u in ucis:
        m = chess.Move.from_uci(u)
        if m not in bb.legal_moves:
            break
        moves.append(m)
        bb.push(m)
    return b.variation_san(moves) if moves else ""


def play(b: chess.Board, ucis: list[str]) -> chess.Board:
    bb = b.copy()
    for u in ucis:
        m = chess.Move.from_uci(u)
        if m not in bb.legal_moves:
            break
        bb.push(m)
    return bb


# ------------------------------------------------------------------ pawn structure
def pawn_facts(b: chess.Board, color: chess.Color) -> dict:
    files = {}
    for sq in b.pieces(chess.PAWN, color):
        files.setdefault(chess.square_file(sq), []).append(sq)
    fs = sorted(files)
    islands = sum(1 for i, f in enumerate(fs) if i == 0 or fs[i - 1] != f - 1)
    isolated = [sq for f in fs for sq in files[f] if f - 1 not in files and f + 1 not in files]
    doubled = [chess.FILE_NAMES[f] for f in fs if len(files[f]) > 1]
    passed = []
    for sq in b.pieces(chess.PAWN, color):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        ahead = [s for s in b.pieces(chess.PAWN, not color)
                 if abs(chess.square_file(s) - f) <= 1 and
                 (chess.square_rank(s) > r if color else chess.square_rank(s) < r)]
        if not ahead:
            passed.append(sq)
    # connected = pawns on adjacent files that defend each other or stand side by side
    connected = set()
    for sq in b.pieces(chess.PAWN, color):
        for o in b.pieces(chess.PAWN, color):
            if o != sq and abs(chess.square_file(o) - chess.square_file(sq)) == 1 and \
                    abs(chess.square_rank(o) - chess.square_rank(sq)) <= 1:
                connected.add(sq)
    return dict(count=len(b.pieces(chess.PAWN, color)), islands=islands, isolated=isolated, doubled=doubled,
                passed=passed, connected=connected)


def half_open(b: chess.Board, color: chess.Color) -> set[int]:
    own = {chess.square_file(s) for s in b.pieces(chess.PAWN, color)}
    return {f for f in range(8) if f not in own}


def structure_changes(b0: chess.Board, b1: chess.Board, color: chess.Color, who: str) -> list[str]:
    p0, p1 = pawn_facts(b0, color), pawn_facts(b1, color)
    out = []
    if p1["islands"] > p0["islands"]:
        out.append(f"{who} pawn islands {p0['islands']} -> {p1['islands']}")
    new_iso = [s for s in p1["isolated"] if s not in p0["isolated"]]
    if new_iso:
        out.append(f"{who} " + ", ".join(chess.square_name(s) for s in new_iso) + " pawn becomes isolated")
    new_dbl = [f for f in p1["doubled"] if f not in p0["doubled"]]
    if new_dbl:
        out.append(f"{who} doubled pawns on the {'/'.join(new_dbl)}-file")
    lost_conn = [s for s in p0["connected"] if s not in p1["connected"] and s in b1.pieces(chess.PAWN, color)]
    if lost_conn:
        out.append(f"{who} " + ", ".join(chess.square_name(s) for s in lost_conn) + " pawn loses its pawn partner")
    new_passed = [s for s in p1["passed"] if s not in p0["passed"]]
    if new_passed:
        out.append(f"{who} new passed pawn on " + ", ".join(chess.square_name(s) for s in new_passed))
    opened = half_open(b1, color) - half_open(b0, color)
    if opened:
        out.append(f"the {'/'.join(chess.FILE_NAMES[f] for f in sorted(opened))}-file opens for {who} rooks")
    bp0 = len(b0.pieces(chess.BISHOP, color)) >= 2
    bp1 = len(b1.pieces(chess.BISHOP, color)) >= 2
    if bp0 and not bp1:
        out.append(f"{who} bishop pair is gone")
    return out


# ------------------------------------------------------------------ trade check
def trade_check(eng, board: chess.Board, mv: chess.Move, nodes: int = 400_000) -> str | None:
    """Our moved piece can be taken by an equal piece: is taking good for the opponent, and what changes."""
    after = board.copy()
    after.push(mv)
    us = board.turn
    mover = board.piece_at(mv.from_square)
    caps = [m for m in after.legal_moves if m.to_square == mv.to_square and
            after.piece_type_at(m.from_square) in (mover.piece_type,) and mover.piece_type != chess.PAWN]
    if not caps or after.is_check():
        return None
    take = caps[0]
    best = eng.search(after.fen(), nodes=nodes)
    if not best:
        return None
    best_them = best[0].score_cp_stm
    take_them = eng.search_move(after, take.uci(), nodes)
    bt = after.copy()
    bt.push(take)
    rec = eng.search(bt.fen(), nodes=nodes)
    if not rec:
        return None
    rmove = chess.Move.from_uci(rec[0].pv[0])
    br = bt.copy()
    br.push(rmove)
    diff = take_them - best_them  # >= -15: taking is (one of) their best options
    opp = SIDE[not us]
    trade_txt = f"{after.san(take)} {bt.san(rmove)}"
    if diff >= -15:
        verdict = f"taking is one of {opp}'s best options (eval {(-take_them) / 100:+.2f} for us after the trade)"
    else:
        verdict = (f"taking is {-diff} cp worse for {opp} than their best move: the trade would help us "
                   f"(so it is a real offer only if they misjudge it)")
    ch = structure_changes(after, br, us, "our") + structure_changes(after, br, not us, f"{opp}'s")
    txt = f"Trade check: if {opp} takes ({trade_txt}), {verdict}."
    if ch:
        txt += " It changes: " + "; ".join(ch) + "."
    return txt


# ------------------------------------------------------------------ square battle
def _pinned_to_queen(b: chess.Board, sq: int) -> str | None:
    """Piece on sq shields its own queen from an enemy slider: moving it loses the queen."""
    p = b.piece_at(sq)
    if not p or p.piece_type in (chess.QUEEN, chess.KING):
        return None
    qs = b.pieces(chess.QUEEN, p.color)
    if not qs:
        return None
    bb = b.copy()
    bb.remove_piece_at(sq)
    for q in qs:
        for a in bb.attackers(not p.color, q):
            if bb.piece_type_at(a) in (chess.BISHOP, chess.ROOK, chess.QUEEN) and not b.is_attacked_by(not p.color, q) \
                    and sq in chess.SquareSet.between(a, q):
                return f"pinned to the queen by the {NAME[b.piece_type_at(a)]} on {chess.square_name(a)}"
    return None


def square_battle(b: chess.Board, sq: int) -> str | None:
    """Count attackers and defenders of the unit on sq; defenders that are pinned only count on paper."""
    p = b.piece_at(sq)
    if not p:
        return None
    att = list(b.attackers(not p.color, sq))
    dfn = list(b.attackers(p.color, sq))
    if not att:
        return None
    real, paper = [], []
    for d in dfn:
        why = "pinned to the king" if b.is_pinned(p.color, d) else _pinned_to_queen(b, d)
        (paper if why else real).append((d, why))
    fmt = lambda s: f"{NAME[b.piece_type_at(s)]} {chess.square_name(s)}"
    txt = (f"Count on {chess.square_name(sq)} ({SIDE[p.color]}'s {NAME[p.piece_type]}): attacked {len(att)}x "
           f"({', '.join(fmt(s) for s in att)}), defended {len(dfn)}x"
           + (f" ({', '.join(fmt(s) for s, _ in real + paper)})" if dfn else ""))
    if paper:
        txt += "; but " + "; ".join(f"the {fmt(s)} is {w}, so it only defends on paper" for s, w in paper)
        txt += f" -> really {len(real)} defender(s)"
    if len(att) > len(real):
        txt += f": the {NAME[p.piece_type]} falls."
    else:
        txt += "."
    return txt if (paper or len(att) > len(real)) else None


# ------------------------------------------------------------------ refutation risk (both sides)
def refutation_risk(eng, board: chess.Board, mv: chess.Move, actual_reply: chess.Move | None,
                    best_reply: chess.Move | None = None, reply_loss: int = 0, nodes: int = 500_000) -> str | None:
    """After our move the opponent's best reply wins material by force, but they played something else."""
    from nnue_explain.coach import settled_line
    after = board.copy()
    after.push(mv)
    if after.is_game_over():
        return None
    if reply_loss < 80 or best_reply is None or (actual_reply is not None and actual_reply == best_reply):
        return None
    b2 = after.copy()
    b2.push(best_reply)
    res = eng.search(b2.fen(), nodes=nodes)
    pv = [best_reply.uci()] + (res[0].pv[:5] if res else [])
    end, line = settled_line(eng, after, pv, nodes=nodes // 2, min_plies=4)
    gained = -net(after, end, board.turn)
    if gained < 1:
        return None
    txt = (f"Risk: {SIDE[not board.turn]} can answer {line_san(after, line[:1])} and win "
           f"{gained} pawn(s) of material ({line_san(after, line)}).")
    if actual_reply is not None:
        txt += f" In the game {after.san(actual_reply)} was played, so the idea worked out - against best play it does not."
    return txt


# ------------------------------------------------------------------ pawn lever
def pawn_lever(eng, board: chess.Board, mv: chess.Move, nodes: int = 400_000) -> str | None:
    from nnue_explain.coach import settled_line
    if board.piece_type_at(mv.from_square) != chess.PAWN or board.is_capture(mv):
        return None
    us = board.turn
    after = board.copy()
    after.push(mv)
    targets = [s for s in after.attacks(mv.to_square) if after.piece_type_at(s) == chess.PAWN and
               after.color_at(s) != us]
    if not targets:
        return None
    res = eng.search(after.fen(), nodes=nodes)
    if not res:
        return None
    end, line = settled_line(eng, after, res[0].pv[:6], nodes=nodes // 2, min_plies=4)
    them = not us
    f0 = chess.square_file(mv.to_square)
    wing = range(0, 3) if f0 <= 2 else (range(5, 8) if f0 >= 5 else range(2, 6))
    ours = sum(1 for s in board.pieces(chess.PAWN, us) if chess.square_file(s) in wing)
    theirs = sum(1 for s in board.pieces(chess.PAWN, them) if chess.square_file(s) in wing)
    ch = structure_changes(after, end, them, f"{SIDE[them]}'s")
    n = net(after, end, us)
    txt = (f"Pawn lever: attacks the {chess.square_name(targets[0])} pawn ({ours} vs {theirs} pawns on that wing).")
    if ours < theirs:
        txt += (" With fewer pawns on a wing, a lever trades one of ours for one of theirs and breaks up the "
                "majority, so it is harder to make a passed pawn there.")
    if ch:
        txt += f" After {line_san(after, line)}: " + "; ".join(ch) + "."
    if n < 0:
        txt += f" It costs {-n} pawn(s) of material for that."
    return txt


# ------------------------------------------------------------------ quiet moves: prevents / prepares
def quiet_plan(eng, board: chess.Board, mv: chess.Move, nodes: int = 400_000, min_cp: int = 50) -> list[str]:
    out = []
    us = board.turn
    if board.is_check():
        return out
    after = board.copy()
    after.push(mv)
    # prevents: the opponent's best moves if we pass (top 3), measured again after our move
    nb = board.copy()
    nb.push(chess.Move.null())
    if not nb.is_check():
        ths = eng.search(nb.fen(), nodes=nodes, multipv=3)
        for th in ths:
            t = chess.Move.from_uci(th.pv[0])
            pass_score = th.score_cp_stm
            if ths[0].score_cp_stm - pass_score > 60:
                continue
            dmg = structure_changes(nb, play(nb, th.pv[:2]), us, "our")
            dmg_txt = f" (it would give {'; '.join(dmg)})" if dmg and nb.is_capture(t) else ""
            if t not in after.legal_moves or (nb.is_capture(t) and not after.is_capture(t)):
                out.append(f"Prevents {nb.san(t)}{dmg_txt}: after our move "
                           + ("there is nothing to take there." if t in after.legal_moves else "it is not possible."))
                continue
            if after.is_check():
                continue
            t_after = eng.search_move(after, t.uci(), nodes)
            if pass_score - t_after >= max(min_cp, 100):
                why = ""
                if t.to_square in after.attacks(mv.to_square):
                    why = f": our {NAME[after.piece_type_at(mv.to_square)]} now covers {chess.square_name(t.to_square)}"
                out.append(f"Prevents {nb.san(t)}{dmg_txt}: if we passed it is worth {pass_score:+d} cp for {SIDE[not us]} "
                           f"({line_san(nb, th.pv[:3])}); after our move {t_after:+d} cp{why}.")
    # prepares: our next move in the engine line, and is it worse if played right away?
    res = eng.search(after.fen(), nodes=nodes)
    if res and len(res[0].pv) >= 2:
        nxt = chess.Move.from_uci(res[0].pv[1])
        mid = play(after, res[0].pv[:1])
        reaction = nxt.from_square == mv.to_square and mid.is_attacked_by(not us, mv.to_square)
        if nxt in mid.legal_moves and not mid.is_capture(nxt) and not reaction:
            nsan = mid.san(nxt)
            pt = mid.piece_type_at(nxt.from_square)
            alts = [m for m in board.legal_moves if m.to_square == nxt.to_square and board.piece_type_at(m.from_square) == pt]
            now_ok = bool(alts)
            if now_ok:
                nxt = alts[0]
            gain = None
            if now_ok:
                s_now = eng.search_move(board, alts[0].uci(), nodes)
                s_mv = eng.search_move(board, mv.uci(), nodes)
                gain = s_mv - s_now
            if not now_ok or (gain is not None and gain >= min_cp):
                b2 = mid.copy()
                b2.push(chess.Move.from_uci(res[0].pv[1]))
                hits = [s for s in b2.attacks(nxt.to_square) if b2.color_at(s) == (not us)]
                cov = [chess.square_name(s) for s in b2.attacks(nxt.to_square)
                       if chess.square_rank(s) in (2, 3, 4, 5) and b2.piece_at(s) is None][:4]
                desc = (f"from {chess.square_name(nxt.to_square)} it hits " +
                        ", ".join(f"the {NAME[b2.piece_type_at(s)]} on {chess.square_name(s)}" for s in hits)) if hits \
                    else (f"from {chess.square_name(nxt.to_square)} it covers {', '.join(cov)}" if cov else "")
                why = "it is not possible yet" if not now_ok else f"played right away it is {gain} cp worse"
                out.append(f"Prepares {nsan} (next in the engine line; {why})" + (f": {desc}." if desc else "."))
    return out


# ------------------------------------------------------------------ compare the played line with the engine line
def compare_lines(eng, board: chess.Board, played: chess.Move, best: chess.Move, nodes: int = 400_000) -> str | None:
    from nnue_explain.coach import settled_line
    us = board.turn
    ends = {}
    for tag, m in (("played", played), ("best", best)):
        b = board.copy()
        b.push(m)
        res = eng.search(b.fen(), nodes=nodes)
        pv = res[0].pv[:6] if res else []
        end, line = settled_line(eng, b, pv, nodes=nodes // 2, min_plies=4)
        ends[tag] = (end, [m.uci()] + line)
    (ep, lp), (eb, lb) = ends["played"], ends["best"]
    diffs = []
    dm = net(ep, eb, us)
    if dm:
        diffs.append(f"material {dm:+d} for us compared with the game move")
    # structure: things that happen to us in one line and not in the other
    sp = set(structure_changes(board, ep, us, f"{SIDE[us]}'s"))
    sb = set(structure_changes(board, eb, us, f"{SIDE[us]}'s"))
    for t in sorted(sp - sb):
        diffs.append(f"avoids {t}")
    tp = set(structure_changes(board, ep, not us, f"{SIDE[not us]}'s"))
    tb = set(structure_changes(board, eb, not us, f"{SIDE[not us]}'s"))
    for t in sorted(tb - tp):
        diffs.append(t)
    kp = {t: len(ep.pieces(t, us)) for t in (chess.BISHOP, chess.KNIGHT)}
    kb = {t: len(eb.pieces(t, us)) for t in (chess.BISHOP, chess.KNIGHT)}
    for t in kp:
        if kb[t] > kp[t]:
            diffs.append(f"keeps a {NAME[t]} that is traded in the game line")
    def caps(root, ucis):
        bb, got = root.copy(), []
        for k, u in enumerate(ucis):
            m = chess.Move.from_uci(u)
            if m not in bb.legal_moves:
                break
            if bb.turn == us and bb.is_capture(m) and bb.piece_at(m.to_square):
                got.append(f"{NAME[bb.piece_type_at(m.to_square)]} {chess.square_name(m.to_square)}")
            bb.push(m)
        return got
    extra = [c for c in caps(board, lb) if c not in caps(board, lp)]
    head = [d for d in diffs if d.startswith("material")]
    rest = [d for d in diffs if not d.startswith("material")][:2]
    diffs = head + rest
    if extra:
        diffs.append("in that line we take the " + ", ".join(extra[:3]))
    if not diffs:
        return None
    return (f"Why {board.san(best)}: compare {line_san(board, lb)} with {line_san(board, lp)}. "
            f"With {board.san(best)}: " + "; ".join(diffs) + ".")


# ------------------------------------------------------------------ counterfactual: this move enables the next one
def enables_next(eng, board: chess.Board, mv: chess.Move, game_moves: list[chess.Move], ply: int,
                 nodes: int = 600_000, min_cp: int = 120, horizon: int = 4) -> str | None:
    """Replay the game's next moves twice: after this move, and as if we had passed instead.
    The first later move of ours that is much worse without this move shows what it prepared."""
    real = board.copy()
    real.push(mv)
    cf = board.copy()
    cf.push(chess.Move.null())
    if cf.is_check():
        return None
    seq = game_moves[ply + 1: ply + 1 + horizon]
    played = []
    for k, m in enumerate(seq):
        if m not in cf.legal_moves or m not in real.legal_moves:
            if k % 2 == 1 and m in real.legal_moves:
                return f"It prepares {real.san(m)}: without {board.san(mv)} that move is not possible."
            return None
        if k % 2 == 1:  # our move
            s_real = eng.search_move(real, m.uci(), nodes)
            s_cf = eng.search_move(cf, m.uci(), nodes)
            if s_real - s_cf >= min_cp:
                msan = real.san(m)
                cb = cf.copy()
                cb.push(m)
                res = eng.search(cb.fen(), nodes=nodes)
                refut = line_san(cb, res[0].pv[:5]) if res else ""
                seq_txt = line_san(board.copy() if False else real_root(board, mv), [x.uci() for x in played + [m]])
                return (f"It prepares {seq_txt}: without {board.san(mv)}, {msan} would be {s_real - s_cf} cp worse"
                        + (f", because of {refut}" if refut else "") + ".")
        played.append(m)
        real.push(m)
        cf.push(m)
    return None


def real_root(board: chess.Board, mv: chess.Move) -> chess.Board:
    b = board.copy()
    b.push(mv)
    return b


# ------------------------------------------------------------------ practical chances
def good_replies(eng, b: chess.Board, nodes: int = 400_000, window: int = 100) -> tuple[int, list[str]]:
    res = eng.search(b.fen(), nodes=nodes, multipv=6)
    if not res:
        return 0, []
    top = res[0].score_cp_stm
    ok = [r for r in res if top - r.score_cp_stm <= window]
    return len(ok), [b.san(chess.Move.from_uci(r.move)) for r in ok]


def practical_choice(eng, board: chess.Board, played: chess.Move, best: chess.Move, eval_us: int,
                     nodes: int = 400_000) -> str | None:
    """Only for clearly worse positions: compare how hard each move makes it for the opponent."""
    if eval_us > -250:
        return None
    us = board.turn
    out = []
    counts = {}
    for tag, m in (("played", played), ("best", best)):
        b = board.copy()
        b.push(m)
        counts[tag] = good_replies(eng, b, nodes)
    (np_, lp), (nb, lb) = counts["played"], counts["best"]
    out.append(f"Practical view (we are clearly worse after both moves): after {board.san(played)} {SIDE[not us]} has "
               f"{np_} move(s) that keep the full advantage ({', '.join(lp)}); after {board.san(best)} {nb} ({', '.join(lb)}).")
    if np_ < nb:
        out.append(f"So {board.san(played)} asks more of the opponent: a practical try.")
    # blockade: the opponent's most advanced passed pawn, is its promotion square still covered?
    passed = pawn_facts(board, not us)["passed"]
    if passed:
        adv = max(passed, key=lambda s: chess.square_rank(s) if not us else 7 - chess.square_rank(s))
        prom = chess.square(chess.square_file(adv), 7 if not us else 0)
        b = board.copy()
        b.push(played)
        cover = [s for s in b.attackers(us, prom) if b.piece_type_at(s) != chess.KING] + \
            ([prom] if b.color_at(prom) == us else [])
        if cover:
            out.append(f"It keeps {chess.square_name(prom)} (the promotion square of the {chess.square_name(adv)} pawn) "
                       f"under control: " + ", ".join(f"{NAME[b.piece_type_at(s)]} {chess.square_name(s)}" for s in cover)
                       + ". Giving back material while the pawn stays blocked is the idea.")
    return " ".join(out)
