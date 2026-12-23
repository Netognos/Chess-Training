"""The idea behind an opening move: what it aims at and what the other side has to do about it. Each idea is a fact on the board
(who attacks f7, which pawns stand side by side, which knight guards the centre) with its meaning."""
from __future__ import annotations

import chess

P, N, B, R, Q, K = range(1, 7)
sn, fl = chess.square_name, chess.square_file


def _pawn(b, name: str, c: bool) -> bool:
    """A pawn of colour c on this square, written from White's side (d4 for Black is d5)."""
    s = chess.parse_square(name)
    return b.piece_at(s if c else chess.square_mirror(s)) == chess.Piece(P, c)


def _sq(name: str, c: bool) -> str:
    s = chess.parse_square(name)
    return sn(s if c else chess.square_mirror(s))


def ideas(b: chess.Board, m: chess.Move) -> list:
    """[(key, clause, keys of plain facts that it replaces)], the most telling first."""
    c, foe = b.turn, not b.turn
    you, opp = ("White", "Black") if c else ("Black", "White")
    x = b.copy(stack=False)
    x.push(m)
    pt, t = b.piece_type_at(m.from_square), m.to_square
    out = []
    own = lambda n: _pawn(x, n, c)                                          # noqa: E731
    # the weak point next to the king
    weak = chess.F7 if c else chess.F2
    home = chess.E8 if c else chess.E1
    if not b.is_capture(m) and x.king(foe) == home and x.piece_at(weak) == chess.Piece(P, foe):
        a, d = x.attackers(c, weak), x.attackers(foe, weak)
        if t in a and list(d) == [home]:
            n = len(a)
            out.append(("weak", f"aims at {sn(weak)}, which only the king protects" + (f": with {n} attackers it is a real threat, and {opp} has to answer it" if n > 1 and not x.is_check() else ""), {"dev"}))
        elif t in a and len(a) >= 2 and len(d) <= len(a):
            out.append(("weak", f"attacks {sn(weak)} next to the {'black' if c else 'white'} king again, now with {len(a)} pieces", {"dev"}))
    # the piece that holds the centre
    if pt == B:
        for s in x.attacks(t):
            if x.piece_at(s) == chess.Piece(N, foe) and s not in b.attacks(m.from_square):
                g = [q for q in x.attacks(s) if q in (chess.D4, chess.E4, chess.D5, chess.E5) and x.piece_at(q) == chess.Piece(P, foe) and (x.attackers(c, q) or q in (chess.E5, chess.D5) and c or q in (chess.E4, chess.D4) and not c)]
                if g:
                    out.append(("holder", f"goes for the knight on {sn(s)}, the piece that protects the pawn on {sn(g[0])}", {"dev", "pin"}))
    if pt == P:
        side = fl(t) in (2, 5)
        hit = [s for s in x.attacks(t) if x.piece_at(s) == chess.Piece(P, foe) and s in (chess.D4, chess.E4, chess.D5, chess.E5)]
        if side and hit and not b.is_capture(m):
            out.append(("challenge", f"attacks the centre pawn on {sn(hit[0])} from the side: if it takes, {you} has more centre pawns left", {"hit", "gambit"} if x.is_attacked_by(c, t) else {"hit"}))
        if side and not hit and not b.is_capture(m) and fl(t) == 2 and x.piece_at(chess.E5 if not c else chess.E4) is None and _pawn(b, "c2", c):
            q = "d5" if c else "d4"
            if chess.parse_square(q) in x.attacks(t) and x.piece_at(chess.parse_square(q)) is None and _pawn(b, "d2", foe) and (c or not _pawn(x, "e4", True)):
                out.append(("sidepawn", f"makes it costly for {opp} to put a pawn on {q}: it would be traded for this side pawn", {"cover"}))
        if side and not hit and not b.is_capture(m) and fl(t) == 2 and not c and chess.D4 in x.attacks(t) and _pawn(x, "e4", True) and _pawn(b, "d2", foe):
            out.append(("sidepawn", f"answers the centre from the side: when {opp} plays d4, a side pawn is traded for a centre pawn", {"cover"}))
        both = chess.SquareSet([chess.parse_square(_sq("d4", c)), chess.parse_square(_sq("e4", c))])
        if own("d4") and own("e4") and t in both and not any(x.attackers(foe, q) & x.pieces(P, foe) for q in both):
            out.append(("duo", f"puts two pawns side by side in the centre; {opp} has to attack them, or {you} plays with more space", {"centre", "guard"}))
        if x.king(c) == (chess.E1 if c else chess.E8):          # the line to the weak point is closed
            wk = chess.F2 if c else chess.F7
            sl = [q for q in b.attackers(foe, wk) if q not in x.attackers(foe, wk) and b.piece_type_at(q) in (B, Q)]
            if sl:
                out.append(("shutline", f"closes the line of the {'bishop' if b.piece_type_at(sl[0]) == B else 'queen'} to {sn(wk)}", {"centre"}))
        kn = [] if b.is_capture(m) else [s for s in x.attacks(t) if x.piece_at(s) == chess.Piece(N, foe) and s not in b.attacks(m.from_square)]
        if kn and x.attackers(c, t) and fl(t) in (2, 3, 4, 5):
            out.append(("drive", f"chases the knight on {sn(kn[0])} and wins time for the centre", {"hit", "centre"}))
        bi = [s for s in x.attacks(t) if x.piece_at(s) == chess.Piece(B, foe)]
        if bi and fl(t) in (0, 1, 6, 7):
            y = [s for s in chess.SquareSet(x.occupied_co[c]) if s in x.attacks(bi[0]) and x.piece_type_at(s) == N]
            out.append(("ask", f"asks the bishop on {sn(bi[0])} what it wants: " + (f"take the knight on {sn(y[0])} or go back" if y else "it has to move again"), {"hit"}))
        if fl(t) in (0, 7) and not bi and not b.is_capture(m):
            pin = chess.parse_square(_sq("g5" if fl(t) == 7 else "b5", foe))   # where the enemy bishop would come
            kn_ = chess.parse_square(_sq("f3" if fl(t) == 7 else "c3", c))
            if x.piece_at(kn_) == chess.Piece(N, c) and pin in x.attacks(t) and any(pin in b.attacks(s) for s in b.pieces(B, foe)):
                out.append(("keepoff", f"keeps the bishop away from {sn(pin)}, where it would pin the knight on {sn(kn_)}" if fl(kn_) == 5 or x.king(c) == (chess.E1 if c else chess.E8) else f"keeps the bishop away from {sn(pin)}", {"nothing"}))
            else:
                q = chess.parse_square(_sq("b5" if fl(t) == 0 else "g5", foe))
                w = [z for z in ("knight", "bishop") if any(q in b.attacks(k) for k in b.pieces(N if z == "knight" else B, foe))]
                if q in x.attacks(t) and w and x.piece_at(q) is None:
                    out.append(("keepoff", f"takes the square {sn(q)} away from the {' and the '.join(w)}", {"nothing"}))
        if b.is_capture(m) and fl(m.from_square) in (2, 5) and fl(t) in (3, 4) and b.piece_type_at(t) == P:
            out.append(("tradeside", "trades a side pawn for a centre pawn", {"take"}))
    if pt == B and t in (chess.B2, chess.G2, chess.B7, chess.G7):
        far = [q for q in (chess.D4, chess.E4, chess.D5, chess.E5) if x.piece_at(q) == chess.Piece(P, foe) and q in x.attacks(t)]
        if far:
            out.append(("aim", f"puts the pawn on {sn(far[0])} under long-range fire", {"fianchetto", "hit"}))
        elif x.pieces(P, foe) & chess.SquareSet([chess.D4, chess.E4, chess.D5, chess.E5]) and not x.pieces(P, c) & chess.SquareSet([chess.D4, chess.E4, chess.D5, chess.E5]):
            out.append(("wait", f"lets {opp} have the centre pawns first, to attack them later from a distance", {"fianchetto"}))
    return out
