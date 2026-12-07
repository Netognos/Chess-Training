"""Static piece quality - the 'quick glance' without looking ahead.

Only the current board: is the piece safe, does it have squares, is it active, is it trapped?
Compared with the dynamic (search) value, the difference shows where lookahead matters:
a piece that looks bad but is worth a lot (h8 knight: it can be rescued), or one that looks
fine but is lost (a bishop that will be chased).
"""
from __future__ import annotations

import chess

from .features import VAL, _king_zone, _pawn_attack_span

CENTER_DIST = {sq: max(abs(chess.square_file(sq) - 3.5), abs(chess.square_rank(sq) - 3.5)) for sq in chess.SQUARES}


def piece_features(board: chess.Board, sq: int) -> dict:
    pc = board.piece_at(sq)
    us, them, pt = pc.color, not pc.color, pc.piece_type
    enemy_pawn_att = chess.SquareSet()
    for p in board.pieces(chess.PAWN, them):
        enemy_pawn_att |= board.attacks(p)
    # squares attacked by cheaper enemy pieces (where this piece can't safely stand)
    cheaper_att = chess.SquareSet()
    for s in chess.SquareSet(board.occupied_co[them]):
        if VAL[board.piece_type_at(s)] < VAL[pt] and board.piece_type_at(s) != chess.KING:
            cheaper_att |= board.attacks(s)
    att = board.attacks(sq)
    own = chess.SquareSet(board.occupied_co[us])
    moves = att & ~own
    safe_moves = [t for t in moves if t not in cheaper_att and
                  (not board.attackers(them, t) or board.attackers(us, t) or
                   (board.piece_at(t) and VAL[board.piece_type_at(t)] >= VAL[pt]))]
    attackers = board.attackers(them, sq)
    defenders = board.attackers(us, sq)
    f = dict(
        nominal=VAL[pt],
        attacked=len(attackers), defended=len(defenders),
        hanging=float(bool(attackers) and not defenders),
        attacked_by_cheaper=float(any(VAL[board.piece_type_at(a)] < VAL[pt] for a in attackers)),
        our_move=float(board.turn == us),
        pinned=float(board.is_pinned(us, sq)),
        mobility=len(moves), safe_moves=len(safe_moves),
        trapped=float(pt != chess.PAWN and len(safe_moves) <= 1),
        centrality=3.5 - CENTER_DIST[sq],
        enemy_half=float((chess.square_rank(sq) >= 4) if us == chess.WHITE else (chess.square_rank(sq) <= 3)),
        hits_king_zone=len(att & _king_zone(board, them)),
        defends_own=len(att & own),
        attacks_enemy=len(att & chess.SquareSet(board.occupied_co[them])),
    )
    rel_rank = chess.square_rank(sq) if us == chess.WHITE else 7 - chess.square_rank(sq)
    fi = chess.BB_FILES[chess.square_file(sq)]
    f["outpost"] = float(pt in (chess.KNIGHT, chess.BISHOP) and rel_rank >= 3
                         and sq not in _pawn_attack_span(board, them)
                         and bool(board.attackers_mask(us, sq) & board.pieces_mask(chess.PAWN, us)))
    f["open_file"] = float(pt in (chess.ROOK, chess.QUEEN) and not fi & board.pieces_mask(chess.PAWN, us))
    if pt == chess.BISHOP:
        light = bool(chess.BB_LIGHT_SQUARES & chess.BB_SQUARES[sq])
        mask = chess.BB_LIGHT_SQUARES if light else chess.BB_DARK_SQUARES
        f["own_pawns_same_colour"] = len(board.pieces(chess.PAWN, us) & chess.SquareSet(mask))
    else:
        f["own_pawns_same_colour"] = 0
    if pt == chess.PAWN:
        ahead = [chess.square(ff, rr) for ff in (chess.square_file(sq) - 1, chess.square_file(sq), chess.square_file(sq) + 1)
                 if 0 <= ff < 8 for rr in (range(chess.square_rank(sq) + 1, 8) if us == chess.WHITE
                                           else range(chess.square_rank(sq) - 1, -1, -1))]
        f["passed"] = float(not any(board.piece_at(t) == chess.Piece(chess.PAWN, them) for t in ahead))
        f["advanced"] = rel_rank
        stop = sq + (8 if us == chess.WHITE else -8)
        f["blocked"] = float(0 <= stop < 64 and board.piece_at(stop) is not None)
    else:
        f["passed"] = f["advanced"] = f["blocked"] = 0.0
    return f


def glance(f: dict) -> float:
    """A simple, hand-set quick-glance score (no learning): positive = good piece."""
    if f["nominal"] == 1:
        return 1.0 + 1.5 * f["passed"] * (1 + f["advanced"] / 3) - 0.5 * f["blocked"] - 0.8 * f["hanging"]
    s = 0.25 * f["safe_moves"] + 0.3 * f["centrality"] + 0.4 * f["enemy_half"] + 0.3 * f["hits_king_zone"]
    s += 0.6 * f["outpost"] + 0.5 * f["open_file"] - 0.15 * f["own_pawns_same_colour"]
    danger = f["hanging"] + f["attacked_by_cheaper"]
    s -= (1.0 if f["our_move"] else 3.0) * danger       # attacked + our move = can still be saved
    s -= 1.5 * f["trapped"] + 0.5 * f["pinned"]
    return s
