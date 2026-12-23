"""What an engine line accomplishes, in words: the "why" behind the best move.

    effect(fen, pv, who) -> list of short facts about what the line changes for side `who`
    why_best(board, lines) -> one or two sentences: what the best move does and what the alternative misses

The line is read to its last quiet point (no capture pending, no check), and the position there is compared with the
start: material, which pieces were traded and what kind of ending it leaves, passed pawns, new enemy pawn weaknesses,
king safety, rooks on open files / the 7th rank, pieces on outposts, and activity (number of moves).
"""
from __future__ import annotations

import re

import functools

import chess

from . import endgame_ideas as EG
from . import structures as ST

V = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
PN = {chess.PAWN: "pawns", chess.KNIGHT: "knights", chess.BISHOP: "bishops", chess.ROOK: "rooks", chess.QUEEN: "queens"}
PN1 = {chess.KNIGHT: "a knight", chess.BISHOP: "a bishop", chess.ROOK: "a rook", chess.QUEEN: "the queen", chess.PAWN: "a pawn"}


def _quiet_end(fen: str, pv: list[str], plies: int = 10, first: bool = False,
               same_square: bool = True) -> tuple[chess.Board, list[chess.Move]]:
    x, ms = _quiet_end0(fen, tuple(pv[:plies]), plies, first, same_square)
    return x.copy(), list(ms)


@functools.lru_cache(maxsize=4000)
def _quiet_end0(fen: str, pv: tuple, plies: int, first: bool, same_square: bool) -> tuple:
    """The line up to its last quiet point (or, first=True, its first quiet point: the move and its forced part)."""
    b = chess.Board(fen)
    ms = []
    t = b.copy()
    for u in pv[:plies]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in t.legal_moves:
            break
        ms.append(m)
        t.push(m)
    end = 0
    if first and ms and not b.is_capture(ms[0]) and not b.gives_check(ms[0]) and not ms[0].promotion:
        x = chess.Board(fen)
        x.push(ms[0])
        return x, ms[:1]
    for i, m in enumerate(ms):
        cap = b.is_capture(m)
        b.push(m)
        if b.is_checkmate():
            end = i + 1
            break
        nxt = ms[i + 1] if i + 1 < len(ms) else None
        if nxt is None:
            recapture = cap and i > 0 and ms[i - 1].to_square == m.to_square
            if (not cap or recapture) and not b.is_check():
                end = i + 1
        elif not b.is_check() and not b.is_capture(nxt):
            end = i + 1
            if first:
                break
        elif first and same_square and not b.is_check() and b.is_capture(nxt) and nxt.to_square != m.to_square:
            # the move's own exchange is over; a capture elsewhere starts a new exchange that the move is not
            # credited with (it is "what follows", said separately)
            end = i + 1
            break
    x = chess.Board(fen)
    for m in ms[:end]:
        x.push(m)
    return x, ms[:end]


def _sq(p):
    if isinstance(p, dict):
        p = p.get("square")
    return p if isinstance(p, int) else chess.parse_square(p)


def _pawns_only(w: int, b: int) -> chess.Board:
    x = chess.Board(None)
    for c, mask in ((True, w), (False, b)):
        for s in chess.SquareSet(mask):
            x.set_piece_at(s, chess.Piece(chess.PAWN, c))
    return x


@functools.lru_cache(maxsize=20000)
def _passed0(w, b, col) -> frozenset:          # both depend on the pawns alone, and lines repeat the same pawns often
    return frozenset(_sq(p) for p in ST.passed_pawns(_pawns_only(w, b), col))


@functools.lru_cache(maxsize=20000)
def _weak0(w, b, col) -> frozenset:
    return frozenset((k, _sq(p)) for k, lst in ST.weak_pawns(_pawns_only(w, b), col).items() for p in lst)


def _passed(b, col):
    return _passed0(b.pieces_mask(chess.PAWN, True), b.pieces_mask(chess.PAWN, False), col)


def _weak(b, col):
    return _weak0(b.pieces_mask(chess.PAWN, True), b.pieces_mask(chess.PAWN, False), col)


def _shelter(b, col):
    k = b.king(col)
    if k is None:
        return 0
    d = 1 if col == chess.WHITE else -1
    f, r = chess.square_file(k), chess.square_rank(k)
    return sum(1 for ff in (f - 1, f, f + 1) for rr in (r + d, r + 2 * d)
               if 0 <= ff <= 7 and 0 <= rr <= 7 and b.piece_at(chess.square(ff, rr)) == chess.Piece(chess.PAWN, col))


def effect(fen: str, pv: list[str], who: chess.Color, cp_end: float | None = None, base_fen: str | None = None,
           first: bool = True, plies: int = 10) -> list[str]:
    """Facts about what the line does for `who`. cp_end: evaluation for `who` at the end (centipawns), if known.
    base_fen: count material from this earlier position (the one before the opponent's capture that this line
    answers), so taking back a piece is not called winning material."""
    b0 = chess.Board(fen)
    bm = chess.Board(base_fen) if base_fen else b0
    b1, ms = _quiet_end(fen, pv, plies, first)
    if not ms:
        return []
    them = not who
    out = []
    if b1.is_checkmate():
        return ["it mates"] if b1.turn == them else ["mate cannot be stopped any more; this move makes it take longest"]
    # material: counted over the whole forced capture sequence (captures and checks anywhere), so a capture that
    # is answered by an exchange elsewhere is not called a win; trades below use the move's own window
    # the forced sequence = the move and the captures/checks that follow on any square, up to the first quiet point;
    # a gain is claimed only if the end of the quoted line agrees (the smaller of the two is named)
    b1m, msm = _quiet_end(fen, pv, plies, True, same_square=False)
    b1_trades = b1

    def _d(x):
        return sum(V[pt] * ((len(x.pieces(pt, who)) - len(x.pieces(pt, them))) - (len(bm.pieces(pt, who)) - len(bm.pieces(pt, them))))
                   for pt in V)
    _, _ = _quiet_end(fen, pv, plies, False)
    tend = chess.Board(fen)
    for m_ in [chess.Move.from_uci(u) for u in pv[:plies]]:
        if m_ not in tend.legal_moves:
            break
        tend.push(m_)
    d_forced, d_line = _d(b1m), _d(tend)
    if d_line < d_forced:
        b1m, msm = tend, list(tend.move_stack)
    b1 = b1m
    d = min(d_forced, d_line)
    if d > 0:
        # name it by the pieces (a rook for a knight is "the exchange", never "two pawns")
        won_, lost_ = [], []
        rbm = b0.copy(stack=False)
        for m in msm:
            cap = rbm.piece_at(m.to_square) if rbm.is_capture(m) else None
            if rbm.is_en_passant(m):
                cap = chess.Piece(chess.PAWN, not rbm.turn)
            if cap:
                (won_ if cap.color == them else lost_).append(cap.piece_type)
            rbm.push(m)
        if base_fen and bm.fen() != b0.fen():
            # material taken by the opponent before this line (the capture this line answers)
            for pt in V:
                diff = len(bm.pieces(pt, who)) - len(b0.pieces(pt, who))
                lost_ += [pt] * max(0, diff)
                diff2 = len(bm.pieces(pt, them)) - len(b0.pieces(pt, them))
                won_ += [pt] * max(0, diff2)
        from .material import cancel, name_trade
        words = name_trade(*cancel(won_, lost_))
        mat0 = sum(V.get(p.piece_type, 0) * (1 if p.color == who else -1) for p in bm.piece_map().values())
        verb = "it wins back " if mat0 < 0 and d <= -mat0 else "it wins "
        # the gain comes later in the sequence (not from the move's own exchange): say so, and name the capture
        d_own = _d(b1_trades)
        if d_own <= 0 and verb == "it wins ":
            tb_ = b0.copy(stack=False)
            gain_san = None
            for m_ in msm:
                if tb_.turn == who and tb_.is_capture(m_) and m_ != msm[0]:
                    gain_san = gain_san or tb_.san(m_)
                tb_.push(m_)
            if gain_san:
                verb = f"it starts a sequence in which {gain_san} wins "
        if words:
            out.append(verb + words)
        else:
            out.append("it wins " + {1: "a pawn", 2: "two pawns", 3: "a piece", 4: "a piece and a pawn", 5: "a rook"}.get(
                d, "the queen" if d >= 9 else "decisive material"))
    b1 = b1_trades
    # trades
    traded = [pt for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)
              if len(b1.pieces(pt, who)) < len(b0.pieces(pt, who)) and len(b1.pieces(pt, them)) < len(b0.pieces(pt, them))]
    minors = (chess.KNIGHT, chess.BISHOP)
    if not any(pt in traded for pt in minors):
        lost_me = [pt for pt in minors if len(b1.pieces(pt, who)) < len(b0.pieces(pt, who))]
        lost_them = [pt for pt in minors if len(b1.pieces(pt, them)) < len(b0.pieces(pt, them))]
        if lost_me and lost_them:
            out.append(f"it trades {PN1[lost_me[0]]} for {PN1[lost_them[0]]}")
    if traded:
        # the move itself trades only if it is a capture by (or of) that piece type; otherwise the line leads to it
        m_first = chess.Move.from_uci(pv[0]) if pv else None
        own_trade = m_first is not None and b0.is_capture(m_first) and (
            b0.piece_type_at(m_first.from_square) in traded or b0.piece_type_at(m_first.to_square) in traded) and \
            b0.piece_type_at(m_first.from_square) != chess.PAWN
        out.append(("it trades " if own_trade or not (m_first and b0.is_capture(m_first)) else "it leads to a trade of ")
                   + " and ".join(PN[pt] for pt in traded))
    k0, k1 = EG.kind(b0), EG.kind(b1)
    pieces_before = sum(len(b0.pieces(pt, c)) for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN) for c in (True, False))
    pieces_after = sum(len(b1.pieces(pt, c)) for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN) for c in (True, False))
    if traded and pieces_after <= 4 and (k1 != k0 or pieces_after < pieces_before):
        verdict = ""
        if cp_end is not None:
            verdict = (" that is winning" if cp_end >= 250 else " that is clearly better" if cp_end >= 100 else
                       " that holds" if cp_end > -100 else " that is difficult" if cp_end > -250 else " that is lost")
            verdict += f" ({cp_end / 100:+.1f})"
        names = {"pawn ending": "a king-and-pawn ending", "rook ending": "a rook ending", "queen ending": "a queen ending",
                 "opposite-coloured bishops": "an opposite-coloured bishop ending",
                 "same-coloured bishops": "a bishop ending", "minor-piece ending": "a minor-piece ending"}
        if k1 in names:
            out.append(f"it goes into {names[k1]}{verdict}")
    # passed pawns
    p0, p1 = _passed(b0, who), _passed(b1, who)
    f0 = {chess.square_file(p) for p in p0}
    new = sorted(p for p in p1 if chess.square_file(p) not in f0)
    if new:
        fs_ = sorted({chess.FILE_NAMES[chess.square_file(p)] for p in new})
        out.append(f"it creates a passed pawn on the {fs_[0]}-file" if len(fs_) == 1 else
                   "it creates passed pawns on the " + " and ".join(x + "-" for x in fs_[:-1]) + f"{fs_[-1]}-files")
    else:
        # follow the side's own pawn moves: a passed pawn that actually moved and is still passed at the end
        rbp, path = b0.copy(stack=False), {}
        for m in ms:
            if rbp.turn == who and rbp.piece_type_at(m.from_square) == chess.PAWN:
                start = next((k for k, v in path.items() if v == m.from_square), m.from_square)
                path[start] = m.to_square
            rbp.push(m)
        adv = [(s0, s1_) for s0, s1_ in path.items() if s0 in p0 and s1_ in p1 and s0 != s1_]
        if adv:
            out.append(f"it pushes the passed pawn to {chess.square_name(adv[0][1])}")
    # enemy weaknesses
    w0, w1 = _weak(b0, them), _weak(b1, them)
    sq_w0 = {p for _, p in w0}
    # a weakness is only credited to the line if that pawn was not already weak in some way before it
    nw = sorted([x for x in w1 - w0 if x[1] not in sq_w0], key=lambda x: x[0]) if pieces_after > 4 else []
    if nw:
        by = {}
        for k, p in nw:
            by.setdefault(p, set()).add(k)
        p, ks = sorted(by.items(), key=lambda x: -len(x[1]))[0]
        k = " ".join(sorted(ks, key=["doubled", "isolated", "backward"].index))
        out.append(f"it leaves the opponent {'an' if k[0] in 'aeiou' else 'a'} {k} pawn on {chess.square_name(p)}")
    wf0 = {chess.square_file(p) for _, p in _weak(b0, who)}
    ow = {(k, p) for k, p in _weak(b1, who) - _weak(b0, who) if chess.square_file(p) not in wf0}
    # king safety
    s0, s1 = _shelter(b0, them), _shelter(b1, them)
    shelter_caps = False
    rbs = b0.copy(stack=False)
    for m in ms:
        if rbs.turn == who and rbs.piece_at(m.to_square) == chess.Piece(chess.PAWN, them) and b0.king(them) is not None \
                and chess.square_distance(m.to_square, b0.king(them)) <= 2:
            shelter_caps = True
        rbs.push(m)
    if s1 < s0 and shelter_caps and b1.pieces(chess.QUEEN, who):
        out.append("it strips pawns from in front of the enemy king")
    if (b0.has_castling_rights(them) and not b1.has_castling_rights(them) and not
            any(b0.is_castling(m) for m in ms if b0.color_at(m.from_square) == them)):
        # only when it is forced: after the first move every legal reply gives up the right (a check that can be
        # blocked leaves the choice to the opponent)
        fb = b0.copy(stack=False)
        if ms and ms[0] in fb.legal_moves:
            fb.push(ms[0])
            forced = all(not (lambda x: (x.push(r), x.has_castling_rights(them))[1])(fb.copy(stack=False))
                         for r in fb.legal_moves)
            if forced:
                out.append("the enemy king can no longer castle")
    # checks that drive the enemy king out
    rb2, kmoves = b0.copy(stack=False), 0
    for m in ms:
        if rb2.turn == them and rb2.is_check() and rb2.piece_type_at(m.from_square) == chess.KING:
            kmoves += 1
        rb2.push(m)
    if kmoves and b1.pieces(chess.QUEEN, who):
        ek = b1.king(them)
        if ek is not None and (chess.square_rank(ek) not in ((0, 1) if them == chess.WHITE else (6, 7))):
            out.append(f"the checks drive the enemy king to {chess.square_name(ek)}, out in the open")
    # promotion, king march
    if any(m.promotion for m in ms) and len(b1.pieces(chess.QUEEN, who)) > len(b0.pieces(chess.QUEEN, who)):
        out.append("the pawn promotes")
    k0, k1_ = b0.king(who), b1.king(who)
    if k0 is not None and k1_ is not None and k0 != k1_:
        fwd = (chess.square_rank(k1_) - chess.square_rank(k0)) * (1 if who == chess.WHITE else -1)
        deep = chess.square_rank(k1_) >= 4 if who == chess.WHITE else chess.square_rank(k1_) <= 3
        if fwd >= 2 and deep and not b1.pieces(chess.QUEEN, them):
            out.append(f"the king walks in to {chess.square_name(k1_)}")
    # rooks and outposts: only the pieces that moved in the line
    rb, moved_to = b0.copy(stack=False), set()
    for m in ms:
        if rb.turn == who and chess.square_file(m.from_square) != chess.square_file(m.to_square):
            moved_to.add(m.to_square)
        rb.push(m)
    for sq in b1.pieces(chess.ROOK, who):
        f = chess.square_file(sq)
        if sq not in b0.pieces(chess.ROOK, who) and sq in moved_to and \
                not any(chess.square_file(r) == f for r in b0.pieces(chess.ROOK, who)):
            if not any(b1.piece_type_at(chess.square(f, r)) == chess.PAWN for r in range(8)):
                foe = any(chess.square_file(x) == f for bb_ in (b0, b1) for x in bb_.pieces(chess.ROOK, not who) | bb_.pieces(chess.QUEEN, not who))
                out.append(f"the rook {'contests' if foe else 'takes'} the open {chess.FILE_NAMES[f]}-file")
            elif chess.square_rank(sq) == (6 if who == chess.WHITE else 1):
                out.append("the rook reaches the 7th rank")
            break
    outp = {_sq(x) for x in ST.outposts(b1, who)}
    for sq in b1.pieces(chess.KNIGHT, who):
        if sq in outp and sq not in b0.pieces(chess.KNIGHT, who):
            out.append(f"the knight lands on the outpost {chess.square_name(sq)}")
    if ow and out and not d > 0 and pieces_after > 4:
        k, p = sorted(ow)[0]
        out.append(f"(at the cost of {'an' if k[0] in 'aeiou' else 'a'} {k} pawn on {chess.square_name(p)})")
    # one material truth for every sentence: a "wins" claim must survive the shared count (cu.material)
    if any(x.startswith(("it wins", "it starts a sequence in which")) for x in out):
        from .material import outcome as _oc
        oc_ = _oc(fen, pv, who, plies, base_fen)
        if not oc_.gain:
            out = [x for x in out if not x.startswith(("it wins", "it starts a sequence in which"))]
        elif oc_.promoted and not oc_.won:
            out = [("it promotes the pawn on " + oc_.promoted[0][0]) if x.startswith(("it wins", "it starts a sequence in which")) else x
                   for x in out]
    return out


def negate(fact: str, alt: str) -> str:
    """'it trades rooks' -> 'Re3 keeps the rooks on'."""
    import re
    m = re.match(r"it trades (.+)", fact)
    if m and " for " in m.group(1):
        return f"{alt} does not make that trade"
    if m:
        return f"{alt} keeps the {m.group(1)} on"
    m = re.match(r"it goes into (.+?)( that .*)?$", fact)
    if m:
        return f"{alt} does not go into {m.group(1)}"
    m = re.match(r"it wins (.+)", fact)
    if m:
        return f"{alt} does not win {m.group(1)}"
    if fact.startswith("it creates a passed pawn"):
        return f"{alt} does not create that passed pawn"
    if fact.startswith("it pushes the passed pawn"):
        return f"{alt} does not push the passed pawn as far"
    m = re.match(r"the rook (?:takes|contests) the open (.+)", fact)
    if m:
        return f"with {alt} the rook does not get the open {m.group(1)}"
    if fact.startswith("it leaves the opponent"):
        return f"{alt} does not create that weakness"
    if fact == "it mates":
        return f"{alt} does not mate"
    return f"{alt} misses this ({fact})"


def _saves(b: chess.Board, m: chess.Move) -> str | None:
    """The moved piece was attacked (by a cheaper piece, or undefended) and is safe after the move."""
    from .tactic_words import see_square
    us = b.turn
    pt = b.piece_type_at(m.from_square)
    if pt in (None, chess.KING, chess.PAWN) or b.is_capture(m):
        return None
    if see_square(b, m.from_square, not us) <= 0:
        return None
    a = b.copy(stack=False)
    a.push(m)
    if see_square(a, m.to_square, not us) > 0:
        return None
    return f"it saves the attacked {PN1[pt].split()[-1]}"


def _uncovered(b: chess.Board, pv: list[str], us: chess.Color) -> str | None:
    """The move opens the line of a piece behind it to a bigger or loose enemy piece, and that piece falls in the line."""
    m = chess.Move.from_uci(pv[0])
    a = b.copy(stack=False)
    a.push(m)
    for s in chess.SquareSet(a.occupied_co[not us]):
        pt = a.piece_type_at(s)
        if V.get(pt, 0) < 3 or pt == chess.KING:
            continue
        for z in a.attackers(us, s) - b.attackers(us, s):
            if z != m.to_square and m.from_square in chess.SquareSet.between(z, s) and any(u[:4] == chess.square_name(z) + chess.square_name(s) for u in pv[2:5:2]):
                return (f"it opens the line of the {chess.piece_name(a.piece_type_at(z))} on {chess.square_name(z)} to the {chess.piece_name(pt)} on {chess.square_name(s)}"
                        + (", with check" if a.is_check() else ""))
    return None


def _sacrifice(b: chess.Board, pv: list[str], us: chess.Color, cp: float) -> str | None:
    """The move's own window gives up material while the engine still likes the position: name it a sacrifice and
    say what it is for (an attack on the king, or material that comes back later in the line)."""
    bad = cp is None or cp < -100
    bm = b          # counted from the board itself: not recapturing is not a sacrifice of what was already taken

    def mat(x):
        return sum(V.get(p.piece_type, 0) * (1 if p.color == us else -1) for p in x.piece_map().values())
    w, _ = _quiet_end(b.fen(), pv, 10, True)
    lost = mat(bm) - mat(w)
    pieces_lost = sum(max(0, len(bm.pieces(pt, us)) - len(w.pieces(pt, us)))
                      for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN))
    if lost < 2 and not (lost >= 1 and pieces_lost):
        return None
    t = b.copy(stack=False)
    checks, n = 0, 0
    for u in pv[:12]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in t.legal_moves:
            break
        if t.turn == us and t.gives_check(m):
            checks += 1
        t.push(m)
        n += 1
    ek = t.king(not us)
    aim = 0
    if ek is not None:
        zone = chess.SquareSet(chess.BB_KING_ATTACKS[ek])
        aim = sum(1 for sq in zone for a in t.attackers(us, sq) if t.piece_type_at(a) not in (chess.PAWN, chess.KING))
    back = mat(t) - mat(bm)
    from .material import cancel, name_trade
    # name what is given, from the window's captures
    gone = [pt for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)
            for _ in range(max(0, len(bm.pieces(pt, us)) - len(w.pieces(pt, us))))]
    got = [pt for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)
           for _ in range(max(0, len(bm.pieces(pt, not us)) - len(w.pieces(pt, not us))))]
    what = name_trade(*cancel(gone, got)) or "material"
    promo = None
    tp = b.copy(stack=False)
    for u in pv[:12]:
        try:
            m_ = chess.Move.from_uci(u)
        except ValueError:
            break
        if m_ not in tp.legal_moves:
            break
        if m_.promotion and tp.turn == us:
            promo = chess.FILE_NAMES[chess.square_file(m_.to_square)]
        tp.push(m_)
    if promo and not bad:
        return f"it gives {what} so that the {promo}-pawn promotes"
    if bad:
        if back >= 0:
            return None                  # the material comes back within the line: nothing is given up
        gone2 = [pt for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)
                 for _ in range(max(0, len(bm.pieces(pt, us)) - len(t.pieces(pt, us))))]
        got2 = [pt for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)
                for _ in range(max(0, len(bm.pieces(pt, not us)) - len(t.pieces(pt, not us))))]
        return f"it gives up {name_trade(*cancel(gone2, got2)) or what} over the line"
    d = _uncovered(b, pv, us)
    if d:
        return d
    if checks >= 2 or aim >= 3:
        why = "for an attack on the king" + (f" ({checks} checks follow in the line)" if checks >= 2 else "")
    elif back >= 0:
        why = "and the line wins it back"
    else:
        why = "for activity (the engine sees enough play for it)"
    return f"it sacrifices {what} {why}"


def _threat_after(b: chess.Board, m0: chess.Move) -> str | None:
    """What the move threatens if the opponent ignores it: mate, a capture that wins material, or a pawn push that
    traps a piece. Returns 'it threatens f5, trapping the bishop on g6' and the like."""
    from .tactic_words import see_move, see_square
    us = b.turn
    a = b.copy(stack=False)
    a.push(m0)
    if a.is_check() or a.is_game_over():
        return None
    if b.is_capture(m0) and a.attackers(not us, m0.to_square):
        return None                                    # a capture that can be taken back: the point is the exchange
    x = a.copy(stack=False)
    x.push(chess.Move.null())
    best_ = None
    for mm in x.legal_moves:
        if x.gives_check(mm):
            y = x.copy(stack=False)
            y.push(mm)
            if y.is_checkmate():
                return f"it threatens {x.san(mm)}" + ("" if x.san(mm).endswith("#") else " mate")
    for mm in x.legal_moves:
        if x.is_capture(mm):
            from .tactic_words import threat_value as _tv
            g = _tv(x, mm)[0]                  # counts pins: a pinned capturer wins nothing
            if g >= 2 and mm in b.legal_moves and m0.from_square != mm.from_square:
                try:
                    if _tv(b, mm)[0] >= g:
                        continue                 # already possible before the move: not a new threat
                except Exception:    # noqa: BLE001
                    pass
            if g >= 2 and (best_ is None or g > best_[0]):
                best_ = (g, f"it threatens {x.san(mm)}, winning material")
        elif x.piece_type_at(mm.from_square) == chess.PAWN and not mm.promotion:
            y = x.copy(stack=False)
            y.push(mm)
            if y.is_check():
                # a pawn check that also hits a piece is a fork, not a trap
                hit = [t for t in y.attacks(mm.to_square) if y.color_at(t) == y.turn and
                       y.piece_type_at(t) in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)]
                if hit and (best_ is None or best_[0] < 3):
                    t = max(hit, key=lambda q: {2: 3, 3: 3, 4: 5, 5: 9}[y.piece_type_at(q)])
                    best_ = (3, f"it threatens {x.san(mm)}, forking the king and the "
                                f"{chess.piece_name(y.piece_type_at(t))} on {chess.square_name(t)}")
                continue
            for t in y.attacks(mm.to_square):
                p = y.piece_at(t)
                if p and p.color != us and p.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                    # the attacked piece has no safe square: the push traps it
                    z = y.copy(stack=False)
                    z.turn = not us
                    def _escape_ok(q, z=z):
                        w = z.copy(stack=False)
                        w.push(q)
                        if see_square(w, q.to_square, us) <= 0:
                            return True
                        # an escape with tempo: a check, or an attack on a piece at least as valuable
                        if w.is_check():
                            return True
                        mover_v = {chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}.get(w.piece_type_at(q.to_square), 0)
                        return any(w.color_at(v) == us and {chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5,
                                   chess.QUEEN: 9, chess.KING: 100}.get(w.piece_type_at(v), 0) >= mover_v
                                   for v in w.attacks(q.to_square))
                    safe = [q for q in z.legal_moves if q.from_square == t and _escape_ok(q)]
                    if not safe and see_square(y, t, us) > 0:
                        g = 3 if p.piece_type in (chess.KNIGHT, chess.BISHOP) else 5 if p.piece_type == chess.ROOK else 9
                        if best_ is None or g > best_[0]:
                            best_ = (g, f"it threatens {x.san(mm)}, trapping the {chess.piece_name(p.piece_type)} on "
                                        f"{chess.square_name(t)}")
    if best_ is None:
        return None
    # only a new threat: the same capture must not have been available before the move
    if best_[1].startswith("it threatens") and "winning material" in best_[1]:
        bb = b.copy(stack=False)
        bb.push(chess.Move.null())
        san_ = best_[1].split()[2].rstrip(",")
        try:
            if see_move(bb, bb.parse_san(san_)) >= 2:
                return None
        except ValueError:
            pass
        # a single attacked piece that can simply step away: it is attacked, nothing is won yet
        try:
            mm_ = x.parse_san(san_)
            tg_ = mm_.to_square
            n_thr = sum(1 for q in x.legal_moves if x.is_capture(q) and see_move(x, q) >= 2)
            if n_thr == 1 and a.piece_type_at(tg_) in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                for q in a.legal_moves:
                    if q.from_square != tg_:
                        continue
                    w_ = a.copy(stack=False); w_.push(q)
                    if not w_.is_attacked_by(us, q.to_square):
                        return f"it attacks the {chess.piece_name(a.piece_type_at(tg_))} on {chess.square_name(tg_)}"
        except Exception:    # noqa: BLE001
            pass
    return best_[1]


def why_best(b: chess.Board, lines: list, played: str | None = None, played_line=None,
             base_fen: str | None = None) -> str | None:
    """Why the engine prefers its move: what the move itself does (with its forced follow-up), what it prepares, and
    what the alternative (the move played or the next best) does not. Facts from late in the line are only used when
    they change the result (an ending reached, a promotion, the king walking in)."""
    if not lines or not lines[0].pv:
        return None
    from .review import move_purpose
    us = b.turn
    best = lines[0]
    cp_best = best.cp if best.mate is None else (10000 if best.mate > 0 else -10000)
    m0 = chess.Move.from_uci(best.pv[0])
    san = b.san(m0)
    eb = effect(b.fen(), best.pv, us, cp_best, base_fen, first=True)
    late = [x for x in effect(b.fen(), best.pv, us, cp_best, base_fen, first=False)
            if x not in eb and ("ending" in x or "promotes" in x or "walks in" in x or x == "it mates")]
    sv = _saves(b, m0)
    if sv:
        eb.insert(0, sv)
    if not eb:
        eb = [move_purpose(b, m0)]
        if base_fen and b.is_capture(m0):
            bm_ = chess.Board(base_fen)
            if bm_.color_at(m0.to_square) == us:          # our piece stood there before the opponent took it
                eb = [f"takes back the {chess.piece_name(b.piece_type_at(m0.to_square))}"]
    # template purposes are checked against the line itself
    own_next = []
    tt = b.copy(stack=False)
    for u in best.pv[:10]:
        try:
            mm = chess.Move.from_uci(u)
        except ValueError:
            break
        if mm not in tt.legal_moves:
            break
        if tt.turn == us:
            own_next.append(mm)
        tt.push(mm)
    fixed = []

    def _pawn_can_hit(sq: int, by: chess.Color) -> bool:
        """An enemy pawn on a neighbouring file can still advance to attack sq (so sq is no outpost)."""
        f, r = chess.square_file(sq), chess.square_rank(sq)
        for q in b.pieces(chess.PAWN, by):
            if abs(chess.square_file(q) - f) == 1:
                rq = chess.square_rank(q)
                if (by == chess.WHITE and rq < r) or (by == chess.BLACK and rq > r):
                    return True
        return False
    for x in eb:
        if "a piece to a strong square" in x and _pawn_can_hit(m0.to_square, not us):
            continue                                   # a pawn can chase the piece away: not a strong square
        mp = re.match(r"(?:it )?prepares ([a-h][1-8])", x)
        if mp and not any(chess.square_name(mm.to_square) == mp.group(1) for mm in own_next[1:3]):
            continue                                   # the advance it "prepares" does not come within two moves
        if re.match(r"(?:it )?(improves the|a waiting pawn move|a quiet pawn move)", x):
            try:
                from .explain import line_plan
                lp = line_plan(b.fen(), best.pv, 10).get("white" if us == chess.WHITE else "black", {}).get("facts", [])
                pc = chess.piece_name(b.piece_type_at(m0.from_square))
                route = next((f for f in lp if f.startswith(f"the {pc} goes {chess.square_name(m0.from_square)}")), None)
                rsq_ = route.split(" goes ", 1)[1].split()[0].split("-") if route else []
                a0_ = b.copy(stack=False)
                a0_.push(m0)
                own_block = any(a0_.piece_at(chess.parse_square(x_)) and a0_.piece_at(chess.parse_square(x_)).color == us
                                for x_ in rsq_[2:] if re.fullmatch(r"[a-h][1-8]", x_))
                if route and not own_block and chess.square_name(m0.to_square) in rsq_:
                    # only a route that passes the square the move goes to (a move back and forth is no route)
                    fixed.append(route.replace("the ", "it sends the ", 1).replace(" goes ", " ", 1))
                    continue
            except Exception:    # noqa: BLE001
                pass
            if x.startswith(("a waiting", "it a waiting", "a quiet pawn move")):
                continue
        fixed.append(x)
    eb = fixed or eb
    # a defensive move: say which threat it stops before any generic purpose ("improves the bishop")
    try:
        from .tactic_words import parried_threat
        par = parried_threat(b, m0)
    except Exception:    # noqa: BLE001
        par = None
    if par:
        eb = [par] + [x for x in eb if not re.match(r"(?:it )?(improves the|brings the|a quiet|a waiting|develops)", x)]
    # the material truth comes first: a line that wins material says so before trades or structure
    try:
        from .material import outcome as _oc
        oc_ = _oc(b.fen(), list(best.pv[:12]), b.turn, base_fen=base_fen)
        if oc_.gain and oc_.words() and not any(re.search(r"\bwins?\b|mate", x) for x in eb):
            eb = [("it wins back " if oc_.back() else "it wins ") + oc_.words()] + eb
    except Exception:    # noqa: BLE001
        pass
    thr = _threat_after(b, m0)
    if thr and not any(x.startswith(("it wins", "it mates", "takes back")) for x in eb):
        eb.insert(0, thr)
    if best.mate is not None and best.mate > 1:
        eb.insert(0, f"it starts a forced mate in {best.mate}")
    else:
        try:
            from .tactic_words import motif
            mo = motif(b.fen(), best.pv[:8], us, max_moves=1)
        except Exception:    # noqa: BLE001
            mo = None
        if mo and ("fork" in mo or "discover" in mo or "pin" in mo):
            eb.insert(0, mo.replace(f"{san} ", "it ", 1) if mo.startswith(san + " ") else mo)
            eb = [eb[0]] + [x for x in eb[1:] if not x.startswith("attacks")]
        sac = _sacrifice(b, best.pv, us, cp_best)
        if sac:
            eb = [sac] + [x for x in eb if not x.startswith(("it wins", "it threatens", "takes the"))]
    # what it prepares: the next own move of the line
    nxt = None
    t = b.copy(stack=False)
    for i, u in enumerate(best.pv[:3]):
        mv = chess.Move.from_uci(u)
        if mv not in t.legal_moves:
            break
        if i == 2:
            prev_m = t.pop()
            was_cap = t.is_capture(prev_m)
            t.push(prev_m)
            pur = "takes back" if was_cap and prev_m.to_square == mv.to_square and t.is_capture(mv) else move_purpose(t, mv)
            nxt = f"next comes {t.san(mv)} ({pur})"
        t.push(mv)
    _, qm = _quiet_end(b.fen(), best.pv, 10, False)
    seq = b.variation_san(qm[:8]) if len(qm) > 1 else ""
    _seen = set()                                          # "it attacks the bishop on g4; attacks the bishop on g4" once
    eb = [x for x in eb if not ((k_ := re.sub(r"^it ", "", x)) in _seen or _seen.add(k_))]
    txt = f"Why {san}" + (f" ({seq})" if seq else "") + ": " + "; ".join(eb)
    if late:
        txt += "; in the end " + "; ".join(x.replace("it ", "it ", 1) for x in late)
    elif nxt and not any("mate" in x for x in eb):
        pur_ = nxt[nxt.find("(") + 1:-1]
        verb = lambda x: x.replace("it ", "").split(" ")[0]
        if not any(verb(x) == verb(pur_) for x in eb):      # "develops ...; next comes ... (develops ...)" says nothing
            txt += "; " + nxt
    txt += "."
    allb = eb + late
    if played and played != best.pv[0] and played_line is not None:
        cp_p = played_line.cp if played_line.mate is None else (10000 if played_line.mate > 0 else -10000)
        ep = effect(b.fen(), [played] + list(played_line.pv), us, -cp_p, base_fen, first=True)
        ep += [x for x in effect(b.fen(), [played] + list(played_line.pv), us, -cp_p, base_fen, first=False)
               if x not in ep and "ending" in x]
        ep = [x for x in ep if x not in allb or "ending" in x]
        # the worse move played gets no credit for a weakness on the enemy side: it reads as a merit of a bad move
        if (best.cp or 0) - (-cp_p) >= 30 or (best.mate is not None and best.mate > 0):
            ep = [x for x in ep if not re.search(r"leaves the opponent (a|an|two) ", x)]
        if ep:
            txt += f" The move played, {b.san(chess.Move.from_uci(played))}: " + "; ".join(ep) + "."
    alt = None
    if played and played != best.pv[0] and played_line is not None:
        alt = (b.san(chess.Move.from_uci(played)), played_line, True)
    elif len(lines) > 1 and lines[1].pv:
        alt = (b.san(chess.Move.from_uci(lines[1].pv[0])), lines[1], False)
    if alt:
        a_san, a_line, is_played = alt
        cp_alt = a_line.cp if a_line.mate is None else (10000 if a_line.mate > 0 else -10000)
        if is_played:
            cp_alt = -cp_alt
        apv = ([played] + list(a_line.pv)) if is_played else a_line.pv
        ea = effect(b.fen(), apv, us, cp_alt, base_fen, first=True) + effect(b.fen(), apv, us, cp_alt, base_fen, first=False)
        strong = ("it trades", "it goes into", "it wins", "it creates a passed", "it mates", "the pawn promotes",
                  "the king walks in", "the checks drive")
        def _key(x_):                     # same kind of fact (a passed pawn on another file is still a passed pawn)
            return " ".join(x_.split()[:4])
        ka_ = {_key(y) for y in ea}
        missing = [x for x in allb if x not in ea and _key(x) not in ka_ and x.startswith(strong)]
        non_mat = [x for x in missing if not x.startswith("it wins")]
        sgn = 1 if us == chess.WHITE else -1                  # evaluations are printed from White's side
        ev_txt = (f" ({sgn * cp_alt / 100:+.1f} instead of {sgn * cp_best / 100:+.1f}, White's view)"
                  if abs(cp_alt) < 5000 and abs(cp_best) < 5000 else "")
        if cp_best - cp_alt >= 30 and not (is_played and "ending" in txt.split("The move played")[-1]):
            ng_ = negate((non_mat or missing)[0], a_san) if missing else ""
            if ng_ and " misses this (" not in ng_:
                txt += " " + ng_ + ev_txt + "."

    return txt


def answer_idea(fen_after: str, pv: list[str], who: chess.Color) -> list[str]:
    """What the opponent's answer achieves over the whole line (for explaining a mistake)."""
    own = effect(fen_after, pv, who, None, None, first=True)
    try:
        sac = _sacrifice(chess.Board(fen_after), pv, who, 0)
    except Exception:    # noqa: BLE001
        sac = None
    if sac:
        own = [sac] + [x for x in own if not x.startswith("it wins")]
    late = [x for x in effect(fen_after, pv, who, None, None, first=False)
            if x.startswith(("it mates", "mate cannot", "it goes into", "the pawn promotes", "the checks drive",
                             "the king walks in")) and x not in own]
    return own + late


def lost_defender(b: chess.Board, m: chess.Move) -> str | None:
    """A piece or pawn of the mover that was defended before the move and is attacked and undefended after it."""
    us = b.turn
    a = b.copy(stack=False)
    a.push(m)
    for sq in chess.SquareSet(a.occupied_co[us]):
        if sq == m.to_square or a.piece_type_at(sq) == chess.KING:
            continue
        if b.attackers(us, sq) and not a.attackers(us, sq) and (a.attackers(not us, sq) or a.piece_type_at(sq) == chess.PAWN):
            if a.piece_type_at(sq) == chess.PAWN and not a.attackers(not us, sq):
                # a pawn left without support only matters when an enemy king or piece can reach it
                k = a.king(not us)
                if k is None or chess.square_distance(k, sq) > 3:
                    continue
            return f"it leaves the {chess.piece_name(a.piece_type_at(sq))} on {chess.square_name(sq)} without a defender"
    return None
