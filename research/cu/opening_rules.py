"""The opening, move by move: how often masters played the move here, the usual alternative, and the golden rules
(fight for the centre, develop, don't move a piece twice, don't bring the queen out early, castle, don't waste
time on wing pawns). Good moves are confirmed, not only bad ones flagged.
"""
from __future__ import annotations

import re

import chess

from .tactic_words import see_move

from . import book

CENTRE = {chess.D4, chess.E4, chess.D5, chess.E5}
MINOR_HOME = {chess.WHITE: {chess.B1, chess.G1, chess.C1, chess.F1}, chess.BLACK: {chess.B8, chess.G8, chess.C8, chess.F8}}
PN = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
      chess.KING: "king"}


def _developed(b: chess.Board, c: bool) -> int:
    return sum(1 for sq in MINOR_HOME[c] if not (b.piece_at(sq) and b.piece_at(sq).color == c and
                                                b.piece_at(sq).piece_type in (chess.KNIGHT, chess.BISHOP)))


def rules(b: chess.Board, m: chess.Move, moved_before: set) -> tuple[list, list]:
    """(good, bad) golden-rule notes for move m in position b."""
    c = b.turn
    pt = b.piece_type_at(m.from_square)
    a = b.copy(stack=False)
    a.push(m)
    good, bad = [], []
    if b.is_castling(m):
        good.append("castles: the king is safe and a rook comes to the centre")
        return good, bad
    if pt == chess.PAWN:
        f = chess.square_file(m.to_square)
        if m.to_square in CENTRE or (f in (2, 5) and chess.square_rank(m.to_square) in (3, 4)):
            good.append("fights for the centre")
        elif f in (0, 7) or (f in (1, 6) and not any(a.piece_at(s) and a.piece_at(s).piece_type == chess.BISHOP
                                                    and a.piece_at(s).color == c for s in ((chess.B2, chess.G2) if c else (chess.B7, chess.G7)))
                                and chess.square_rank(m.to_square) not in ((2,) if c else (5,))):
            if _developed(b, c) < 3 and not b.is_capture(m):
                bad.append("a wing pawn move while pieces are still at home: it does not help development")
        rk = chess.square_rank(m.to_square)
        if (rk >= 4 if c else rk <= 3) and m.to_square not in CENTRE and f in (2, 3, 4, 5):
            good.append("gains space")
    elif pt in (chess.KNIGHT, chess.BISHOP):
        if m.from_square in MINOR_HOME[c]:
            good.append(f"develops the {PN[pt]}")
            if any(t in CENTRE for t in a.attacks(m.to_square)):
                good[-1] += " towards the centre"
        elif m.from_square in moved_before and not b.is_capture(m) and not b.is_attacked_by(not c, m.from_square) \
                and _developed(b, c) < 4 and b.fullmove_number <= 10 and not any(a.piece_type_at(t) == chess.QUEEN and a.color_at(t) != c
                                                     for t in a.attacks(m.to_square)):
            bad.append(f"moves the {PN[pt]} again while other pieces are still at home")
    elif pt == chess.QUEEN:
        if m.from_square in moved_before and not b.is_capture(m) and _developed(b, c) < 3:
            bad.append("moves the queen again while minor pieces are still at home: it loses time")
        elif b.fullmove_number <= 6 and not b.is_capture(m) and _developed(b, c) < 2:
            bad.append("brings the queen out early: it can be chased with tempo by the enemy pieces")
    elif pt == chess.KING and not b.is_check() and b.has_castling_rights(c):
        bad.append("moves the king and gives up castling")
    return good, bad


def annotate(plies: list, stop: int) -> dict:
    """Add p['opening'] = {games, share, main, main_games, good, bad, text} to the first plies (as long as the master book goes).
    stop: the ply where the middlegame begins; the golden rules count until there.
    Returns a summary per side: {white: {...}, black: {...}}."""
    moved = {chess.WHITE: set(), chess.BLACK: set()}
    summ = {"white": dict(good=[], bad=[], castled=None), "black": dict(good=[], bad=[], castled=None)}
    for i, q in enumerate(plies[:max(stop, 30)]):
        b = chess.Board(q["fen"])
        c = b.turn
        m = chess.Move.from_uci(q["uci"])
        mm = book.master_moves(b)
        tot = sum(x["games"] for x in mm) or 0
        mine = next((x for x in mm if x["uci"] == q["uci"]), None)
        main = mm[0] if mm else None
        good, bad = rules(b, m, moved[c]) if i < stop else ([], [])
        moved[c].add(m.to_square)
        moved[c].discard(m.from_square)
        if m.from_square in moved[c]:
            pass
        side = "white" if c == chess.WHITE else "black"
        if b.is_castling(m) and i < stop + 6 and summ[side]["castled"] is None:
            summ[side]["castled"] = f"{q['num']}{q['san']}"
        summ[side]["good"] += [(f"{q['num']}{q['san']}", x) for x in good]
        summ[side]["bad"] += [(f"{q['num']}{q['san']}", x) for x in bad]
        parts = []
        if bad and (q.get("cls") == "best" or (b.is_capture(m) and see_move(b, m) > 0) or b.gives_check(m)):
            summ[side]["bad"] = summ[side]["bad"][:len(summ[side]["bad"]) - len(bad)]
            bad = []                                   # the move has a concrete point that beats the rule of thumb
        if mine and (mine["games"] >= 100 or (mine["games"] >= 10 and tot and mine["games"] >= 0.2 * tot)) and bad:
            summ[side]["bad"] = summ[side]["bad"][:len(summ[side]["bad"]) - len(bad)]
            bad = []                                   # a well-known move: the rule of thumb does not apply here
        if tot >= 20:
            capped = bool(main and main["games"] >= 65535)   # counts are capped in the book: shares mean nothing then
            if mine:
                sh = 100 * mine["games"] / tot
                if capped and mine["games"] >= 65535:
                    parts.append("a main line, played in tens of thousands of games by players rated 2200+")
                elif main and main["uci"] == q["uci"]:
                    parts.append(f"the most played move here ({mine['games']} games by players rated 2200+, {sh:.0f}%)")
                elif capped:
                    parts.append(f"a less common choice ({mine['games']} games by players rated 2200+); {main['san']} is played far more")
                elif sh >= 10:
                    parts.append(f"a common choice ({mine['games']} games by players rated 2200+, {sh:.0f}%); the most played move is {main['san']}")
                else:
                    parts.append(f"a rare choice ({mine['games']} games by players rated 2200+, {f'{sh:.0f}%' if sh >= 1 else 'under 1%'}); strong players mostly play {main['san']}")
            elif main:
                parts.append(f"not played by strong players here; the usual move is {main['san']}")
        q["opening"] = dict(games=mine["games"] if mine else 0, total=tot, main=main["san"] if main else None,
                            main_games=main["games"] if main else 0, good=good, bad=bad,
                            text="; ".join(bad + [x for x in parts if not re.match(r"a main line|the most played move here|a common choice", x)]), plain="; ".join(good + bad + parts))
    for side in ("white", "black"):
        last = [q for q in plies[:stop] if q["color"] == side[0]]
        if last:
            b = chess.Board(last[-1]["fen"])
            b.push(chess.Move.from_uci(last[-1]["uci"]))
            cc_ = chess.WHITE if side == "white" else chess.BLACK
            summ[side]["developed"] = _developed(b, cc_)
            summ[side]["move"] = b.fullmove_number if side == "white" else b.fullmove_number - 1
            summ[side]["traded"] = max(0, 4 - len(b.pieces(chess.KNIGHT, cc_)) - len(b.pieces(chess.BISHOP, cc_)))
    return summ


def summary_text(summ: dict) -> list:
    """One sentence per side about the opening: development, castling, the centre and the golden rules that were broken."""
    out = []
    for side in ("white", "black"):
        s = summ[side]
        if "developed" not in s:
            continue
        traded = s.get("traded", 0)
        left, dv = 4 - traded, s["developed"] - traded
        t = (f"{side.capitalize()} had " + ("traded all minor pieces" if left == 0 else f"all {left} remaining minor pieces out" if dv >= left and traded else "all minor pieces out" if dv >= left
                                            else f"{max(0, dv) or 'none'} of {f'the {left} remaining' if traded else 'the 4'} minor pieces out")
             + (f" and castled with {s['castled']}" if s["castled"] else " and had not castled"))
        centre = [mv for mv, why in s["good"] if "centre" in why and "fights" in why]
        if centre:
            t += f"; the fight for the centre: {', '.join(centre[:3])}"
        if s["bad"]:
            t += "; broke a golden rule with " + ", ".join(f"{mv} ({why.split(':')[0]})" for mv, why in s["bad"][:3])
        out.append(t + ".")
    if out:
        out[0] = f"When the opening ended (move {max(summ[x].get('move', 0) for x in summ)}), " + out[0]
    return out
