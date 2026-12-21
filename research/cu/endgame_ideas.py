"""Endgame ideas: the basic rules of how to play (or defend) the ending on the board, for both sides.

Not engine lines: the principles a player needs to convert or hold, read from the position (material, passed pawns,
kings, rooks, bishops) and the evaluation, each with arrows or marked squares where the rule names a square.

    ideas(board, white_cp) -> {"white": {"status", "do": [...], "dont": [...]}, "black": {...}, "type": "rook ending"}
    move_reason(board, move) -> a short reason a move follows an endgame rule, or None
"""
from __future__ import annotations

import chess

V = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
BLUE, TEAL, RED = "#1f6fd1", "#16a085", "#c0392b"


def _pieces(b, col):
    return {pt: len(b.pieces(pt, col)) for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)}


def material(b, col):
    return sum(V[pt] * (len(b.pieces(pt, col)) - len(b.pieces(pt, not col))) for pt in V)


def kind(b: chess.Board) -> str:
    w, k = _pieces(b, chess.WHITE), _pieces(b, chess.BLACK)
    tot = {pt: w[pt] + k[pt] for pt in w}
    if not any(tot.values()):
        return "pawn ending"
    if tot[chess.QUEEN] and not (tot[chess.ROOK] or tot[chess.BISHOP] or tot[chess.KNIGHT]):
        return "queen ending"
    if tot[chess.ROOK] and not (tot[chess.QUEEN] or tot[chess.BISHOP] or tot[chess.KNIGHT]):
        return "rook ending"
    if not tot[chess.QUEEN] and not tot[chess.ROOK]:
        if w[chess.BISHOP] == 1 and k[chess.BISHOP] == 1 and not tot[chess.KNIGHT]:
            wb, bb = next(iter(b.pieces(chess.BISHOP, chess.WHITE))), next(iter(b.pieces(chess.BISHOP, chess.BLACK)))
            same = (chess.square_file(wb) + chess.square_rank(wb)) % 2 == (chess.square_file(bb) + chess.square_rank(bb)) % 2
            return "same-coloured bishops" if same else "opposite-coloured bishops"
        return "minor-piece ending"
    if tot[chess.ROOK] and (tot[chess.BISHOP] or tot[chess.KNIGHT]) and not tot[chess.QUEEN]:
        return "rook and minor piece ending"
    return "ending"


def _status(cp_side: float) -> str:
    if cp_side >= 250:
        return "winning"
    if cp_side >= 80:
        return "better"
    if cp_side > -80:
        return "equal"
    if cp_side > -250:
        return "worse"
    return "losing"


def _passers(b, col):
    out = []
    for p in b.pieces(chess.PAWN, col):
        f, r = chess.square_file(p), chess.square_rank(p)
        ahead = range(r + 1, 8) if col == chess.WHITE else range(r - 1, -1, -1)
        if not any(b.piece_at(chess.square(ff, rr)) == chess.Piece(chess.PAWN, not col)
                   for ff in (f - 1, f, f + 1) if 0 <= ff <= 7 for rr in ahead):
            out.append(p)
    return out


def _front(sq, col, n=1):
    r = chess.square_rank(sq) + (n if col == chess.WHITE else -n)
    return chess.square(chess.square_file(sq), r) if 0 <= r <= 7 else None


def _behind_square(b, pawn, rook_col):
    """The square directly behind a pawn (from the pawn owner's side) on its file, nearest free one."""
    owner = b.color_at(pawn)
    step = -1 if owner == chess.WHITE else 1
    r = chess.square_rank(pawn) + step
    while 0 <= r <= 7:
        s = chess.square(chess.square_file(pawn), r)
        if b.piece_at(s) is not None:
            return s if b.piece_at(s) == chess.Piece(chess.ROOK, rook_col) else None
        r += step
    return chess.square(chess.square_file(pawn), 0 if owner == chess.WHITE else 7)


def _rook_behind(b, pawn, col):
    """Is a rook of `col` on the pawn's file behind it (from the pawn owner's side) with nothing in between?"""
    owner = b.color_at(pawn)
    step = -1 if owner == chess.WHITE else 1
    r = chess.square_rank(pawn) + step
    while 0 <= r <= 7:
        p = b.piece_at(chess.square(chess.square_file(pawn), r))
        if p is not None:
            return p == chess.Piece(chess.ROOK, col)
        r += step
    return False


def _in_square(b, pawn, defender_king, to_move):
    """Rule of the square: can the defending king catch the passed pawn?"""
    owner = b.color_at(pawn)
    prom = chess.square(chess.square_file(pawn), 7 if owner == chess.WHITE else 0)
    dist_p = abs(chess.square_rank(prom) - chess.square_rank(pawn))
    if chess.square_rank(pawn) == (1 if owner == chess.WHITE else 6):
        dist_p -= 1                                   # the double step
    dist_k = chess.square_distance(defender_king, prom) - (1 if to_move != owner else 0)
    return dist_k <= dist_p


def _arrow(a, b_, color, dash=False):
    d = {"from": chess.square_name(a), "to": chess.square_name(b_), "color": color, "opacity": 0.8}
    if dash:
        d["dash"] = True
    return d


def ideas(b: chess.Board, white_cp: float | None) -> dict:
    k = kind(b)
    out = {"type": k}
    cp = white_cp if white_cp is not None else 0
    for col in (chess.WHITE, chess.BLACK):
        side = "white" if col else "black"
        them = not col
        st = _status(cp if col else -cp)
        mat = material(b, col)
        do, dont = [], []
        color = BLUE if col else TEAL
        K, OK = b.king(col), b.king(them)
        my_p, their_p = _passers(b, col), _passers(b, them)
        queens = bool(b.pieces(chess.QUEEN, chess.WHITE) or b.pieces(chess.QUEEN, chess.BLACK))

        def add(lst, text, arrows=(), marks=None):
            lst.append(dict(text=text, arrows=list(arrows), marks=marks or {}))

        # the king
        if not queens and K is not None:
            target = None
            if my_p:
                p = max(my_p, key=lambda s: chess.square_rank(s) if col else 7 - chess.square_rank(s))
                fr = _front(p, col) or p
                near = [x for x in chess.SquareSet(chess.BB_SQUARES[fr]) | chess.SquareSet(chess.BB_KING_ATTACKS[fr])
                        if b.piece_at(x) is None and not b.is_attacked_by(them, x)]
                target = min(near, key=lambda x: (chess.square_distance(x, fr), chess.square_distance(x, K))) if near else None
                why = f"next to and in front of the passed pawn on {chess.square_name(p)}"
            elif their_p:
                p = their_p[0]
                target = _front(p, them) or p
                why = f"in front of the enemy passed pawn on {chess.square_name(p)}"
            else:
                target = chess.D4 if col == chess.WHITE else chess.D5
                why = "to the centre, where it reaches both wings"
            if target is not None and chess.square_distance(K, target) >= 2:
                add(do, f"Bring the king {why}: in the ending the king is a strong piece.", [_arrow(K, target, color)])
        # own passed pawns
        for p in my_p:
            f = _front(p, col)
            if f is None:
                continue
            ahead_free = b.piece_at(f) is None
            blk = b.piece_at(f)
            add(do, f"Push the passed pawn on {chess.square_name(p)}"
                + (" with support from the king and pieces" if ahead_free else
                   f" (first drive the {chess.piece_name(blk.piece_type)} on {chess.square_name(f)} away)"
                   if blk.color != col else f" (first move your {chess.piece_name(blk.piece_type)} off {chess.square_name(f)})")
                + ".", [_arrow(p, f, color)] if ahead_free else [], {chess.square_name(f): "hl"})
        # blockade their passers
        for p in their_p:
            f = _front(p, them)
            if f is None:
                continue
            occ = b.piece_at(f)
            if occ is None or occ.color != col:
                qon = bool(b.pieces(chess.QUEEN, chess.WHITE) or b.pieces(chess.QUEEN, chess.BLACK))
                near_k = K is not None and chess.square_distance(K, f) <= 3      # the king only if it can get there
                if not near_k and not (b.pieces(chess.KNIGHT, col) or b.pieces(chess.BISHOP, col) or b.pieces(chess.ROOK, col)):
                    continue
                who_ = ("a knight" if b.pieces(chess.KNIGHT, col) else "a piece") if (qon or not near_k) else \
                    ("the king or a knight" if b.pieces(chess.KNIGHT, col) else "the king or a piece")
                add(do, f"Blockade the passed pawn on {chess.square_name(p)}: put {who_} on "
                    f"{chess.square_name(f)} so it cannot move.", [], {chess.square_name(f): "hl"})
            if OK is not None and K is not None and k == "pawn ending" and not _in_square(b, p, K, b.turn):
                add(dont, f"Don't hope to catch the pawn on {chess.square_name(p)} with the king: it is outside the "
                    f"pawn's square, so a pawn must be stopped by other means or raced.", [], {chess.square_name(p): "hl"})
        # rook endings
        if b.pieces(chess.ROOK, col):
            r0 = next(iter(b.pieces(chess.ROOK, col)))
            for p in my_p + their_p:
                if not _rook_behind(b, p, col):
                    tgt = _behind_square(b, p, col)
                    owner = "your" if b.color_at(p) == col else "the enemy"
                    if tgt is not None and tgt != r0:
                        add(do, f"Put the rook behind {owner} passed pawn on {chess.square_name(p)} (on "
                            f"{chess.square_name(tgt)}): from behind it {'supports the pawn' if owner == 'your' else 'stops it'} "
                            f"and gets more active as the pawn moves.", [_arrow(r0, tgt, color)])
                    break
            if k == "rook ending":
                add(dont, "Don't leave the rook passive defending pawns: an active rook (attacking pawns, cutting off the "
                    "king, checking from far away) is worth about a pawn in rook endings.")
                if len(b.pieces(chess.PAWN, col)) + len(b.pieces(chess.PAWN, them)) == 1 and len(b.piece_map()) == 5:
                    if len(b.pieces(chess.PAWN, col)) == 1:
                        add(do, "With rook and pawn against rook: cut the enemy king off from the pawn, bring your king in "
                            "front of it and use the rook as a 'bridge' on the 4th rank to block the checks (Lucena).")
                    else:
                        add(do, "Defending rook against rook and pawn: get your king in front of the pawn, keep the rook on "
                            "your 3rd rank until the pawn advances, then check from behind (Philidor).")
        # pawn endings
        if k == "pawn ending" and K is not None and OK is not None:
            same_file = chess.square_file(K) == chess.square_file(OK)
            d = abs(chess.square_rank(K) - chess.square_rank(OK))
            if same_file and d == 2:
                has = b.turn != col
                add(do if has else dont, ("You have the opposition (kings face each other and the opponent must move): keep "
                                          "it, the enemy king has to give way.") if has else
                    "The opponent has the opposition: avoid walking into it, look for a pawn move (a tempo) or a side step.")
            if my_p:
                p = my_p[0]
                ks = [s for s in (_front(p, col, 2),) if s is not None]
                if ks and K is not None:
                    s = ks[0]
                    key = [chess.square(ff, chess.square_rank(s)) for ff in (chess.square_file(s) - 1, chess.square_file(s),
                                                                          chess.square_file(s) + 1) if 0 <= ff <= 7]
                    if K in key:
                        add(do, f"Your king already stands on a key square of the pawn on {chess.square_name(p)}: "
                            "the pawn promotes; just avoid stalemate and keep the opposition when needed.")
                        key = []
                    if key:
                      add(do, f"Reach a key square of the pawn on {chess.square_name(p)} with the king "
                        f"({', '.join(chess.square_name(x) for x in key)}): then the pawn promotes whatever the defender does.",
                        [], {chess.square_name(x): "hl" for x in key})
        # mating with a queen or rook against a bare king
        bare_them = len([q for q in b.piece_map().values() if q.color == them]) == 1
        bare_me = len([q for q in b.piece_map().values() if q.color == col]) == 1
        if bare_them and (b.pieces(chess.QUEEN, col) or b.pieces(chess.ROOK, col)):
            piece = "queen" if b.pieces(chess.QUEEN, col) else "rook"
            add(do, f"Mate with king and {piece}: use the {piece} to shrink the box the enemy king lives in "
                + ("(a knight's move away from it), " if piece == "queen" else "(cut it off rank by rank), ")
                + "bring your own king next to it, and mate on the edge of the board.")
            add(dont, "Don't stalemate: always leave the enemy king a square when it is not in check" +
                (", especially with the queen a knight's move away." if piece == "queen" else "."))
        if bare_me and not b.pieces(chess.PAWN, col):
            out_side_note = True
            their_pieces = [q for q in b.piece_map().values() if q.color == them and q.piece_type not in (chess.KING, chess.PAWN)]
            if not their_pieces and b.pieces(chess.PAWN, them):
                p_ = max(b.pieces(chess.PAWN, them), key=lambda s_: chess.square_rank(s_) if them else 7 - chess.square_rank(s_))
                rookp = chess.square_file(p_) in (0, 7)
                add(do, f"Only a bare king left against the pawn on {chess.square_name(p_)}: get in front of it, inside the "
                    "pawn's square, and take the opposition; "
                    + ("against a rook pawn, reaching the corner in front of it is a draw." if rookp else
                       "if the enemy king reaches a key square in front of the pawn, the pawn queens."),
                    [], {chess.square_name(_front(p_, them) or p_): "hl"})
            else:
                add(do, "Only a bare king left: stay in the centre as long as possible and hope for a stalemate mistake.")
        # bishops
        if k == "opposite-coloured bishops":
            add(do if st in ("worse", "losing", "equal") else dont,
                "Opposite-coloured bishops are very drawish: the defender blockades on the squares of his own bishop's "
                "colour; the attacker needs two passed pawns far apart to win." if st in ("worse", "losing", "equal") else
                "Don't expect an easy win with opposite-coloured bishops: you usually need two passed pawns far apart.")
        mybs = list(b.pieces(chess.BISHOP, col))
        if len(mybs) == 1:
            bs = mybs[0]
            bcol = (chess.square_file(bs) + chess.square_rank(bs)) % 2
            same = [p for p in b.pieces(chess.PAWN, col) if (chess.square_file(p) + chess.square_rank(p)) % 2 == bcol]
            if len(same) >= 2:
                add(do, f"Put your pawns on the other colour than your bishop ({len(same)} stand on its colour now): then the "
                    "pawns and the bishop control different squares.", [], {chess.square_name(p): "hl" for p in same})
            rook_p = [p for p in b.pieces(chess.PAWN, col) if chess.square_file(p) in (0, 7)]
            if rook_p and len(b.pieces(chess.PAWN, col)) == 1 and not b.pieces(chess.ROOK, col):
                prom = chess.square(chess.square_file(rook_p[0]), 7 if col else 0)
                if (chess.square_file(prom) + chess.square_rank(prom)) % 2 != bcol:
                    add(dont, f"Your bishop does not control the promotion square {chess.square_name(prom)}: if the enemy "
                        "king reaches that corner it is a draw. Keep it out.", [], {chess.square_name(prom): "hl"})
        # queen endings
        if k == "queen ending" and b.pieces(chess.QUEEN, col):
            if st in ("worse", "losing", "equal"):
                add(do, "Look for perpetual check: in queen endings the defender's best chance is checking from many sides.")
            else:
                add(do, "Hide your king from checks (often in front of or next to your passed pawn) and centralise the queen.")
        # material: what to trade
        pieces_left = len(b.piece_map()) - len(b.pieces(chess.PAWN, True)) - len(b.pieces(chess.PAWN, False)) - 2
        if (mat >= 2 or st == "winning") and pieces_left >= 2 and not bare_them:
            add(do, "Ahead in material: trade pieces, not pawns. Every piece trade brings you closer to a won pawn ending; "
                "every pawn trade brings the opponent closer to a draw.")
            add(dont, "Don't trade into a drawn ending: all pawns on one wing with no passed pawn, opposite-coloured "
                "bishops, or a rook pawn with the wrong bishop.")
            if their_p and b.pieces(chess.ROOK, them):
                add(dont, "Don't let the enemy rook get behind its passed pawn.")
        elif (mat <= -2 or st == "losing") and pieces_left >= 1 and not bare_me and \
                (b.pieces(chess.KNIGHT, col) or b.pieces(chess.BISHOP, col) or b.pieces(chess.ROOK, col) or b.pieces(chess.QUEEN, col)):
            add(do, "Behind in material: trade pawns, not pieces. With no pawns left the extra material often cannot win; "
                "aim for all pawns on one wing, opposite-coloured bishops, or a fortress.")
            add(dont, "Don't trade the last pieces into a pawn ending that is lost; and keep checking for stalemate "
                "tricks when you have only the king and a few pawns.")
        if bare_me and not b.pieces(chess.PAWN, col):
            do = [x for x in do if "bare king" in x["text"]]
            dont = []
        key = lambda x: not (x["arrows"] or x["marks"])        # concrete ideas (with squares) first
        out[side] = dict(status=st, do=sorted(do, key=key)[:3], dont=sorted(dont, key=key)[:2])
    return out


def move_reason(b: chess.Board, m: chess.Move) -> str | None:
    """Why a move is good in endgame terms, if it follows one of the rules."""
    us = b.turn
    pt = b.piece_type_at(m.from_square)
    a = b.copy(stack=False)
    a.push(m)
    if b.gives_check(m):
        return "it gains a tempo with check"
    if pt == chess.PAWN and m.from_square in _passers(b, us):
        return "it pushes the passed pawn"
    if pt == chess.ROOK:
        for p in _passers(a, us) + _passers(a, not us):
            if _rook_behind(a, p, us) and not _rook_behind(b, p, us):
                return f"it puts the rook behind the passed pawn on {chess.square_name(p)}"
        if b.king(not us) is not None:
            ek = b.king(not us)
            f_ = chess.square_file(m.to_square)
            if f_ != chess.square_file(m.from_square) and abs(f_ - chess.square_file(ek)) == 1 and \
                    not any(a.piece_type_at(chess.square(f_, r)) == chess.PAWN for r in range(8)):
                return "it cuts the enemy king off along the file"
    if pt == chess.KING:
        ps = _passers(b, us) + _passers(b, not us)
        if ps:
            p = min(ps, key=lambda s: chess.square_distance(m.to_square, s))
            if chess.square_distance(m.to_square, p) < chess.square_distance(m.from_square, p):
                return f"it brings the king closer to the passed pawn on {chess.square_name(p)}"
        c = chess.square_distance(m.to_square, chess.E4) + chess.square_distance(m.to_square, chess.D5)
        if c < chess.square_distance(m.from_square, chess.E4) + chess.square_distance(m.from_square, chess.D5) and \
                2 <= chess.square_file(m.to_square) <= 5 and 2 <= chess.square_rank(m.to_square) <= 5:
            return "it activates the king towards the centre"
    if b.is_capture(m) and b.piece_type_at(m.to_square) not in (None, chess.PAWN) and material(b, us) >= 2:
        return "it trades pieces while ahead in material"
    for p in _passers(b, not us):
        f = _front(p, not us)
        if f == m.to_square:
            return f"it blockades the passed pawn on {chess.square_name(p)}"
    return None
