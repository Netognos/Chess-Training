"""Teaching layer (from the reviewer's notes on the 6 Dec game).

1. Opening mode: short feedback by principles (centre, development, king safety, tempo),
   positive feedback when an engine-equal move follows principles; opening name + typical plans.
2. Error type: what kind of mistake (moved piece lost / something else left hanging / threat
   ignored / another piece was needed / lines opened to the king / allows a tactic).
3. Intent: what the player was apparently aiming for, read from their NEXT moves in the game.
4. Moved-piece value before -> after, and what goes down when it rises while the eval drops.
All checks are board rules or engine measurements.
"""
from __future__ import annotations

import chess

from .features import VAL

NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
         chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
CENTRE = chess.SquareSet([chess.D4, chess.E4, chess.D5, chess.E5])
WIDE_CENTRE = chess.SquareSet([chess.C3, chess.D3, chess.E3, chess.F3, chess.C4, chess.F4, chess.C5, chess.F5,
                               chess.C6, chess.D6, chess.E6, chess.F6]) | CENTRE

# ------------------------------------------------------------------ openings
# A small rule book (opening knowledge, not engine output). Each entry: name, test on the
# first moves (SAN list), and the usual plans for both sides.
OPENINGS = [
    ("London System", lambda w, b: "d4" in w[:3] and "Bf4" in w[:4] and "c4" not in w[:3],
     "White: e3, Nf3, Bd3, Nbd2, c3, castle short; a solid pyramid d4-e3-c3, the bishop outside the pawn chain.",
     "Black: hit the centre with ...c5 (and ...Nc6, ...Qb6 against b2/d4); an early ...Nf6 + ...c5 before White "
     "completes the setup is the most testing."),
    ("Queen's Gambit", lambda w, b: w[:2] == ["d4", "c4"],
     "White: pressure on d5 with c4, Nc3, Bg5/Bf4.", "Black: hold d5 (...e6/...c6) or take on c4 and hit back with ...c5/...e5."),
    ("Ruy Lopez", lambda w, b: w[:3] == ["e4", "Nf3", "Bb5"] and b[:2] == ["e5", "Nc6"],
     "White: pressure on e5 via the c6 knight, c3 + d4.", "Black: ...a6, ...Nf6, ...Be7, keep e5."),
    ("Italian Game", lambda w, b: w[:3] == ["e4", "Nf3", "Bc4"] and b[:2] == ["e5", "Nc6"],
     "White: c3 + d4 or slow d3, aim at f7.", "Black: ...Bc5/...Nf6, challenge the centre with ...d5 when possible."),
    ("Sicilian Defence", lambda w, b: w[:1] == ["e4"] and b[:1] == ["c5"],
     "White: open the centre with d4, attack on the kingside.", "Black: queenside counterplay on the half-open c-file."),
    ("French Defence", lambda w, b: w[:1] == ["e4"] and b[:2] == ["e6", "d5"],
     "White: space with e5, attack on the kingside.", "Black: hit the chain with ...c5 and ...f6."),
    ("Caro-Kann Defence", lambda w, b: w[:1] == ["e4"] and b[:2] == ["c6", "d5"],
     "White: space or quick development.", "Black: develop the light-squared bishop before ...e6, solid structure."),
]


def opening_info(sans: list[str]) -> dict | None:
    w, b = sans[0::2], sans[1::2]
    for name, test, wplan, bplan in OPENINGS:
        try:
            if test(w, b):
                return dict(name=name, white_plan=wplan, black_plan=bplan)
        except Exception:
            pass
    return None


def in_opening(board: chess.Board, ply: int) -> bool:
    """Opening = first 12 moves while both sides still have most minor pieces / no queen trade."""
    minors = sum(len(board.pieces(pt, c)) for pt in (chess.KNIGHT, chess.BISHOP) for c in chess.COLORS)
    queens = len(board.pieces(chess.QUEEN, True)) + len(board.pieces(chess.QUEEN, False))
    return ply < 24 and minors >= 6 and queens == 2


def principle_tags(board: chess.Board, mv: chess.Move, moved_before: dict) -> list[str]:
    """Plain opening principles for one move. moved_before: square-of-origin -> times that piece moved."""
    us = board.turn
    pt = board.piece_type_at(mv.from_square)
    san = board.san(mv)
    tags = []
    after = board.copy(stack=False)
    after.push(mv)
    home = chess.BB_RANK_1 if us == chess.WHITE else chess.BB_RANK_8
    if board.is_castling(mv):
        tags.append("castles: king safety and a rook towards the centre")
    elif pt in (chess.KNIGHT, chess.BISHOP) and chess.BB_SQUARES[mv.from_square] & home:
        tags.append("develops a minor piece")
    elif pt in (chess.KNIGHT, chess.BISHOP, chess.QUEEN) and not board.is_capture(mv) and moved_before.get(mv.from_square, 0) >= 1:
        tags.append("moves the same piece again: loses a tempo in development (unless forced)")
    if pt == chess.QUEEN and not board.is_capture(mv):
        undeveloped = sum(1 for s in chess.SquareSet(board.pieces_mask(chess.KNIGHT, us) | board.pieces_mask(chess.BISHOP, us)) if chess.BB_SQUARES[s] & home)
        if undeveloped >= 2:
            tags.append(f"early queen move with {undeveloped} minor pieces still at home")
    if pt == chess.PAWN:
        if mv.to_square in CENTRE or chess.square_file(mv.to_square) in (3, 4):
            tags.append("central pawn: takes space in the centre")
        elif chess.square_file(mv.to_square) in (2, 5) and (after.attacks(mv.to_square) & CENTRE):
            tags.append("side pawn that hits the centre")
        else:
            tags.append("flank pawn move")
    # centre control by the moved unit
    hits = len(after.attacks(mv.to_square) & CENTRE)
    if hits and pt != chess.PAWN:
        tags.append(f"eyes {hits} central square{'s' if hits > 1 else ''}")
    # pins (absolute, or relative to the queen)
    if pt in (chess.BISHOP, chess.ROOK, chess.QUEEN):
        for t in after.attacks(mv.to_square):
            p = after.piece_at(t)
            if not p or p.color == us:
                continue
            if after.is_pinned(not us, t):
                tags.append(f"pins the {NAMES[p.piece_type]} on {chess.square_name(t)} to the king")
                continue
            ray = chess.SquareSet(chess.ray(mv.to_square, t)) - chess.SquareSet(chess.between(mv.to_square, t))
            for s in ray:
                if s in (mv.to_square, t):
                    continue
                if chess.square_distance(s, mv.to_square) <= chess.square_distance(t, mv.to_square):
                    continue
                q = after.piece_at(s)
                if q:
                    if q.color != us and q.piece_type == chess.QUEEN and not (chess.SquareSet(chess.between(t, s)) & after.occupied):
                        tags.append(f"pins the {NAMES[p.piece_type]} on {chess.square_name(t)} to the queen")
                    break
    # conditional pin: enemy piece, then exactly one enemy PAWN, then the queen/king on the same line
    if pt in (chess.BISHOP, chess.ROOK, chess.QUEEN):
        for t in after.attacks(mv.to_square):
            p = after.piece_at(t)
            if not p or p.color == us or p.piece_type == chess.PAWN:
                continue
            df = (chess.square_file(t) > chess.square_file(mv.to_square)) - (chess.square_file(t) < chess.square_file(mv.to_square))
            dr = (chess.square_rank(t) > chess.square_rank(mv.to_square)) - (chess.square_rank(t) < chess.square_rank(mv.to_square))
            f_, r_ = chess.square_file(t) + df, chess.square_rank(t) + dr
            seen = []
            while 0 <= f_ < 8 and 0 <= r_ < 8 and len(seen) < 2:
                q = after.piece_at(chess.square(f_, r_))
                if q:
                    seen.append((chess.square(f_, r_), q))
                f_, r_ = f_ + df, r_ + dr
            if len(seen) == 2 and seen[0][1] == chess.Piece(chess.PAWN, not us) and seen[1][1].color != us \
                    and seen[1][1].piece_type in (chess.QUEEN, chess.KING):
                tags.append(f"pins the {NAMES[p.piece_type]} on {chess.square_name(t)} to the "
                            f"{NAMES[seen[1][1].piece_type]} as soon as the pawn on {chess.square_name(seen[0][0])} moves")
    # our own pieces left pinned to the queen/king after the move
    for s_ in chess.SquareSet(after.occupied_co[us]):
        p = after.piece_at(s_)
        if p.piece_type in (chess.KING, chess.PAWN):
            continue
        for a_ in after.attackers(not us, s_):
            ap = after.piece_type_at(a_)
            if ap not in (chess.BISHOP, chess.ROOK, chess.QUEEN):
                continue
            beyond = chess.SquareSet(chess.ray(a_, s_)) & ~chess.SquareSet(chess.between(a_, s_))
            for s2 in sorted(beyond, key=lambda x: chess.square_distance(x, a_)):
                if chess.square_distance(s2, a_) <= chess.square_distance(s_, a_):
                    continue
                q = after.piece_at(s2)
                if q:
                    if q.color == us and q.piece_type in (chess.QUEEN, chess.KING):
                        tags.append(f"leaves our {NAMES[p.piece_type]} on {chess.square_name(s_)} pinned to the "
                                    f"{NAMES[q.piece_type]} by the {NAMES[ap]} on {chess.square_name(a_)}")
                    break
    # king steps off a rank where an exchange would later come with check (the reviewer's Kg2!!)
    if pt == chess.KING and not board.is_castling(mv):
        def latent_checks(bd: chess.Board) -> list[str]:
            k = bd.king(us)
            res = []
            for h in chess.SquareSet(bd.pieces_mask(chess.ROOK, not us) | bd.pieces_mask(chess.QUEEN, not us)):
                f_ = chess.square_file(h)
                tgt = chess.square(f_, chess.square_rank(k))
                path = chess.SquareSet(chess.between(h, tgt))
                blockers = [x for x in path if bd.piece_at(x)]
                own_on_tgt = bd.piece_at(tgt)
                if f_ != chess.square_file(k) and len(blockers) <= 1 and own_on_tgt and own_on_tgt.color == us \
                        and not (chess.SquareSet(chess.between(tgt, k)) & bd.occupied):
                    res.append(f"{'...' if us == chess.WHITE else ''}{NAMES[bd.piece_type_at(h)][0].upper() if bd.piece_type_at(h) != chess.PAWN else ''}x{chess.square_name(tgt)}")
            return res
        lb, la = latent_checks(board), latent_checks(after)
        if lb and len(la) < len(lb):
            tags.append(f"king leaves the line of a later exchange ({', '.join(lb)} would have come with check): "
                        f"prepares tactics on that line")
    # trade offer: our moved piece attacks an equal enemy piece that attacks it back
    for t in after.attacks(mv.to_square):
        p = after.piece_at(t)
        if p and p.color != us and VAL[p.piece_type] == VAL[pt] and pt != chess.PAWN and mv.to_square in after.attacks(t):
            tags.append(f"offers a trade ({NAMES[pt]} for the {NAMES[p.piece_type]} on {chess.square_name(t)}): "
                        f"the opponent must decide whether to take")
    # blocks an own line piece (the reviewer's Bd3 point)
    from .plan_pieces import blocked_lines
    if pt not in (chess.PAWN, chess.KING):   # pawns/king in front of pieces are normal; a PIECE in the way is the point
        for bl in blocked_lines(after, mv.to_square):
            tags.append(f"now {bl}")
    return tags


# ------------------------------------------------------------------ intent from the follow-up
def followup_intent(board: chess.Board, game_moves: list[chess.Move], ply: int, horizon: int = 3) -> str | None:
    """Read the mover's next `horizon` moves in the actual game and name the apparent idea."""
    b = board.copy()
    us = b.turn
    first = game_moves[ply]
    b.push(first)
    own = []
    for m in game_moves[ply + 1: ply + 1 + 2 * horizon]:
        if b.turn == us:
            pt_ = b.piece_type_at(m.from_square)
            if b.is_castling(m):
                pt_ = "castle"
            own.append((b.san(m), m, pt_))
        b.push(m)
    if not own:
        return None
    sans = [s for s, _, _ in own]
    # wing of play
    files = [chess.square_file(m.to_square) for _, m, _ in own] + [chess.square_file(first.to_square)]
    q = sum(1 for f in files if f <= 2)
    k = sum(1 for f in files if f >= 5)
    pawns_q = lambda c: sum(1 for s in board.pieces(chess.PAWN, c) if chess.square_file(s) <= 2)
    pawns_k = lambda c: sum(1 for s in board.pieces(chess.PAWN, c) if chess.square_file(s) >= 5)
    ideas = []
    if q >= 3:
        maj = pawns_q(us) - pawns_q(not us)
        ideas.append("play on the queenside" + (f" with a pawn majority ({pawns_q(us)} vs {pawns_q(not us)}) to make a passed pawn"
                                                 if maj > 0 else ""))
    elif k >= 3:
        enemy_king = board.king(not us)
        near = enemy_king is not None and chess.square_file(enemy_king) >= 5
        ideas.append("play on the kingside" + (" towards the enemy king" if near else "")
                     + (f" with a pawn majority ({pawns_k(us)} vs {pawns_k(not us)})" if pawns_k(us) > pawns_k(not us) else ""))
    heavy_files = [chess.FILE_NAMES[chess.square_file(m.to_square)] for _, m, pt in own if pt in (chess.ROOK, chess.QUEEN)]
    if heavy_files:
        ideas.append(f"bring the heavy pieces to the {'/'.join(dict.fromkeys(heavy_files))}-file")
    if board.piece_type_at(first.from_square) == chess.PAWN and any(pt == chess.PAWN for _, _, pt in own):
        ideas.append("keep advancing pawns")
    if any(b2 == chess.KING for _, _, b2 in own) and not board.is_castling(first):
        ideas.append("activate the king")
    if not ideas:
        return None
    return f"Apparent idea (from the next moves {', '.join(sans)}): " + "; ".join(ideas) + "."


# ------------------------------------------------------------------ error type
def error_type(board: chess.Board, mv: chess.Move, best_uci: str, reply_line: list[str], threat_share: float | None,
               settled_after: chess.Board | None) -> list[str]:
    """Classify WHY a move is a mistake. Returns short labels, most important first."""
    us = board.turn
    out = []
    mat = lambda x: sum(VAL[p.piece_type] * (1 if p.color == us else -1) for p in x.piece_map().values())
    after = board.copy()
    after.push(mv)
    # 1. the moved piece itself is lost
    if reply_line:
        b = after.copy()
        for u in reply_line[:6]:
            m = chess.Move.from_uci(u)
            if m not in b.legal_moves:
                break
            if m.to_square == mv.to_square and b.turn != us and settled_after is not None and mat(settled_after) < mat(board):
                out.append(f"the moved {NAMES[board.piece_type_at(mv.from_square)]} itself is lost ({b.san(m)})")
                break
            b.push(m)
    # 2. lines opened towards our king
    k = board.king(us)
    if k is not None and board.piece_type_at(mv.from_square) == chess.PAWN:
        zone = chess.SquareSet(chess.BB_KING_ATTACKS[k])
        if mv.from_square in zone:
            out.append("a pawn of the king's shelter moved: lines towards the king open")
    # 3. the threat was not addressed
    if threat_share is not None and threat_share < 0.3:
        out.append("the opponent's threat was not dealt with")
    # 4. the idea needed a different piece
    bm = chess.Move.from_uci(best_uci)
    if bm.from_square != mv.from_square:
        pt = board.piece_type_at(bm.from_square)
        out.append(f"a different unit was needed: the engine moves the {NAMES[pt]} on "
                   f"{chess.square_name(bm.from_square)} ({board.san(bm)})")
    else:
        out.append(f"right piece, wrong square: {board.san(bm)} instead")
    return out


# ------------------------------------------------------------------ moved piece value
def moved_piece_values(fsf, board: chess.Board, mv: chess.Move, nodes: int = 120_000) -> dict | None:
    """Removal values (Fairy-Stockfish) of the mover's pieces before and after the move, both measured
    with the OPPONENT to move, so they are comparable. Returns the moved piece's change and the
    biggest drops among the mover's other units, and the biggest rises among the opponent's."""
    from .wall import piece_values_fsf
    us = board.turn
    before = board.copy(stack=False)
    before.turn = not us
    before.ep_square = None
    if not before.is_valid():
        return None
    after = board.copy()
    after.push(mv)
    if after.is_game_over():
        return None
    vb = {r["square"]: r for r in piece_values_fsf(fsf, before.fen(), nodes=nodes)}
    va = {r["square"]: r for r in piece_values_fsf(fsf, after.fen(), nodes=nodes)}
    fr, to = chess.square_name(mv.from_square), chess.square_name(mv.to_square)
    moved = None
    if fr in vb and to in va:
        moved = dict(piece=NAMES[board.piece_type_at(mv.from_square)], before=vb[fr]["removal"], after=va[to]["removal"])
        moved["change"] = moved["after"] - moved["before"]
    drops, rises = [], []
    for sq, r in vb.items():
        if sq == fr or sq not in va or r["piece"] != va[sq]["piece"]:
            continue
        d = va[sq]["removal"] - r["removal"]
        own = (board.piece_at(chess.parse_square(sq)).color == us)
        name = f"{NAMES[chess.Piece.from_symbol(r['piece']).piece_type]} {sq}"
        (drops if own else rises).append((d, name))
    drops.sort()
    rises.sort(reverse=True)
    return dict(moved=moved, own_drops=[x for x in drops if x[0] <= -60][:3],
                their_rises=[x for x in rises if x[0] >= 60][:3])
