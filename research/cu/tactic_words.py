"""Words for tactics: static exchange evaluation and the motif of a line (fork, pin, discovered attack, mate ...).

Used by the coach review to explain moves that look like they lose material but start a tactic, and why a capture
that looks free fails.
"""
from __future__ import annotations

import chess

from .basics import PN as NAME, VAL_K as VAL, balance as _bal


def _least_attacker(b: chess.Board, sq: int, col: chess.Color):
    best = None
    for a in b.attackers(col, sq):
        pt = b.piece_type_at(a)
        if pt == chess.KING and b.attackers(not col, sq):
            continue                                  # the king cannot take a defended piece
        if best is None or VAL[pt] < VAL[b.piece_type_at(best)]:
            best = a
    return best


def see_square(b: chess.Board, sq: int, col: chess.Color) -> int:
    """Material `col` wins by starting captures on sq (swap list, x-rays found as pieces leave), 0 if it should not."""
    b = b.copy(stack=False)
    gains, side, target = [], col, b.piece_type_at(sq)
    if target is None:
        return 0
    while True:
        a = _least_attacker(b, sq, side)
        if a is None:
            break
        gains.append(VAL[target])
        target = b.piece_type_at(a)
        b.remove_piece_at(sq)
        b.set_piece_at(sq, chess.Piece(target, side))
        b.remove_piece_at(a)
        side = not side
    # negamax back through the swap list
    v = 0
    for g in reversed(gains):
        v = max(0, g - v)
    return v


def see_move(b: chess.Board, m: chess.Move) -> int:
    """Static result of a move for the mover: what it captures minus what the opponent then wins on that square."""
    us = b.turn
    cap = b.piece_type_at(m.to_square)
    if b.is_en_passant(m):
        cap = chess.PAWN
    gain = VAL[cap] if cap else 0
    a = b.copy(stack=False)
    a.push(m)
    if a.is_checkmate():
        return 99
    loss = see_square(a, m.to_square, not us)
    return gain - loss


def hanging_after(b: chess.Board, m: chess.Move) -> tuple[int, int] | None:
    """After the move: the most valuable piece of the mover the opponent can win statically -> (square, value)."""
    us = b.turn
    a = b.copy(stack=False)
    a.push(m)
    best = None
    for sq in chess.SquareSet(a.occupied_co[us]):
        pt = a.piece_type_at(sq)
        if pt == chess.KING:
            continue
        g = see_square(a, sq, not us)
        if g > 0 and (best is None or g > best[1]):
            best = (sq, g)
    return best


def _targets(b: chess.Board, sq: int, us: chess.Color) -> list[int]:
    """Enemy pieces the piece on sq attacks that are worth more than it or undefended (kings included)."""
    pt = b.piece_type_at(sq)
    out = []
    for t in b.attacks(sq):
        if b.color_at(t) == (not us):
            tp = b.piece_type_at(t)
            if tp == chess.KING or VAL[tp] > VAL[pt] or not b.attackers(not us, t):
                if tp != chess.PAWN or not b.attackers(not us, t):
                    out.append(t)
    return out


def _desc(b: chess.Board, sq: int) -> str:
    return f"the {NAME[b.piece_type_at(sq)]} on {chess.square_name(sq)}" if b.piece_type_at(sq) != chess.KING else "the king"


def _motif(fen: str, line: list[str], who: chess.Color, max_moves: int = 3) -> str | None:
    """The first tactical idea in a line for side `who`: mate, fork, discovered attack/check, pin, or a winning check.
    Returns a short phrase such as 'Qg6+ forks the king and the rook on h7'."""
    b = chess.Board(fen)
    seen = 0
    try:
        from .material import outcome as _oc
        net_ = _oc(fen, list(line), who).net            # what the whole line wins: skewer/defender/deflection need it
    except Exception:    # noqa: BLE001
        net_ = 0
    for idx_, u in enumerate(line):
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            return None
        if m not in b.legal_moves:
            return None
        mine = b.turn == who
        san = b.san(m)
        recapture = bool(b.move_stack) and b.peek().to_square == m.to_square and b.is_capture(m)
        before_pins = {s for s in chess.SquareSet(b.occupied_co[not who]) if b.is_pinned(not who, s)}
        before_att = {s: set(b.attacks(s)) for s in chess.SquareSet(b.occupied_co[who])}
        bpre = b.copy(stack=False)
        b.push(m)
        if not mine or recapture:
            continue
        seen += 1
        if b.is_checkmate():
            k_ = b.king(not who)
            back_ = 0 if (not who) == chess.WHITE else 7
            if (k_ is not None and chess.square_rank(k_) == back_ and chess.square_rank(m.to_square) == back_
                    and b.piece_type_at(m.to_square) in (chess.ROOK, chess.QUEEN)):
                return f"{san} is mate on the back rank (the king is boxed in by its own pawns)"
            return f"{san} is mate"
        to = m.to_square
        checkers = list(b.checkers())
        tg = [t for t in _targets(b, to, who) if b.piece_type_at(t) != chess.KING]
        if len(checkers) == 2:
            return f"{san} is a double check"
        if checkers and to not in checkers:
            return f"{san} is a discovered check by {_desc(b, checkers[0])}" + (f", and {_desc(b, to)} attacks {_desc(b, tg[0])}"
                                                                                 if tg else "")
        # a fork is named only on pieces, and only if the line then wins one of the forked pieces
        rest = line[idx_ + 1:]
        taken, bb_ = set(), b.copy(stack=False)
        for u2 in rest[:6]:
            try:
                m2 = chess.Move.from_uci(u2)
            except ValueError:
                break
            if m2 not in bb_.legal_moves:
                break
            if bb_.turn == who and bb_.is_capture(m2):
                taken.add(m2.to_square)
            bb_.push(m2)
        tg = [t for t in tg if b.piece_type_at(t) != chess.PAWN]
        won_t = [t for t in tg if t in taken]
        if not rest[:1]:
            # the line stops at the fork: a forked piece counts if it can be won (static exchange)
            won_t = [t for t in tg if see_square(b, t, who) > 0]
        if checkers and won_t:
            return f"{san} forks the king and {_desc(b, won_t[0])}"
        if len(tg) >= 2 and won_t:
            tg.sort(key=lambda t: -VAL[b.piece_type_at(t)])
            return f"{san} forks {_desc(b, tg[0])} and {_desc(b, tg[1])}"
        # skewer: a slider hits a big piece (or the king) with a piece behind it on the same line, which the line wins
        if b.piece_type_at(to) in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            for t in chess.SquareSet(b.attacks(to)):
                if b.color_at(t) != (not who):
                    continue
                ray = chess.SquareSet(chess.ray(to, t))
                beyond = [q for q in ray if q not in chess.SquareSet(chess.between(to, t)) and q != to and q != t
                          and chess.square_distance(q, to) > chess.square_distance(t, to)]
                beyond.sort(key=lambda q: chess.square_distance(q, to))
                nxt_ = next((q for q in beyond if b.piece_at(q)), None)
                if (nxt_ is not None and b.color_at(nxt_) == (not who) and nxt_ in taken and
                        (b.piece_type_at(t) == chess.KING or VAL[b.piece_type_at(t)] > VAL[b.piece_type_at(nxt_)])
                        and b.piece_type_at(nxt_) != chess.PAWN and net_ >= 2):
                    return f"{san} skewers {_desc(b, t)}: when it moves, {_desc(b, nxt_)} behind it falls"
        # removing the defender: this capture takes a piece that was the only guard of another piece the line then wins
        if bpre.is_capture(m) and bpre.piece_at(to) is not None:
            for q in chess.SquareSet(bpre.attacks(to)):
                if (bpre.color_at(q) == (not who) and bpre.piece_type_at(q) not in (chess.PAWN, chess.KING)
                        and len(rest) >= 2 and rest[1][2:4] == chess.square_name(q)
                        and len(bpre.attackers(not who, q)) == 1 and q != to and net_ >= 2):
                    return f"{san} removes the defender of {_desc(b, q)}"
        pins = [s for s in chess.SquareSet(b.occupied_co[not who]) if b.is_pinned(not who, s) and s not in before_pins]
        pins = [s for s in pins if b.piece_type_at(s) != chess.PAWN]
        if pins:
            return f"{san} pins {_desc(b, pins[0])} to the king"
        for s, att in before_att.items():
            if s == m.from_square or b.piece_at(s) is None or b.color_at(s) != who:
                continue
            new = [t for t in set(b.attacks(s)) - att if b.color_at(t) == (not who)
                   and b.piece_type_at(t) in (chess.QUEEN, chess.ROOK, chess.KING)]
            if new:
                return f"{san} opens a discovered attack by {_desc(b, s)} on {_desc(b, new[0])}"
        if len(rest) >= 2 and seen == 1:
            try:
                r_ = chess.Move.from_uci(rest[0])
                n_ = chess.Move.from_uci(rest[1])
                if r_ in b.legal_moves:
                    guards = set(b.attacks(r_.from_square)) if b.piece_at(r_.from_square) else set()
                    c_ = b.copy(stack=False)
                    c_.push(r_)
                    if n_ in c_.legal_moves and (c_.is_capture(n_) or c_.gives_check(n_)):
                        tq = n_.to_square
                        was_guarded = tq in guards and b.piece_type_at(r_.from_square) != chess.KING
                        still = r_.to_square != tq and tq in set(c_.attacks(r_.to_square))
                        if was_guarded and not still and r_.to_square == to and tq != to and net_ >= 1:
                            nm = chess.piece_name(b.piece_type_at(r_.from_square))
                            return (f"{san} deflects the {nm}: after it takes on {chess.square_name(to)}, "
                                    f"{c_.san(n_)} follows on {chess.square_name(tq)}")
            except (ValueError, IndexError):
                pass
        if checkers and seen == 1:
            continue                                   # a plain check: look at the next move
        if seen >= max_moves:
            return None
    return None


# ------------------------------------------------------------------------------------------------ threats
def _best_capture(b: chess.Board) -> tuple[int, chess.Move | None]:
    best = (0, None)
    for m in b.legal_moves:
        if b.is_capture(m):
            g = see_move(b, m)
            if g > best[0]:
                best = (g, m)
    return best


def threat_value(x: chess.Board, t: chess.Move) -> tuple[int, str]:
    """What move t wins for the side to move in x, looking two plies ahead: the capture itself, and if t gives
    check, the best capture after the forced reply (a fork). Returns (pawns won, words)."""
    col = x.turn
    if t not in x.legal_moves:
        return 0, ""
    b0 = _bal(x, col)
    y = x.copy(stack=False)
    y.push(t)
    if y.is_checkmate():
        return 99, "mate"
    if not y.is_check():
        g = see_move(x, t) if x.is_capture(t) else 0
        if g >= 2:
            # the capturing piece may have been shielding something bigger (a pin on the queen): what does the
            # opponent take back elsewhere?
            g2, cm2 = _best_capture(y)
            if cm2 is not None and cm2.to_square != t.to_square and g2 > 0:
                g = g - g2
        cap = x.piece_type_at(t.to_square)
        return g, (f"wins the {NAME[cap]}" if g >= 2 and cap else "")
    already = {(m.from_square, m.to_square) for m in x.legal_moves if x.is_capture(m) and see_move(x, m) >= 2}
    worst, what = None, ""
    for r in y.legal_moves:
        z = y.copy(stack=False)
        z.push(r)
        g, cm = _best_capture(z)
        if cm is not None and (cm.from_square, cm.to_square) in already:
            g, cm = 0, None                    # that capture did not need the check: it is a threat of its own
        v = _bal(z, col) - b0 + g
        if worst is None or v < worst:
            worst = v
            what = (f"a check that wins the {NAME[z.piece_type_at(cm.to_square)]}" if cm is not None and g >= 2
                    else "")
    return (worst or 0), what


def parried_threat(b: chess.Board, m: chess.Move) -> str | None:
    """The opponent threat that the move m stops: 'it stops Nxc2+ (a check that wins the rook)'. The threat is found
    by letting the mover pass; it must win at least two pawns then, and no longer after m."""
    if b.is_check() or b.is_capture(m) or b.gives_check(m):
        return None
    x = b.copy(stack=False)
    x.push(chess.Move.null())
    best = None
    for t in x.legal_moves:
        if not (x.is_capture(t) or x.gives_check(t)):
            continue
        v, what = threat_value(x, t)
        if v >= 2 and (best is None or v > best[0]):
            best = (v, t, what)
    if best is None:
        return None
    v, t, what = best
    a = b.copy(stack=False)
    a.push(m)
    if t in a.legal_moves and threat_value(a, t)[0] >= 2:
        return None
    # the same piece can still go to the same square (with or without check, any promotion): nothing is stopped
    for t2 in a.legal_moves:
        if t2.from_square == t.from_square and t2.to_square == t.to_square and (
                t2.promotion or threat_value(a, t2)[0] >= 2):
            return None
    san = x.san(t)
    if what == "mate":
        return f"it stops {san}" + ("" if san.endswith("#") else " mate")
    if what and t.to_square == m.from_square and what.startswith("wins the "):
        return f"it takes the {what[9:]} out of attack"           # the attacked piece moves away
    return f"it stops {san}" + (f" ({what})" if what else ", which would win material")


def guard_left(b: chess.Board, m: chess.Move) -> str | None:
    """The move takes away the only guard of an own piece or pawn that the opponent then attacks:
    'Qe2 stops guarding the pawn on d4'. Only when that piece is attacked after the move and no longer defended."""
    col = b.turn
    pt = b.piece_type_at(m.from_square)
    if pt is None or b.is_capture(m):
        return None
    before = set(b.attacks(m.from_square))
    a = b.copy(stack=False)
    a.push(m)
    after = set(a.attacks(m.to_square))
    for q in before - after:
        if a.color_at(q) != col or a.piece_type_at(q) == chess.KING or q == m.to_square:
            continue
        if b.attackers(col, q) and len(b.attackers(col, q)) == 1 and a.attackers(not col, q) and not a.attackers(col, q):
            return (f"{chess.piece_symbol(pt).upper() if pt != chess.PAWN else ''}"
                    f"{chess.square_name(m.to_square)} stops guarding the {chess.piece_name(a.piece_type_at(q))} on "
                    f"{chess.square_name(q)}")
    return None


def weakened_squares(b: chess.Board, m: chess.Move) -> list[int]:
    """Squares that a pawn move takes away from the pawn's guard (the pawn guarded them before, no own pawn does after)."""
    if b.piece_type_at(m.from_square) != chess.PAWN:
        return []
    col = b.turn
    a = b.copy(stack=False)
    a.push(m)
    out = []
    for q in chess.SquareSet(chess.BB_PAWN_ATTACKS[col][m.from_square]):
        own_pawn_guard = [x for x in a.attackers(col, q) if a.piece_type_at(x) == chess.PAWN]
        if not own_pawn_guard:
            out.append(q)
    return out


def motif(fen: str, line: list[str], who: chess.Color, max_moves: int = 3) -> str | None:
    """As _motif, but when the idea comes later in the line, the moves before it are named too
    ("after Qxf5+ Kd6, Qf6+ forks the king and the rook on h8"), so the claim is true on the board it is read on."""
    z = _motif(fen, line, who, max_moves)
    if not z:
        return z
    b, sans = chess.Board(fen), []
    for u in line:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        sans.append(b.san(m))
        b.push(m)
    head = z.split(" ")[0]
    if head in sans and sans.index(head) > 0:
        return f"after {' '.join(sans[:sans.index(head)])}, {z}"
    return z
