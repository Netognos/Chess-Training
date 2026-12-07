"""Independent, observable chess features (WP3).

These are computed from the board only - no engine involved - so they can be
used as an independent reference when interpreting NNUE activations.

Every feature is computed per colour and returned stm-relative:
  <name>_us, <name>_them, <name>_diff  (= us - them)
"us" is the side to move, which matches how NNUE orders its accumulator.

FEATURE_VERSION must be bumped whenever a definition changes, so stored
feature values stay traceable to the code that produced them.
"""
from __future__ import annotations

import chess

FEATURE_VERSION = "f1.0"

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
CENTER = chess.SquareSet([chess.D4, chess.E4, chess.D5, chess.E5])
FILES = [chess.SquareSet(chess.BB_FILES[f]) for f in range(8)]


def _forward_ranks(color: chess.Color, rank: int) -> range:
    return range(rank + 1, 8) if color == chess.WHITE else range(rank - 1, -1, -1)


def _pawn_attack_span(board: chess.Board, color: chess.Color) -> chess.SquareSet:
    """All squares that `color`'s pawns attack now or could attack after advancing."""
    span = chess.SquareSet()
    for sq in board.pieces(chess.PAWN, color):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        for rr in _forward_ranks(color, r):
            for ff in (f - 1, f + 1):
                if 0 <= ff < 8:
                    span.add(chess.square(ff, rr))
    return span


def _king_zone(board: chess.Board, color: chess.Color) -> chess.SquareSet:
    k = board.king(color)
    if k is None:
        return chess.SquareSet()
    zone = chess.SquareSet(chess.BB_KING_ATTACKS[k]) | chess.SquareSet.from_square(k)
    # extend one rank towards the enemy (like SF's king ring)
    fwd = 1 if color == chess.WHITE else -1
    for sq in list(zone):
        r = chess.square_rank(sq) + fwd
        if 0 <= r < 8:
            zone.add(chess.square(chess.square_file(sq), r))
    return zone


def _side_features(board: chess.Board, us: chess.Color) -> dict[str, float]:
    them = not us
    f: dict[str, float] = {}
    own_pawns = board.pieces(chess.PAWN, us)
    opp_pawns = board.pieces(chess.PAWN, them)
    opp_pawn_att = chess.SquareSet()
    for sq in opp_pawns:
        opp_pawn_att |= board.attacks(sq)

    # --- material -----------------------------------------------------------
    f["material"] = sum(VAL[p.piece_type] for p in board.piece_map().values() if p.color == us)
    f["bishop_pair"] = float(len(board.pieces(chess.BISHOP, us)) >= 2)

    # --- pawn structure -----------------------------------------------------
    files_with = [len(own_pawns & FILES[i]) for i in range(8)]
    f["doubled_pawns"] = sum(max(0, n - 1) for n in files_with)
    isolated = 0
    for sq in own_pawns:
        fi = chess.square_file(sq)
        if all(files_with[j] == 0 for j in (fi - 1, fi + 1) if 0 <= j < 8):
            isolated += 1
    f["isolated_pawns"] = isolated
    islands, prev = 0, False
    for n in files_with:
        if n and not prev:
            islands += 1
        prev = bool(n)
    f["pawn_islands"] = islands

    passed, passed_adv = 0, 0.0
    for sq in own_pawns:
        fi, r = chess.square_file(sq), chess.square_rank(sq)
        blockers = chess.SquareSet()
        for rr in _forward_ranks(us, r):
            for ff in (fi - 1, fi, fi + 1):
                if 0 <= ff < 8:
                    blockers.add(chess.square(ff, rr))
        if not (blockers & opp_pawns):
            passed += 1
            rel_rank = r if us == chess.WHITE else 7 - r
            passed_adv += (rel_rank - 1) / 5  # 0 on 2nd rank .. 1 on 7th
    f["passed_pawns"] = passed
    f["passed_pawn_advancement"] = passed_adv

    backward = 0
    own_span = _pawn_attack_span(board, us)
    for sq in own_pawns:
        stop = sq + (8 if us == chess.WHITE else -8)
        if 0 <= stop < 64 and stop in opp_pawn_att and stop not in own_span:
            backward += 1
    f["backward_pawns"] = backward

    # --- mobility (SF-style mobility area) ----------------------------------
    own_occ = board.occupied_co[us]
    area = ~chess.SquareSet(own_occ) & ~opp_pawn_att
    mob = {pt: 0 for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)}
    for pt in mob:
        for sq in board.pieces(pt, us):
            mob[pt] += len(board.attacks(sq) & area)
    f["mobility_knight"], f["mobility_bishop"] = mob[chess.KNIGHT], mob[chess.BISHOP]
    f["mobility_rook"], f["mobility_queen"] = mob[chess.ROOK], mob[chess.QUEEN]
    f["mobility_total"] = sum(mob.values())

    # --- control / space ------------------------------------------------------
    attacked = chess.SquareSet()
    for sq in chess.SquareSet(own_occ):
        attacked |= board.attacks(sq)
    f["squares_controlled"] = len(attacked)
    f["center_control"] = len(attacked & CENTER) + len(board.pieces(chess.PAWN, us) & CENTER)
    space_ranks = (1, 2, 3) if us == chess.WHITE else (6, 5, 4)
    space_zone = chess.SquareSet([chess.square(fi, r) for fi in range(2, 6) for r in space_ranks])
    f["space"] = len(space_zone & ~opp_pawn_att & ~chess.SquareSet(board.pieces(chess.PAWN, us)))
    enemy_half = chess.SquareSet(chess.BB_RANK_5 | chess.BB_RANK_6 | chess.BB_RANK_7 | chess.BB_RANK_8) \
        if us == chess.WHITE else chess.SquareSet(chess.BB_RANK_4 | chess.BB_RANK_3 | chess.BB_RANK_2 | chess.BB_RANK_1)
    f["control_enemy_half"] = len(attacked & enemy_half)

    # --- weak squares / outposts ----------------------------------------------
    # hole = square in enemy camp (their ranks 3-6 relative) that their pawns can never attack
    opp_span = _pawn_attack_span(board, them)
    camp_ranks = (5, 4, 3) if us == chess.WHITE else (2, 3, 4)  # 3rd-5th rank from their side
    camp = chess.SquareSet([chess.square(fi, r) for fi in range(8) for r in camp_ranks])
    holes = camp & ~opp_span
    f["enemy_holes"] = len(holes)
    own_pawn_att = chess.SquareSet()
    for sq in own_pawns:
        own_pawn_att |= board.attacks(sq)
    minors = board.pieces(chess.KNIGHT, us) | board.pieces(chess.BISHOP, us)
    f["outposts_occupied"] = len(minors & holes & own_pawn_att)
    f["holes_controlled"] = len(holes & attacked)

    # --- rooks ---------------------------------------------------------------
    open_f = semi = seventh = 0
    for sq in board.pieces(chess.ROOK, us):
        fi = FILES[chess.square_file(sq)]
        if not (fi & (own_pawns | opp_pawns)):
            open_f += 1
        elif not (fi & own_pawns):
            semi += 1
        if chess.square_rank(sq) == (6 if us == chess.WHITE else 1):
            seventh += 1
    f["rook_open_file"], f["rook_semi_open_file"], f["rook_seventh"] = open_f, semi, seventh

    # --- king safety (of OUR king) ---------------------------------------------
    k = board.king(us)
    zone = _king_zone(board, us)
    attackers, attack_weight = 0, 0.0
    weights = {chess.PAWN: 0.5, chess.KNIGHT: 2, chess.BISHOP: 2, chess.ROOK: 3, chess.QUEEN: 5, chess.KING: 0}
    for sq in chess.SquareSet(board.occupied_co[them]):
        hits = len(board.attacks(sq) & zone)
        if hits:
            attackers += 1
            attack_weight += weights[board.piece_type_at(sq)] * hits
    f["king_zone_attackers"] = attackers
    f["king_zone_attack_weight"] = attack_weight
    shield = 0
    if k is not None:
        kf, kr = chess.square_file(k), chess.square_rank(k)
        for ff in (kf - 1, kf, kf + 1):
            if 0 <= ff < 8:
                for d in (1, 2):
                    rr = kr + d if us == chess.WHITE else kr - d
                    if 0 <= rr < 8 and chess.square(ff, rr) in own_pawns:
                        shield += 1
                        break
        f["king_open_files"] = sum(1 for ff in (kf - 1, kf, kf + 1)
                                   if 0 <= ff < 8 and not (FILES[ff] & own_pawns))
        # virtual mobility: how many squares a queen on the king square would see
        tmp = board.copy(stack=False)
        tmp.remove_piece_at(k)
        tmp.set_piece_at(k, chess.Piece(chess.QUEEN, us))
        f["king_exposure"] = len(tmp.attacks(k) & ~chess.SquareSet(own_occ))
    else:
        f["king_open_files"] = f["king_exposure"] = 0
    f["king_pawn_shield"] = shield

    # --- tactics-ish: hanging / threatened pieces (OUR pieces) ---------------
    hanging = threatened_by_lower = 0
    for sq in chess.SquareSet(own_occ):
        pt = board.piece_type_at(sq)
        if pt == chess.KING:
            continue
        atk = board.attackers(them, sq)
        if atk:
            if not board.attackers(us, sq):
                hanging += 1
            if any(VAL[board.piece_type_at(a)] < VAL[pt] for a in atk):
                threatened_by_lower += 1
    f["hanging_pieces"] = hanging
    f["threatened_by_lower"] = threatened_by_lower

    # --- coordination graph -----------------------------------------------------
    # nodes = our pieces, edge a->b if a defends b. density & defended share.
    pieces = [sq for sq in chess.SquareSet(own_occ) if board.piece_type_at(sq) != chess.KING]
    edges = sum(1 for a in pieces for b in pieces if a != b and b in board.attacks(a))
    defended = sum(1 for b in pieces if board.attackers(us, b))
    f["defence_edges"] = edges
    f["defended_share"] = defended / len(pieces) if pieces else 1.0
    return f


def compute_features(board: chess.Board) -> dict[str, float]:
    us = board.turn
    fu, ft = _side_features(board, us), _side_features(board, not us)
    out: dict[str, float] = {}
    for k in fu:
        out[f"{k}_us"], out[f"{k}_them"] = float(fu[k]), float(ft[k])
        out[f"{k}_diff"] = float(fu[k] - ft[k])
    out["in_check"] = float(board.is_check())
    out["piece_count"] = float(len(board.piece_map()))
    out["legal_moves"] = float(board.legal_moves.count())
    out["checks_available"] = float(sum(1 for m in board.legal_moves if board.gives_check(m)))
    out["captures_available"] = float(sum(1 for m in board.legal_moves if board.is_capture(m)))
    return out
