"""Static vs dynamic piece value -> what the plan revolves around.

static  = what a piece is worth right now WITHOUT looking ahead:
          * NNUE's own per-piece value from `eval` (network, no search)
          * plain board facts: safe squares, attacked targets, defended, can it escape
dynamic = what the search says it is worth (remove it, search again)
surprise = dynamic - static. A big positive surprise: the piece looks bad but the engine
          counts on it (a plan to free/use it - the h8 knight). A big negative surprise: it
          looks fine but is worth little (lost anyway, overloaded, about to be traded).
involvement: does the engine's best line actually do something with that piece?
"""
from __future__ import annotations

import chess

from .engines import ModernEngine
from .features import VAL
from .piece_value import dynamic_values

NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop",
         chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}


def safe_squares(board: chess.Board, sq: int) -> int:
    """Squares the piece can move to without being taken by a cheaper piece or for free."""
    pc = board.piece_at(sq)
    them = not pc.color
    n = 0
    for t in board.attacks(sq) if pc.piece_type != chess.PAWN else []:
        occ = board.piece_at(t)
        if occ and occ.color == pc.color:
            continue
        atk = board.attackers(them, t)
        if not atk:
            n += 1
            continue
        if min(VAL[board.piece_type_at(a)] for a in atk) >= VAL[pc.piece_type] and board.attackers(pc.color, t):
            n += 1
    return n


def static_facts(board: chess.Board, sq: int) -> dict:
    pc = board.piece_at(sq)
    us, them = pc.color, not pc.color
    targets = [t for t in board.attacks(sq) if board.piece_at(t) and board.piece_at(t).color == them]
    centre = chess.SquareSet([chess.D4, chess.E4, chess.D5, chess.E5, chess.C4, chess.F4, chess.C5, chess.F5])
    ss = safe_squares(board, sq)
    return dict(safe_squares=ss, trapped=pc.piece_type != chess.PAWN and ss == 0,
                attacks_pieces=len(targets), centre_control=len(board.attacks(sq) & centre),
                defended=bool(board.attackers(us, sq)), attacked=bool(board.attackers(them, sq)))


def involvement(board: chess.Board, pv: list[str], sq: int, plies: int = 8) -> str | None:
    """What the line does with the piece that starts on sq: moves it / it gets captured /
    its safe squares change a lot. None = the line leaves it alone."""
    b = board.copy()
    cur = sq
    ss0 = safe_squares(b, sq) if b.piece_type_at(sq) != chess.PAWN else None
    for u in pv[:plies]:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        if mv.from_square == cur:
            return f"moved ({b.san(mv)})"
        if mv.to_square == cur:
            return f"captured ({b.san(mv)})"
        b.push(mv)
    if ss0 is not None and b.piece_at(cur):
        ss1 = safe_squares(b, cur)
        if abs(ss1 - ss0) >= 3:
            return f"{'freed' if ss1 > ss0 else 'restricted'} ({ss0} -> {ss1} safe squares)"
    return None


def value_change_involvement(engine: ModernEngine, board: chess.Board, pv: list[str], min_cp: int = 100,
                             plies: int = 8) -> dict[str, str]:
    """'Doing something' without necessarily moving: the piece's own (static, network) value at the
    quiet end of the line differs clearly from its value now. Pieces are followed if they move."""
    from .attribution import track
    from .variation import quiet_endpoint
    q = max(2, quiet_endpoint(board, pv[:plies]))
    end, where = track(board, pv[:q])
    v0, v1 = engine.piece_values(board.fen()), engine.piece_values(end.fen())
    out = {}
    for k, w in where.items():
        a, b_ = v0.get(chess.square_name(k)), v1.get(chess.square_name(w))
        if a is None or b_ is None:
            continue
        d = 100 * (b_ - a) * (1 if board.piece_at(k).color == chess.WHITE else -1)
        if abs(d) >= min_cp:
            out[chess.square_name(k)] = f"value {'+' if d > 0 else ''}{int(d)} cp along the line"
    return out


def static_vs_dynamic(engine: ModernEngine, fen: str, nodes: int = 100_000, tempo_check: bool = False) -> list[dict]:
    board = chess.Board(fen)
    pov = board.turn
    static = engine.piece_values(fen)                      # pawns, White-relative, no search
    dyn = {d["square"]: d for d in dynamic_values(engine, fen, nodes=nodes, tempo_check=tempo_check)[1:]}
    out = []
    for name, d in dyn.items():
        sq = chess.parse_square(name)
        pc = board.piece_at(sq)
        st = static.get(name)
        if st is None:
            continue
        st_own = round(100 * (st if pc.color == chess.WHITE else -st))   # value to its own side, cp
        out.append(dict(square=name, piece=pc.symbol(), side="ours" if pc.color == pov else "theirs",
                        static_cp=st_own, dynamic_cp=d["value_cp"], surprise=d["value_cp"] - st_own,
                        robust_cp=d.get("robust_cp"), value_reply_cp=d.get("value_reply_cp"),
                        tempo_artefact=d.get("tempo_artefact"),
                        robust_surprise=(d["robust_cp"] - st_own) if d.get("robust_cp") is not None else None,
                        **static_facts(board, sq)))
    out.sort(key=lambda r: -abs(r["surprise"]))
    return out
