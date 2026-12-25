"""The keys and features shared by the master-plan builder (scripts/build_master_plans.py) and the review (master_plans.py)."""
from __future__ import annotations

import hashlib

import chess

NAME = {chess.PAWN: "", chess.KNIGHT: "N", chess.BISHOP: "B", chess.ROOK: "R", chess.QUEEN: "Q", chess.KING: "K"}


def _hash(s: str) -> str:
    return hashlib.blake2b(s.encode(), digest_size=8).hexdigest()


def exact_key(b: chess.Board) -> str:
    return _hash("e" + " ".join(b.fen().split(" ")[:3]))


def skeleton_key(b: chess.Board) -> str:
    """Where the pawns stand, on which wing each king is, and whose move it is."""
    def wing(c):
        f = chess.square_file(b.king(c))
        return "q" if f <= 2 else "k" if f >= 5 else "c"
    return _hash(f"s{int(b.pawns & b.occupied_co[True]):x}.{int(b.pawns & b.occupied_co[False]):x}.{wing(True)}{wing(False)}{int(b.turn)}")


def _zone(sq: int) -> str:
    f = chess.square_file(sq)
    return "q" if f <= 2 else "k" if f >= 5 else "c"


def features(boards: list, moves: list) -> dict:
    """{True: set of White's features, False: Black's} over these half-moves; boards has one more entry than moves."""
    out = {True: set(), False: set()}
    start, end = boards[0], boards[-1]
    where = {s: s for s in chess.SquareSet(start.occupied)}           # square now -> square at the start
    zones = {True: {"q": 0, "c": 0, "k": 0}, False: {"q": 0, "c": 0, "k": 0}}
    for b, m in zip(boards, moves):
        c, pt = b.turn, b.piece_type_at(m.from_square)
        if pt is None:
            break
        if b.is_capture(m):
            at = m.to_square + (-8 if c else 8) if b.is_en_passant(m) else m.to_square
            victim = b.piece_type_at(at)
            if victim and victim != chess.PAWN:
                out[not c].add("x:" + NAME[victim])
            where.pop(at, None)
        if b.is_castling(m):
            out[c].add("c:O-O" if b.is_kingside_castling(m) else "c:O-O-O")
            rank = chess.square_rank(m.from_square)
            rf, rt = (7, 5) if b.is_kingside_castling(m) else (0, 3)
            r = chess.square(rf, rank)
            if r in where:
                where[chess.square(rt, rank)] = where.pop(r)
        if m.from_square in where:
            where[m.to_square] = where.pop(m.from_square)
        if pt == chess.PAWN:
            out[c].add("p:" + chess.square_name(m.to_square))
        if pt != chess.KING:
            zones[c][_zone(m.to_square)] += 2 if pt == chess.PAWN else 1
    for now, was in where.items():
        p = end.piece_at(now)
        if p and now != was and p.piece_type not in (chess.PAWN, chess.KING):
            out[p.color].add(f"m:{NAME[p.piece_type]}{chess.square_name(was)}>{chess.square_name(now)}")
    for c in (True, False):
        z = zones[c]
        total = sum(z.values())
        if total:
            best = max(z, key=z.get)
            if z[best] >= 0.45 * total:
                out[c].add("z:" + best)
        for sq in end.pieces(chess.PAWN, not c):
            if sum(1 for a in end.attackers(c, sq) if end.piece_type_at(a) not in (chess.PAWN, chess.KING)) >= 2:
                out[c].add("t:" + chess.square_name(sq))
        majors = end.pieces(chess.ROOK, c) | end.pieces(chess.QUEEN, c)
        for f in range(8):
            on = [s for s in majors if chess.square_file(s) == f]
            if len(on) >= 2 and any(end.piece_type_at(s) == chess.ROOK for s in on):
                out[c].add("f:" + "abcdefgh"[f])
        for q in end.pieces(chess.QUEEN, c):
            for bi in end.pieces(chess.BISHOP, c):
                ray = chess.ray(q, bi)
                if ray and chess.square_file(q) != chess.square_file(bi) and chess.square_rank(q) != chess.square_rank(bi) \
                        and not chess.between(q, bi) & end.occupied:
                    front = max(q, bi, key=lambda s: chess.square_rank(s) if c else -chess.square_rank(s))
                    ahead = [s for s in chess.SquareSet(ray) if (chess.square_rank(s) > chess.square_rank(front)) == c
                             and chess.square_rank(s) != chess.square_rank(front)]
                    if ahead:
                        far = max(ahead, key=lambda s: abs(chess.square_rank(s) - chess.square_rank(front)))
                        if (chess.square_rank(far) >= 5) if c else (chess.square_rank(far) <= 2):
                            back = q if front == bi else bi
                            out[c].add(f"d:{chess.square_name(back)}{chess.square_name(far)}")
        files = [0] * 8
        for sq in end.pieces(chess.PAWN, not c):
            files[chess.square_file(sq)] += 1
        for f, k in enumerate(files):
            if k >= 2:
                out[c].add("s:dbl-" + "abcdefgh"[f])
            if k and not (f and files[f - 1]) and not (f < 7 and files[f + 1]):
                out[c].add("s:iso-" + "abcdefgh"[f])
    return out
