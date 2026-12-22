"""Endgame technique read from the game: the standard methods, shown on the moves where they were used or missed.

Each item is checked on the board: a rook really stands behind its own passed pawn, a rook really stands between
the enemy king and the pawn, the kings really stand in opposition. Missed items come from the engine's move in
that position, so the exercise answer is always the engine's choice.
"""
from __future__ import annotations

import chess

SIDE = {chess.WHITE: "White", chess.BLACK: "Black"}

TIPS = {
    "rook_behind": "Put the rook behind the passed pawn: every push makes the rook stronger.",
    "cut_off": "Cut the enemy king off with the rook, on the file or rank between the king and the pawn.",
    "outside": "An outside passed pawn pulls the enemy king away: push it, then win the pawns on the other wing.",
    "opposition": "In a pawn ending, take the opposition: kings face each other with one square between, and the other side must give way.",
    "king_up": "In the endgame the king fights: walk it towards the pawns.",
}
SHORT = {"rook_behind": "the rook behind the passed pawn", "cut_off": "cutting the enemy king off with the rook",
         "outside": "the outside passed pawn", "opposition": "taking the opposition",
         "king_up": "bringing the king to the pawns"}
HINTS = {
    "rook_behind": "Where does the rook help the passed pawn most?",
    "cut_off": "Can the rook keep the enemy king away from the pawn?",
    "outside": "Which pawn is far away from the enemy king?",
    "opposition": "Kings face to face: who has to give way?",
    "king_up": "What is the king doing? Bring it closer.",
}


def _passed(b: chess.Board, sq: int, col: chess.Color) -> bool:
    f, r = chess.square_file(sq), chess.square_rank(sq)
    for p in b.pieces(chess.PAWN, not col):
        pf, pr = chess.square_file(p), chess.square_rank(p)
        if abs(pf - f) <= 1 and ((pr > r) if col == chess.WHITE else (pr < r)):
            return False
    return True


def _endgame(b: chess.Board) -> bool:
    return not b.pieces(chess.QUEEN, chess.WHITE) and not b.pieces(chess.QUEEN, chess.BLACK) and \
        len(b.piece_map()) <= 14


def kinds_of(b: chess.Board, m: chess.Move) -> list:
    """The technique a move shows in this position (none, one or more)."""
    if not _endgame(b) or m not in b.legal_moves:
        return []
    col = b.turn
    pt = b.piece_type_at(m.from_square)
    a = b.copy(stack=False)
    a.push(m)
    out = []
    passers = [p for p in a.pieces(chess.PAWN, col) if _passed(a, p, col)]
    ek = a.king(not col)
    if pt == chess.ROOK and passers:
        for p in passers:
            same = chess.square_file(m.to_square) == chess.square_file(p)
            behind = (chess.square_rank(m.to_square) < chess.square_rank(p)) if col == chess.WHITE else \
                (chess.square_rank(m.to_square) > chess.square_rank(p))
            between = all(a.piece_at(chess.square(chess.square_file(p), r)) is None
                          for r in range(min(chess.square_rank(p), chess.square_rank(m.to_square)) + 1,
                                         max(chess.square_rank(p), chess.square_rank(m.to_square))))
            was = chess.square_file(m.from_square) == chess.square_file(p) and \
                ((chess.square_rank(m.from_square) < chess.square_rank(p)) if col == chess.WHITE else
                 (chess.square_rank(m.from_square) > chess.square_rank(p)))
            if same and behind and between and not was:
                out.append("rook_behind")
                break
            if ek is not None:
                kf, pf, rf = chess.square_file(ek), chess.square_file(p), chess.square_file(m.to_square)
                if min(kf, pf) < rf < max(kf, pf) and chess.square_file(m.from_square) != rf and \
                        not b.is_capture(m) and not a.is_attacked_by(not col, m.to_square):
                    out.append("cut_off")
                    break
    if pt == chess.PAWN and m.from_square in [p for p in b.pieces(chess.PAWN, col) if _passed(b, p, col)]:
        f = chess.square_file(m.from_square)
        others = [chess.square_file(p) for p in b.pieces(chess.PAWN, chess.WHITE) | b.pieces(chess.PAWN, chess.BLACK)
                  if p != m.from_square]
        if f in (0, 1, 6, 7) and others and min(abs(f - x) for x in others) >= 3:
            out.append("outside")
    only_kp = all(b.piece_type_at(s) in (chess.KING, chess.PAWN) for s in b.piece_map())
    if pt == chess.KING and only_kp and ek is not None:
        d_f = abs(chess.square_file(m.to_square) - chess.square_file(ek))
        d_r = abs(chess.square_rank(m.to_square) - chess.square_rank(ek))
        if (d_f == 0 and d_r == 2) or (d_r == 0 and d_f == 2):
            out.append("opposition")
    if pt == chess.KING and not out and not b.is_check():
        tgt = list(a.pieces(chess.PAWN, not col))
        if tgt:
            d0 = min(chess.square_distance(m.from_square, t) for t in tgt)
            d1 = min(chess.square_distance(m.to_square, t) for t in tgt)
            if d1 < d0 and d1 <= 2:
                out.append("king_up")
    return out


def find(plies: list) -> list:
    """Technique items: dict(idx, side, kind, played(bool), move, best, text, tip, hint)."""
    out = []
    for i, q in enumerate(plies):
        if q.get("phase") != "endgame":
            continue
        b = chess.Board(q["fen"])
        if not _endgame(b):
            continue
        col = b.turn
        m = chess.Move.from_uci(q["uci"])
        alts = q.get("alternatives") or []
        best_san = alts[0]["san"] if alts else None
        ks_played = kinds_of(b, m)
        ks_best = []
        if best_san and best_san != q["san"]:
            try:
                ks_best = kinds_of(b, b.parse_san(best_san))
            except ValueError:
                ks_best = []
        mv = f"{q['num']}{q['san']}"
        if ks_best and q.get("cls") in ("inaccuracy", "mistake", "blunder"):
            k = ks_best[0]
            out.append(dict(idx=i, side=SIDE[col], kind=k, played=False, move=mv, best=best_san,
                            text=f"{mv} missed {SHORT[k]}: {best_san} was the method",
                            tip=TIPS[k], hint=HINTS[k]))
        w_ = (q.get("eval") or {}).get("wp", 50)
        mw_ = w_ if col == chess.WHITE else 100 - w_
        if ks_played and q.get("cls") in ("best", "good") and ks_played[0] != "king_up" and 20 < mw_ < 97 \
                and not (ks_best and q.get("cls") in ("inaccuracy", "mistake", "blunder")):
            k = ks_played[0]
            out.append(dict(idx=i, side=SIDE[col], kind=k, played=True, move=mv, best=q["san"],
                            text=f"{mv}: {SHORT[k]}",
                            tip=TIPS[k], hint=HINTS[k]))
    # one item per side and kind for played technique (the first time), every missed one
    seen, res = set(), []
    for t in out:
        key = (t["side"], t["kind"], t["played"])
        if t["played"] and key in seen:
            continue
        seen.add(key)
        res.append(t)
    return res
