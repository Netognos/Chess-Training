"""'Reverse psychology': pieces whose LOW removal value hides that they are central to the plan.

A piece that blocks its own side's plan looks cheap in the removal test, because removing it
already does what its side wants (it gets out of the way). Three board/engine checks:
  blocker      - it stands in the line of an own rook/bishop/queen towards something that matters
                 (an open/half-open file, the enemy king zone, an enemy piece)
  vacancy move - with it removed, its side's best move passes through / lands on the square it left
  plan mover   - it is the first piece its side moves in the engine's plan line
Such a piece is reported as 'key to the plan: it has to move', whatever its value says.
"""
from __future__ import annotations

import chess

from .engines import ModernEngine
from .features import _king_zone

NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
         chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
DIRS = {chess.ROOK: [(1, 0), (-1, 0), (0, 1), (0, -1)], chess.BISHOP: [(1, 1), (1, -1), (-1, 1), (-1, -1)]}
DIRS[chess.QUEEN] = DIRS[chess.ROOK] + DIRS[chess.BISHOP]


def blocked_lines(board: chess.Board, sq: int) -> list[str]:
    """Own sliders whose ray runs into the piece on sq and would reach something useful behind it."""
    me = board.piece_at(sq)
    out = []
    enemy_zone = _king_zone(board, not me.color)
    for s in chess.SquareSet(board.occupied_co[me.color]):
        pt = board.piece_type_at(s)
        if pt not in DIRS or s == sq:
            continue
        for df, dr in DIRS[pt]:
            f, r = chess.square_file(s) + df, chess.square_rank(s) + dr
            hit = None
            while 0 <= f < 8 and 0 <= r < 8:
                t = chess.square(f, r)
                if board.piece_at(t):
                    hit = t
                    break
                f, r = f + df, r + dr
            if hit != sq:
                continue
            # what lies behind the blocker on this ray?
            gains = []
            f, r = chess.square_file(sq) + df, chess.square_rank(sq) + dr
            while 0 <= f < 8 and 0 <= r < 8:
                t = chess.square(f, r)
                if t in enemy_zone:
                    gains.append("the enemy king zone")
                p = board.piece_at(t)
                if p:
                    if p.color != me.color:
                        gains.append(f"the {NAMES[p.piece_type]} on {chess.square_name(t)}")
                    break
                f, r = f + df, r + dr
            if df != 0 and dr == 0 and pt in (chess.ROOK, chess.QUEEN):
                # sideways along a rank: towards a file it could use
                stop = chess.square(f - df, r) if 0 <= f - df < 8 else None
                if stop is not None:
                    fm = chess.BB_FILES[chess.square_file(stop)]
                    if not fm & board.pieces_mask(chess.PAWN, me.color):
                        gains.append(f"the {chess.FILE_NAMES[chess.square_file(stop)]}-file")
            if gains:
                out.append(f"blocks the {NAMES[pt]} on {chess.square_name(s)} (towards {', '.join(dict.fromkeys(gains))})")
    return out


def vacancy_move(engine: ModernEngine, board: chess.Board, sq: int, nodes: int = 400_000) -> str | None:
    """Remove the piece, give ITS side the move: does the best move use the vacated square?"""
    side = board.piece_at(sq).color
    b = board.copy(stack=False)
    b.remove_piece_at(sq)
    b.castling_rights = b.clean_castling_rights()
    b.turn = side
    b.ep_square = None
    b.clear_stack()
    if not b.is_valid():
        return None
    lines = engine.search(b.fen(), nodes=nodes)
    if not lines:
        return None
    mv = chess.Move.from_uci(lines[0].pv[0])
    path = chess.SquareSet(chess.between(mv.from_square, mv.to_square)) | chess.SquareSet.from_square(mv.to_square)
    if sq in path:
        return b.san(mv)
    return None


def plan_pieces(engine: ModernEngine, board: chess.Board, color: chess.Color, plan_pv: list[str] | None,
                start_board: chess.Board | None = None, nodes: int = 400_000) -> list[dict]:
    """Pieces of `color` that are key to its plan although they may look cheap."""
    first_mover = None
    if plan_pv:
        b = (start_board or board).copy()
        for u in plan_pv[:6]:
            mv = chess.Move.from_uci(u)
            if mv not in b.legal_moves:
                break
            if b.turn == color and b.piece_type_at(mv.from_square) not in (chess.KING, chess.PAWN):
                first_mover = (mv.from_square, b.san(mv))
                break
            b.push(mv)
    out = []
    for sq in chess.SquareSet(board.occupied_co[color]):
        pt = board.piece_type_at(sq)
        if pt in (chess.KING, chess.PAWN):
            continue
        reasons = blocked_lines(board, sq)
        if reasons or (first_mover and first_mover[0] == sq):
            vm = vacancy_move(engine, board, sq, nodes)
            if vm:
                reasons.append(f"without it, {vm} comes at once through its square")
            if first_mover and first_mover[0] == sq:
                reasons.append(f"it is the first piece moved in the plan ({first_mover[1]})")
            if len(reasons) >= 2 or (first_mover and first_mover[0] == sq):
                out.append(dict(square=chess.square_name(sq), piece=NAMES[pt], reasons=reasons))
    return out
