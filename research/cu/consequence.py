"""Why the opponent's reply hurts, when 'it allows X' alone would only name the reply.

Every answer is a fact that holds on the board right after the reply (or, for lost castling, inside the first moves
of the shown line) and that the better move avoids. No fact found: '' (the review then says nothing extra).
"""
from __future__ import annotations

import chess

from .positional import PN, VAL, safe_squares


def _see(b: chess.Board, sq: int, col: chess.Color) -> int:
    from .tactic_words import see_square
    return see_square(b, sq, col)


def _play(b: chess.Board, line: list, n: int) -> list:
    """Boards after each of the first n legal moves of the line (b itself is not changed)."""
    x, out = b.copy(stack=False), []
    for u in line[:n]:
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            break
        x.push(m)
        out.append(x.copy(stack=False))
    return out


def _loses_castling(b: chess.Board, line: list, us: chess.Color) -> str:
    """The king move of `us` in the line that gives up castling (and is not castling itself)."""
    x = b.copy(stack=False)
    for u in line[:8]:
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            return ""
        if x.turn == us and x.is_castling(m):
            return ""
        if x.turn == us and x.piece_type_at(m.from_square) == chess.KING and x.has_castling_rights(us):
            return x.san(m)
        x.push(m)
    return ""


def why_reply(fen: str, line: list, best: list | None = None) -> str:
    """fen: before the move played; line: [move played, reply, ...]; best: the engine's line instead (UCI moves)."""
    if len(line) < 2:
        return ""
    b0 = chess.Board(fen)
    us = b0.turn
    mv, rep = chess.Move.from_uci(line[0]), chess.Move.from_uci(line[1])
    bs = _play(b0, line, 2)
    if len(bs) < 2:
        return ""
    b1, b2 = bs                                       # after the move, after the reply (we are to move)
    recapture = b0.is_capture(mv) and rep.to_square == mv.to_square
    lead = "it takes back and " if recapture else "it "
    # 0. the reply takes on a square that a piece used to guard; now only a pawn in front of the king can take back
    if b1.is_capture(rep) and not recapture:
        t, k = rep.to_square, b1.king(us)
        guards = [s for s in b1.attackers(us, t) if s != k]
        was = [s for s in b0.attackers(us, t) if b0.piece_type_at(s) not in (chess.PAWN, chess.KING)]
        if mv.from_square in was and guards and all(b1.piece_type_at(s) == chess.PAWN and chess.square_distance(s, k) <= 1 for s in guards) \
                and b1.pieces(chess.QUEEN, not us) and chess.square_file(k) not in (3, 4) and len(line) > 2 and line[2][2:4] == chess.square_name(t):
            return f"now only the {chess.FILE_NAMES[chess.square_file(guards[0])]}-pawn can take back on {chess.square_name(t)}, and that opens the king's cover for good"
    g = "" if recapture else takes_guard(b1.fen(), rep.uci())
    if g:
        return f"it {g}"
    # 1. the reply attacks a piece that was not in danger before: a tempo
    hits = [s for s in b2.pieces(chess.QUEEN, us) | b2.pieces(chess.ROOK, us) | b2.pieces(chess.BISHOP, us) | b2.pieces(chess.KNIGHT, us)
            if _see(b2, s, not us) > 0 and _see(b1, s, not us) <= 0 and used_in_line(s, line[2:], b2, 4)]
    if b1.is_capture(rep) and len(line) > 2 and line[2][2:4] == line[1][2:4]:
        hits = []                                      # the piece that attacks is taken at once
    if hits and b1.is_capture(rep) and not recapture and _see(b1, rep.to_square, not us) > 0:
        return ""                                      # the capture itself is the point
    if hits and not b2.is_check():
        hits.sort(key=lambda s: -VAL[b2.piece_type_at(s)])
        nm = " and ".join(f"the {PN[b2.piece_type_at(s)]} on {chess.square_name(s)}" for s in hits[:2])
        return f"{lead}attacks {nm}" + (" at the same time" if len(hits) > 1 else "")
    # 2. the king can no longer castle, and with the better move it could
    k = _loses_castling(b0, line, us)
    if k and not _loses_castling(b0, best or [], us):
        return f"later {k} is needed, and the king can no longer castle"
    # 3. the move played took a piece that was pinned: the pin is gone
    if recapture:
        for a in b0.pieces(chess.BISHOP, us) | b0.pieces(chess.ROOK, us) | b0.pieces(chess.QUEEN, us):
            if a == mv.from_square or mv.to_square not in b0.attacks(a):
                continue
            x = b0.copy(stack=False)
            x.remove_piece_at(mv.to_square)
            for t in x.attacks(a) - b0.attacks(a):
                if x.color_at(t) == (not us) and x.piece_type_at(t) in (chess.KING, chess.QUEEN) and \
                        VAL[b0.piece_type_at(a)] < 9 and t not in b2.attacks(a):
                    return (f"it takes back, and the pin on the {PN[b0.piece_type_at(mv.to_square)]} "
                            f"by the {PN[b0.piece_type_at(a)]} on {chess.square_name(a)} is gone")
    # 4. the reply takes the last good squares of a piece
    for s in b2.pieces(chess.QUEEN, us) | b2.pieces(chess.ROOK, us) | b2.pieces(chess.BISHOP, us) | b2.pieces(chess.KNIGHT, us):
        n1, n2 = len(safe_squares(b1, s)), len(safe_squares(b2, s))
        if n2 <= 1 and n1 >= 3 and used_in_line(s, line[2:], b2, 6) and not b2.is_check() and s not in (chess.A1, chess.H1, chess.A8, chess.H8):
            return f"{lead}leaves the {PN[b2.piece_type_at(s)]} on {chess.square_name(s)} with {n2 or 'no'} safe square{'s' if n2 != 1 else ''}"
    # 5. a rook that gets in: the 7th rank with something to attack, or an open file
    if b1.piece_type_at(rep.from_square) == chess.ROOK and not b1.is_capture(rep):
        r = chess.square_rank(rep.to_square)
        if r == (6 if not us == chess.WHITE else 1) and _see(b2, rep.to_square, us) <= 0:
            t = [s for s in b2.attacks(rep.to_square) if b2.color_at(s) == us and chess.square_rank(s) == r and b2.piece_type_at(s) != chess.KING]
            return "the rook reaches the 7th rank" + (f" and attacks the {PN[b2.piece_type_at(t[0])]} on {chess.square_name(t[0])}" if t else "")
    return ""


# ------------------------------------------------------- where the two lines lead: the long-term difference
def _walk(b: chess.Board, line: list, n: int = 12) -> list:
    """[(board before, move)] for the legal part of the line, and the final board as last item (board, None)."""
    x, out = b.copy(stack=False), []
    for u in line[:n]:
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            break
        out.append((x.copy(stack=False), m))
        x.push(m)
    while out and (x.is_check() or out[-1][0].is_capture(out[-1][1])) and len(out) > 4:
        x, _ = out.pop()                                # do not judge the middle of an exchange
    return out + [(x, None)]


def _passed(b: chess.Board, s: int) -> bool:
    from .positional import _passed as P
    return P(b, s)


def _track(w: list, sq: int) -> int | None:
    """Where the piece that stands on sq in the first board ends up (None: captured)."""
    for b, m in w[:-1]:
        if m.to_square == sq and m.from_square != sq:
            return None
        if m.from_square == sq:
            sq = m.to_square
    return sq


def long_term(fen: str, line: list, best: list) -> str:
    """The lasting thing the opponent gets in the line after the move played and does not get after the better move.
    One idea with the move that shows it, or ''."""
    if len(line) < 5 or len(best) < 5:
        return ""
    from .positional import SIDE, _outpost
    b0 = chess.Board(fen)
    us, them = b0.turn, not b0.turn
    A, B = _walk(b0, line), _walk(b0, best)
    a, z = A[-1][0], B[-1][0]
    if len(A) < 5 or len(B) < 5:
        return ""

    def num(k: int, w: list) -> str:
        b, m = w[k]
        return f"{b.fullmove_number}{'.' if b.turn else '...'}{b.san(m)} in the line"

    def lands(w: list, test) -> list:
        """Moves of the opponent after which the piece stays where it went until the end, and test() holds there. The end may be
        cut off before an exchange (`_walk`): a piece that is taken there has not settled."""
        out, whole = [], [chess.Move.from_uci(u).to_square for u in (line if w is A else best)[:12]]
        for k, (b, m) in enumerate(w[:-1]):
            if m.to_square in whole[k + 1:] or len(whole) < k + 3:
                continue
            if b.turn == them and b.piece_type_at(m.from_square) != chess.PAWN and _track(w[k + 1:], m.to_square) == m.to_square \
                    and w[-1][0].color_at(m.to_square) == them and test(w[-1][0], m.to_square):
                out.append((k, m.to_square))
        return out
    # a minor piece settles on a square no pawn can attack
    strong = lambda b, s: b.piece_type_at(s) in (chess.KNIGHT, chess.BISHOP) and _outpost(b, s) and _see(b, s, us) <= 0
    here = lands(A, strong)
    if here and not any(s == here[0][1] for _, s in lands(B, strong)):
        k, s = here[0]
        return f"lets {SIDE[them]}'s {PN[a.piece_type_at(s)]} settle on {chess.square_name(s)} ({num(k, A)}), where no pawn can chase it"
    # a new passed pawn for the opponent that is still there at the end
    pas = lambda b, c: {s for s in b.pieces(chess.PAWN, c) if _passed(b, s) and _see(b, s, not c) <= 0}
    start = {chess.square_file(s) for s in pas(b0, them)}
    new = [s for s in pas(a, them) if chess.square_file(s) not in start and
           chess.square_file(s) not in {chess.square_file(x) for x in pas(z, them)}]
    if new:
        s = max(new, key=lambda s: chess.square_rank(s) if them else 7 - chess.square_rank(s))
        return f"gives {SIDE[them]} a passed pawn on the {chess.FILE_NAMES[chess.square_file(s)]}-file"
    # a rook on the 7th rank that stays there
    r7 = 6 if them else 1
    sev = lambda b, s: b.piece_type_at(s) == chess.ROOK and chess.square_rank(s) == r7
    here = lands(A, sev)
    if here and not lands(B, sev) and not any(sev(b0, s) for s in b0.pieces(chess.ROOK, them)):
        return f"lets {SIDE[them]}'s rook reach the 7th rank ({num(here[0][0], A)}) and stay there"
    # the king is dragged out
    if b0.pieces(chess.QUEEN, them) and a.pieces(chess.QUEEN, them):
        rr = lambda b: chess.square_rank(b.king(us)) if us else 7 - chess.square_rank(b.king(us))
        if rr(a) >= rr(b0) + 2 and rr(z) <= rr(b0) + 1:
            return f"lets the king be driven out to {chess.square_name(a.king(us))}"
    # damaged pawns that stay damaged
    f_ = lambda b: [chess.square_file(s) for s in b.pieces(chess.PAWN, us)]
    iso = lambda b: {f for f in f_(b) if f - 1 not in f_(b) and f + 1 not in f_(b)}
    dbl = lambda b: {f for f in f_(b) if f_(b).count(f) > 1}
    for name, fn in (("doubled pawns", dbl), ("an isolated pawn", iso)):
        d = fn(a) - fn(b0) - fn(z)
        # a weak pawn matters when the opponent can get at it: attacked at the end by a piece, on a half-open file
        d = {f for f in d if f not in [chess.square_file(x) for x in a.pieces(chess.PAWN, them)] and any(
            chess.square_file(x) == f and any(a.piece_type_at(y) != chess.PAWN for y in a.attackers(them, x)) for x in a.pieces(chess.PAWN, us))}
        if d and len(f_(a)) >= 3:
            return f"leaves {SIDE[us]} with {name} on the {chess.FILE_NAMES[min(d)]}-file, open to attack"
    return ""


def used_in_line(sq: int, line: list, start: chess.Board, plies: int = 6) -> bool:
    """Does the line (from `start`) do something with the piece on sq: is it taken, or does it have to move?"""
    x = start.copy(stack=False)
    for u in line[:plies]:
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            return False
        if sq in (m.to_square, m.from_square):
            return True
        x.push(m)
    return False


def takes_guard(fen: str, uci: str) -> str:
    """The capture removes a guard: 'takes the knight that guards the bishop on g4', or 'pulls the pawn away from guarding the bishop on
    c5' (the piece that takes back was the guard). Only when what is left behind can then really be won. '' otherwise."""
    b = chess.Board(fen)
    m = chess.Move.from_uci(uci)
    if m not in b.legal_moves or not b.is_capture(m) or b.is_en_passant(m):
        return ""
    us, t, taken = b.turn, m.to_square, b.piece_type_at(m.to_square)
    a = b.copy(stack=False)
    a.push(m)
    prey = [s for s in chess.SquareSet(b.occupied_co[not us]) if s != t and VAL.get(b.piece_type_at(s), 0) >= 3 and b.piece_type_at(s) != chess.KING
            and a.attackers(us, s) - chess.SquareSet([t]) and _see(b, s, us) <= 0]
    back = [r for r in a.legal_moves if r.to_square == t]
    r = min(back, key=lambda r: VAL.get(a.piece_type_at(r.from_square), 99)) if back else None
    for s in sorted(prey, key=lambda s: -VAL[b.piece_type_at(s)]):
        if t in b.attackers(not us, s) and _see(a, s, us) >= 2 and not (r and r.from_square == s):
            return f"takes the {PN[taken]} that guards the {PN[b.piece_type_at(s)]} on {chess.square_name(s)}"
    if r is None:
        return ""
    c = a.copy(stack=False)
    c.push(r)
    for s in sorted(prey, key=lambda s: -VAL[b.piece_type_at(s)]):
        if s != r.from_square and s in b.attacks(r.from_square) and s not in c.attacks(t) and _see(c, s, us) >= 2:
            return f"pulls the {PN[b.piece_type_at(r.from_square)]} away from guarding the {PN[b.piece_type_at(s)]} on {chess.square_name(s)}"
    return ""


def prevents(fen: str, better: str, refutation: list, line: list | None = None) -> str:
    """How the better move takes the sting out of the line that punishes the move played: it keeps a piece away from the square
    it goes to there, or it protects what is taken there. '' when the board does not show it, or when the piece gets there after the
    better move as well (line: the engine's line that starts with it)."""
    b = chess.Board(fen)
    us, m = b.turn, chess.Move.from_uci(better)
    if m not in b.legal_moves or len(refutation) < 2:
        return ""
    a = b.copy(stack=False)
    a.push(m)
    x = b.copy(stack=False)
    for k, u in enumerate(refutation[:6]):
        r = chess.Move.from_uci(u)
        if r not in x.legal_moves:
            break
        if k % 2:
            t, pt = r.to_square, x.piece_type_at(r.from_square)
            here = b.piece_at(r.from_square) == x.piece_at(r.from_square)      # the piece stands there already
            pawn = b.piece_type_at(m.from_square) == chess.PAWN
            if here and pawn and pt not in (chess.PAWN, chess.KING) and t in a.attacks(m.to_square) and not x.is_capture(r) \
                    and not any(b.piece_type_at(q) == chess.PAWN for q in b.attackers(us, t)):
                if any(v[2:4] == chess.square_name(t) for v in (line or [])[1::2]):
                    continue
                return f"keeps the {chess.piece_name(pt)} out of {chess.square_name(t)}"
            if here and x.is_capture(r) and b.piece_at(t) == x.piece_at(t) and a.piece_at(t) == b.piece_at(t) and b.piece_at(t) is not None \
                    and t in a.attacks(m.to_square) and t not in b.attacks(m.from_square) and len(b.attackers(us, t)) <= len(b.attackers(not us, t)):
                return f"protects the {chess.piece_name(b.piece_type_at(t))} on {chess.square_name(t)}"
        x.push(r)
    return ""
