"""What an engine line accomplishes, in words: the "why" behind the best move.

    effect(fen, pv, who) -> list of short facts about what the line changes for side `who`
    why_best(board, lines) -> one or two sentences: what the best move does and what the alternative misses

The line is read to its last quiet point (no capture pending, no check), and the position there is compared with the
start: material, which pieces were traded and what kind of ending it leaves, passed pawns, new enemy pawn weaknesses,
king safety, rooks on open files / the 7th rank, pieces on outposts, and activity (number of moves).
"""
from __future__ import annotations

import chess

from . import endgame_ideas as EG
from . import structures as ST

V = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
PN = {chess.PAWN: "pawns", chess.KNIGHT: "knights", chess.BISHOP: "bishops", chess.ROOK: "rooks", chess.QUEEN: "queens"}
PN1 = {chess.KNIGHT: "a knight", chess.BISHOP: "a bishop", chess.ROOK: "a rook", chess.QUEEN: "the queen", chess.PAWN: "a pawn"}


def _quiet_end(fen: str, pv: list[str], plies: int = 10) -> tuple[chess.Board, list[chess.Move]]:
    b = chess.Board(fen)
    ms = []
    t = b.copy()
    for u in pv[:plies]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in t.legal_moves:
            break
        ms.append(m)
        t.push(m)
    end = 0
    for i, m in enumerate(ms):
        cap = b.is_capture(m)
        b.push(m)
        if b.is_checkmate():
            end = i + 1
            break
        nxt = ms[i + 1] if i + 1 < len(ms) else None
        if nxt is None:
            recapture = cap and i > 0 and ms[i - 1].to_square == m.to_square
            if (not cap or recapture) and not b.is_check():
                end = i + 1
        elif not b.is_check() and not b.is_capture(nxt):
            end = i + 1
    x = chess.Board(fen)
    for m in ms[:end]:
        x.push(m)
    return x, ms[:end]


def _mobility(b: chess.Board, col: chess.Color) -> int:
    x = b.copy(stack=False)
    x.turn = col
    x.ep_square = None
    return sum(1 for m in x.pseudo_legal_moves if x.piece_type_at(m.from_square) != chess.PAWN)


def _sq(p):
    if isinstance(p, dict):
        p = p.get("square")
    return p if isinstance(p, int) else chess.parse_square(p)


def _passed(b, col):
    return {_sq(p) for p in ST.analyse(b)["features"][col]["passed"]}


def _weak(b, col):
    w = ST.analyse(b)["features"][col]["weak"]
    return {(k, _sq(p)) for k, lst in w.items() for p in lst}


def _shelter(b, col):
    k = b.king(col)
    if k is None:
        return 0
    d = 1 if col == chess.WHITE else -1
    f, r = chess.square_file(k), chess.square_rank(k)
    return sum(1 for ff in (f - 1, f, f + 1) for rr in (r + d, r + 2 * d)
               if 0 <= ff <= 7 and 0 <= rr <= 7 and b.piece_at(chess.square(ff, rr)) == chess.Piece(chess.PAWN, col))


def effect(fen: str, pv: list[str], who: chess.Color, cp_end: float | None = None, base_fen: str | None = None) -> list[str]:
    """Facts about what the line does for `who`. cp_end: evaluation for `who` at the end (centipawns), if known.
    base_fen: count material from this earlier position (the one before the opponent's capture that this line
    answers), so taking back a piece is not called winning material."""
    b0 = chess.Board(fen)
    bm = chess.Board(base_fen) if base_fen else b0
    b1, ms = _quiet_end(fen, pv)
    if not ms:
        return []
    them = not who
    out = []
    if b1.is_checkmate():
        return ["it mates"] if b1.turn == them else ["mate cannot be stopped any more; this move makes it take longest"]
    # material
    d = sum(V[pt] * ((len(b1.pieces(pt, who)) - len(b1.pieces(pt, them))) - (len(bm.pieces(pt, who)) - len(bm.pieces(pt, them))))
            for pt in V)
    if d > 0:
        out.append("it wins " + {1: "a pawn", 2: "two pawns", 3: "a piece", 4: "a piece and a pawn", 5: "a rook"}.get(
            d, "the queen" if d >= 9 else "decisive material"))
    # trades
    traded = [pt for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)
              if len(b1.pieces(pt, who)) < len(b0.pieces(pt, who)) and len(b1.pieces(pt, them)) < len(b0.pieces(pt, them))]
    minors = (chess.KNIGHT, chess.BISHOP)
    if not any(pt in traded for pt in minors):
        lost_me = [pt for pt in minors if len(b1.pieces(pt, who)) < len(b0.pieces(pt, who))]
        lost_them = [pt for pt in minors if len(b1.pieces(pt, them)) < len(b0.pieces(pt, them))]
        if lost_me and lost_them:
            out.append(f"it trades {PN1[lost_me[0]]} for {PN1[lost_them[0]]}")
    if traded:
        out.append("it trades " + " and ".join(PN[pt] for pt in traded))
    k0, k1 = EG.kind(b0), EG.kind(b1)
    pieces_before = sum(len(b0.pieces(pt, c)) for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN) for c in (True, False))
    pieces_after = sum(len(b1.pieces(pt, c)) for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN) for c in (True, False))
    if traded and pieces_after <= 4 and (k1 != k0 or pieces_after < pieces_before):
        verdict = ""
        if cp_end is not None:
            verdict = (" that is winning" if cp_end >= 250 else " that is clearly better" if cp_end >= 100 else
                       " that holds" if cp_end > -100 else " that is difficult" if cp_end > -250 else " that is lost")
            verdict += f" ({cp_end / 100:+.1f})"
        names = {"pawn ending": "a king-and-pawn ending", "rook ending": "a rook ending", "queen ending": "a queen ending",
                 "opposite-coloured bishops": "an opposite-coloured bishop ending",
                 "same-coloured bishops": "a bishop ending", "minor-piece ending": "a minor-piece ending"}
        if k1 in names:
            out.append(f"it goes into {names[k1]}{verdict}")
    # passed pawns
    p0, p1 = _passed(b0, who), _passed(b1, who)
    f0 = {chess.square_file(p) for p in p0}
    new = sorted(p for p in p1 if chess.square_file(p) not in f0)
    if new:
        out.append("it creates a passed pawn on the " + ", ".join(chess.FILE_NAMES[chess.square_file(p)] for p in new)
                   + "-file")
    else:
        far = {chess.square_file(p): p for p in p1}
        adv = [p for p in p0 if chess.square_file(p) in far and far[chess.square_file(p)] != p]
        if adv:
            out.append(f"it pushes the passed pawn to {chess.square_name(far[chess.square_file(adv[0])])}")
    # enemy weaknesses
    w0, w1 = _weak(b0, them), _weak(b1, them)
    nw = sorted(w1 - w0, key=lambda x: x[0]) if pieces_after > 4 else []
    if nw:
        by = {}
        for k, p in nw:
            by.setdefault(p, set()).add(k)
        p, ks = sorted(by.items(), key=lambda x: -len(x[1]))[0]
        k = " ".join(sorted(ks, key=["doubled", "isolated", "backward"].index))
        out.append(f"it leaves the opponent {'an' if k[0] in 'aeiou' else 'a'} {k} pawn on {chess.square_name(p)}")
    ow = _weak(b1, who) - _weak(b0, who)
    # king safety
    s0, s1 = _shelter(b0, them), _shelter(b1, them)
    if s1 < s0 and b1.pieces(chess.QUEEN, who):
        out.append("it strips pawns from in front of the enemy king")
    if (b0.has_castling_rights(them) and not b1.has_castling_rights(them) and not
            any(b0.is_castling(m) for m in ms if b0.color_at(m.from_square) == them)):
        out.append("the enemy king can no longer castle")
    # rooks and outposts
    for sq in b1.pieces(chess.ROOK, who):
        f = chess.square_file(sq)
        if sq not in b0.pieces(chess.ROOK, who):
            if not any(b1.piece_type_at(chess.square(f, r)) == chess.PAWN for r in range(8)):
                out.append(f"the rook takes the open {chess.FILE_NAMES[f]}-file")
            elif chess.square_rank(sq) == (6 if who == chess.WHITE else 1):
                out.append("the rook reaches the 7th rank")
            break
    outp = {_sq(x) for x in ST.analyse(b1)["features"][who]["outposts"]}
    for sq in b1.pieces(chess.KNIGHT, who):
        if sq in outp and sq not in b0.pieces(chess.KNIGHT, who):
            out.append(f"the knight lands on the outpost {chess.square_name(sq)}")
    # activity
    m0 = _mobility(b0, who) - _mobility(b0, them)
    m1 = _mobility(b1, who) - _mobility(b1, them)
    if m1 - m0 >= 8:
        out.append("its pieces become clearly more active than the opponent's")
    elif m1 - m0 <= -8 and not out:
        out.append("it gives up some activity for safety")
    if ow and not d > 0 and pieces_after > 4:
        k, p = sorted(ow)[0]
        out.append(f"(at the cost of {'an' if k[0] in 'aeiou' else 'a'} {k} pawn on {chess.square_name(p)})")
    return out


def negate(fact: str, alt: str) -> str:
    """'it trades rooks' -> 'Re3 keeps the rooks on'."""
    import re
    m = re.match(r"it trades (.+)", fact)
    if m:
        return f"{alt} keeps the {m.group(1)} on"
    m = re.match(r"it goes into (.+?)( that .*)?$", fact)
    if m:
        return f"{alt} does not go into {m.group(1)}"
    m = re.match(r"it wins (.+)", fact)
    if m:
        return f"{alt} does not win {m.group(1)}"
    if fact.startswith("it creates a passed pawn"):
        return f"{alt} does not create that passed pawn"
    if fact.startswith("it pushes the passed pawn"):
        return f"{alt} does not push the passed pawn as far"
    m = re.match(r"the rook takes the open (.+)", fact)
    if m:
        return f"with {alt} the rook does not get the open {m.group(1)}"
    if fact.startswith("it leaves the opponent"):
        return f"{alt} does not create that weakness"
    if fact == "it mates":
        return f"{alt} does not mate"
    return f"{alt} misses this ({fact})"


def why_best(b: chess.Board, lines: list, played: str | None = None, played_line=None,
             base_fen: str | None = None) -> str | None:
    """Why the engine prefers its move: what its line accomplishes, and, if useful, what the next best line or the
    move played does not. `lines` are the engine lines from this position (side to move's view, best first)."""
    if not lines or not lines[0].pv:
        return None
    us = b.turn
    best = lines[0]
    cp_best = best.cp if best.mate is None else (10000 if best.mate > 0 else -10000)
    eb = effect(b.fen(), best.pv, us, cp_best, base_fen)
    if not eb:
        return None
    san = b.san(chess.Move.from_uci(best.pv[0]))
    _, qm = _quiet_end(b.fen(), best.pv)
    seq = b.variation_san(qm[:10]) if len(qm) > 1 else ""
    txt = f"Why {san}" + (f" ({seq})" if seq else "") + ": " + "; ".join(eb) + "."
    if played and played != best.pv[0] and played_line is not None:
        cp_p = played_line.cp if played_line.mate is None else (10000 if played_line.mate > 0 else -10000)
        ep = effect(b.fen(), [played] + list(played_line.pv), us, -cp_p, base_fen)
        ep = [x for x in ep if x not in eb or "ending" in x]
        if ep:
            txt += f" The move played, {b.san(chess.Move.from_uci(played))}: " + "; ".join(ep) + "."
    # contrast with the alternative (the move played, or the next best line)
    alt = None
    if played and played != best.pv[0] and played_line is not None:
        alt = (b.san(chess.Move.from_uci(played)), played_line, True)
    elif len(lines) > 1 and lines[1].pv:
        alt = (b.san(chess.Move.from_uci(lines[1].pv[0])), lines[1], False)
    if alt:
        a_san, a_line, is_played = alt
        cp_alt = a_line.cp if a_line.mate is None else (10000 if a_line.mate > 0 else -10000)
        if is_played:
            cp_alt = -cp_alt                               # the played line is from the opponent's view
        ea = effect(b.fen(), ([played] + list(a_line.pv)) if is_played else a_line.pv, us, cp_alt, base_fen)
        missing = [x for x in eb if x not in ea and not x.startswith("(")]
        non_mat = [x for x in missing if not x.startswith("it wins")]
        if missing and cp_best - cp_alt >= 30 and not (is_played and "ending" in txt.split("The move played")[-1]):
            txt += " " + negate((non_mat or missing)[0], a_san) + (
                f" ({cp_alt / 100:+.1f} instead of {cp_best / 100:+.1f})." if abs(cp_alt) < 5000 and abs(cp_best) < 5000 else ".")
    return txt
