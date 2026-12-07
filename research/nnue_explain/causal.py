"""Causal reasons, decided by the engine (faithful by construction).

Instead of guessing which features made a move best, we ask the engine:

1. Piece dependencies - remove each piece (one at a time) and re-search the best
   move M1 and the alternative M2. If M1's advantage over M2 collapses, M1 *relies on*
   that piece; if it grows, the piece *stands in M1's way* (a defender / obstacle).
2. Square choice - compare M1 with the other legal moves of the same piece:
   "why this square and not another".
3. Each key piece is described with observable, measured facts (outpost, open file,
   near a king, attacked/defended...), so the text says *what* the piece does.

Every reason carries the measured centipawn effect; nothing comes from an LLM.
Limits: removal is a blunt edit (it also changes material), and the moving pieces of
M1/M2 can't be removed - they are covered by the square-choice test instead.
"""
from __future__ import annotations

import chess

from .engines import ModernEngine
from .features import _king_zone, _pawn_attack_span

NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
         chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
CLIP = 1500


def _clip(x: int) -> int:
    return max(-CLIP, min(CLIP, x))


def describe_piece(board: chess.Board, sq: int, m1: chess.Move | None) -> list[str]:
    """Observable facts about one piece (measured, not interpreted)."""
    pc = board.piece_at(sq)
    us, them = pc.color, not pc.color
    facts = []
    if m1 is not None and (sq == m1.to_square or m1.to_square in board.attacks(sq)):
        facts.append(f"{'stands on' if sq == m1.to_square else 'controls'} {chess.square_name(m1.to_square)}, "
                     f"the square the move goes to")
    n_att, n_def = len(board.attackers(them, sq)), len(board.attackers(us, sq))
    if n_att:
        facts.append(f"attacked {n_att}x, defended {n_def}x")
    if board.is_pinned(us, sq):
        facts.append("pinned")
    for color, who in ((them, "the enemy king"), (us, "its own king")):
        if sq in _king_zone(board, color):
            facts.append(f"next to {who}")
            break
    fi = chess.BB_FILES[chess.square_file(sq)]
    pawns = board.pieces_mask(chess.PAWN, chess.WHITE) | board.pieces_mask(chess.PAWN, chess.BLACK)
    if pc.piece_type in (chess.ROOK, chess.QUEEN):
        if not fi & pawns:
            facts.append("on an open file")
        elif not fi & board.pieces_mask(chess.PAWN, us):
            facts.append("on a half-open file")
    if pc.piece_type in (chess.KNIGHT, chess.BISHOP):
        r = chess.square_rank(sq) if us == chess.WHITE else 7 - chess.square_rank(sq)
        if r >= 3 and sq not in _pawn_attack_span(board, them) and board.attackers_mask(us, sq) & board.pieces_mask(chess.PAWN, us):
            facts.append("on an outpost (no enemy pawn can chase it)")
    if pc.piece_type == chess.PAWN:
        f, r = chess.square_file(sq), chess.square_rank(sq)
        ahead = [chess.square(ff, rr) for ff in (f - 1, f, f + 1) if 0 <= ff < 8
                 for rr in (range(r + 1, 8) if us == chess.WHITE else range(r - 1, -1, -1))]
        if not any(board.piece_at(s2) == chess.Piece(chess.PAWN, them) for s2 in ahead):
            facts.append("a passed pawn")
        if not any(board.pieces(chess.PAWN, us) & chess.BB_FILES[ff] for ff in (f - 1, f + 1) if 0 <= ff < 8):
            facts.append("isolated")
    return facts


def causal_reasons(engine: ModernEngine, fen: str, m1: str, m2: str, nodes: int = 40_000,
                   min_cp: int = 30, max_square_alts: int = 6, equal_cp: int = 30) -> dict:
    root = chess.Board(fen)
    mv1, mv2 = chess.Move.from_uci(m1), chess.Move.from_uci(m2)
    gap0 = _clip(engine.search_move(root, m1, nodes)) - _clip(engine.search_move(root, m2, nodes))
    thr = max(min_cp, 0.5 * abs(gap0))
    if gap0 < equal_cp:   # signed: a flipped or tiny edge at this depth = no clear preference
        # practically equal moves: there is no 'why this one' to explain
        return dict(best=root.san(mv1), alternative=root.san(mv2), advantage_cp=int(gap0),
                    practically_equal=True, moved_piece=None, key_pieces=[], threshold_cp=int(thr), nodes=nodes)

    deps = []
    for sq, pc in root.piece_map().items():
        if pc.piece_type == chess.KING or sq in (mv1.from_square, mv2.from_square):
            continue
        b = root.copy(stack=False)
        b.remove_piece_at(sq)
        b.castling_rights = b.clean_castling_rights()   # a removed rook takes its castling right with it
        b.clear_stack()
        if not b.is_valid() or mv1 not in b.legal_moves or mv2 not in b.legal_moves:
            continue
        g = _clip(engine.search_move(b, m1, nodes)) - _clip(engine.search_move(b, m2, nodes))
        effect = gap0 - g          # > 0: M1's edge shrinks without this piece
        ours = pc.color == root.turn
        if abs(effect) >= thr:
            if effect > 0 and not ours and mv1.from_square in root.attacks(sq):
                relation = f"the move answers its attack on our {NAMES[root.piece_type_at(mv1.from_square)]}"
            elif effect > 0 and not ours and any(_real_threat(root, sq, t) for t in root.attacks(sq)):
                relation = "the move answers the threat it makes"
            else:
                relation = ("the move relies on it" if ours else "the move exploits it") if effect > 0 else \
                           ("the move works better without it" if ours else "it defends against the move")
            deps.append(dict(square=chess.square_name(sq), piece=NAMES[pc.piece_type],
                             side="ours" if ours else "theirs", relation=relation,
                             effect_cp=int(effect), facts=describe_piece(root, sq, mv1)))
    deps.sort(key=lambda d: -abs(d["effect_cp"]))

    # why this square: other moves of the same piece
    alts = [m for m in root.legal_moves if m.from_square == mv1.from_square and m != mv1][:max_square_alts]
    s1 = _clip(engine.search_move(root, m1, nodes))
    square_cmp = []
    for m in alts:
        square_cmp.append(dict(move=root.san(m), deficit_cp=int(s1 - _clip(engine.search_move(root, m.uci(), nodes)))))
    square_cmp.sort(key=lambda d: d["deficit_cp"])
    moved = root.piece_at(mv1.from_square)
    return dict(best=root.san(mv1), alternative=root.san(mv2), advantage_cp=int(gap0), practically_equal=False,
                moved_piece=dict(piece=NAMES[moved.piece_type], from_sq=chess.square_name(mv1.from_square),
                                 to_sq=chess.square_name(mv1.to_square),
                                 next_best_square=square_cmp[0] if square_cmp else None,
                                 facts_after=describe_piece(_after(root, mv1), mv1.to_square, None)),
                key_pieces=deps[:4], threshold_cp=int(thr), nodes=nodes)


def _real_threat(board: chess.Board, attacker_sq: int, target_sq: int) -> bool:
    """attacker hits one of our pieces that is undefended or worth more than the attacker."""
    from .features import VAL
    t = board.piece_at(target_sq)
    if t is None or t.color != board.turn or t.piece_type == chess.KING:
        return False
    a = board.piece_type_at(attacker_sq)
    return not board.attackers(board.turn, target_sq) or VAL[a] < VAL[t.piece_type]


def _after(board: chess.Board, mv: chess.Move) -> chess.Board:
    b = board.copy(stack=False)
    b.push(mv)
    return b
