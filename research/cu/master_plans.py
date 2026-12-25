"""The plans of both sides as masters carried them out from the position this game reached after the opening.

The numbers come from knowledge/openings/master_plans.json.gz (scripts/build_master_plans.py). Nothing here is an engine's
opinion: it is what the players did, and how they scored when they did it. Each side gets, as far as the games say it: where it
plays, its pawn break, the journeys of its pieces, what they aim at, which pieces work together and the structure it gives the
other side.
"""
from __future__ import annotations

import gzip
import json
import os

import chess

from .plan_keys import exact_key, skeleton_key

FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "knowledge", "openings", "master_plans.json.gz")
_DATA = None
SIDE = {True: "White", False: "Black"}
PIECE = {"N": "knight", "B": "bishop", "R": "rook", "Q": "queen", "K": "king"}
ZONE = {"q": "on the queenside", "k": "on the kingside", "c": "in the centre"}


def data() -> dict:
    global _DATA
    if _DATA is None:
        _DATA = json.loads(gzip.decompress(open(FILE, "rb").read())) if os.path.exists(FILE) else {}
    return _DATA


def lookup(boards: list, left_theory: int) -> tuple | None:
    """(half-move, row, exact) for the position of this game that says most: the exact one nearest the end of the opening, else
    one with the same pawns."""
    near = min(max(left_theory + (left_theory % 2), 12), 24)
    order = sorted((a for a in range(10, 29, 2) if a < len(boards)), key=lambda a: (abs(a - near), -a))
    for key, exact in ((exact_key, True), (skeleton_key, False)):
        for a in order:
            row = data().get(key(boards[a]))
            if row and (exact or abs(a - near) <= 6):
                return a, row, exact
    return None


def _break(b: chess.Board, c: bool, to: int) -> int | None:
    """The square the pawn comes from, if a pawn of this side can get to `to` and there touches an enemy pawn: a real break."""
    if b.piece_at(to):
        return None
    step = -8 if c else 8
    frm = None
    for k in (1, 2, 3):
        s = to + step * k
        if not 0 <= s < 64:
            break
        p = b.piece_at(s)
        if p:
            frm = s if p.piece_type == chess.PAWN and p.color == c else None
            break
    if frm is None:
        return None
    rank = chess.square_rank(to) + (1 if c else -1)
    for f in (chess.square_file(to) - 1, chess.square_file(to) + 1):
        if 0 <= f < 8 and 0 <= rank < 8:
            p = b.piece_at(chess.square(f, rank))
            if p and p.piece_type == chess.PAWN and p.color != c:
                return frm
    return None


def _and(l: list) -> str:
    return l[0] if len(l) == 1 else ", ".join(l[:-1]) + " and " + l[-1]


def _side(b: chess.Board, c: bool, feats: list, base: int) -> list:
    """[{k, t, arrows}] for one side; feats = [[feature, % of games, score when played]]."""
    rows, sq = [], chess.parse_square
    mine = [(f.split(":", 1), share, score) for f, share, score in feats]
    pick = lambda kind: [(v, s, sc) for (k, v), s, sc in mine if k == kind]
    zones, pawns, moves = pick("z"), pick("p"), pick("m")
    breaks, plain = [], []
    for v, share, score in pawns:
        frm = _break(b, c, sq(v))
        if frm is not None:
            breaks.append((frm, sq(v), share, score))
        else:
            step = -8 if c else 8
            for k in (1, 2):
                s = sq(v) + step * k
                if 0 <= s < 64 and b.piece_at(s) == chess.Piece(chess.PAWN, c):
                    plain.append((s, sq(v), share, score))
                    break
    where = max(zones, key=lambda z: z[1])[0] if zones else None
    if not where:
        files = [chess.square_file(t) for _, t, *_ in breaks + plain]
        if files:
            m = sum(files) / len(files)
            where = "q" if m < 2.5 else "k" if m > 4.5 else "c"
    if where:
        rows.append(dict(k="Where", t=f"{SIDE[c]} mostly plays {ZONE[where]}.", arrows=[]))
    if breaks:
        frm, to, share, score = max(breaks, key=lambda x: (x[2] + 2 * max(0, x[3] - base)))
        t = f"The pawn break is {chess.square_name(frm)}-{chess.square_name(to)} (in {share}% of the games"
        t += f"; {SIDE[c]} scored {score}% when it came)." if score - base >= 4 else ")."
        rows.append(dict(k="Break", t=t, arrows=[[chess.square_name(frm), chess.square_name(to)]]))
    if plain:
        top = sorted(plain, key=lambda x: -x[2])[:2]
        rows.append(dict(k="Pawns", t="Usual pawn moves: " + _and([f"{chess.square_name(t)} ({s}%)" for _, t, s, _ in top]) + ".",
                         arrows=[[chess.square_name(f), chess.square_name(t)] for f, t, *_ in top if not b.piece_at(t)]))
    castle = [(v, share) for v, share, _ in pick("c") if b.has_castling_rights(c) and share >= 25]
    if castle:
        v, share = max(castle, key=lambda x: x[1])
        k = chess.square_name(b.king(c))
        rows.append(dict(k="King", t=f"They usually castle {'short' if v == 'O-O' else 'long'} ({share}%).", arrows=[[k, ('g' if v == 'O-O' else 'c') + k[1]]]))
    went, used = [], set()
    hops = {"h1f1", "a1d1", "h8f8", "a8d8"} if b.has_castling_rights(c) else set()      # the rook's part of castling is no journey
    for v, share, score in sorted(moves, key=lambda x: -x[1]):
        frm, to = v[1:].split(">")
        p = b.piece_at(sq(frm))
        if p and p.color == c and p.symbol().upper() == v[0] and frm not in used and frm + to not in hops and len(went) < 3:
            used.add(frm)
            went.append((v[0], frm, to, share))
    if went:
        home = {"h1": "f1", "a1": "d1", "h8": "f8", "a8": "d8"} if b.has_castling_rights(c) else {}      # a rook goes on from where castling put it
        rows.append(dict(k="Pieces", t="The pieces usually go: " + _and([f"a rook to {t} ({s}%)" if p == "R" and f in home else f"{PIECE[p]} {f} to {t} ({s}%)" for p, f, t, s in went]) + ".",
                         arrows=[[home.get(f, f) if p == "R" else f, t] for p, f, t, _ in went]))
    team = []
    for v, share, _ in pick("f")[:1]:
        team.append(f"rooks (or rook and queen) doubled on the {v}-file ({share}%)")
    for v, share, _ in pick("d")[:1]:
        team.append(f"queen and bishop lined up from {v[:2]} towards {v[2:]} ({share}%)")
    if team:
        rows.append(dict(k="Together", t="They work together like this: " + _and(team) + ".", arrows=[]))
    aim = [(v, s) for v, s, _ in pick("t") if (p := b.piece_at(sq(v))) is None or (p.color != c and p.piece_type == chess.PAWN)]
    if aim:
        rows.append(dict(k="Target", t="What they attack: " + _and([f"the pawn on {v} ({s}%)" for v, s in aim[:2]]) + ".", arrows=[], marks=[v for v, _ in aim[:2]]))
    st = []
    for v, share, score in pick("s"):
        kind, f = v.split("-")
        foe = SIDE[not c]
        now = [s for s in b.pieces(chess.PAWN, not c) if chess.FILE_NAMES[chess.square_file(s)] == f]
        files = {chess.square_file(s) for s in b.pieces(chess.PAWN, not c)}
        i = chess.FILE_NAMES.index(f)
        already = len(now) >= 2 if kind == "dbl" else bool(now) and i - 1 not in files and i + 1 not in files
        if not already and share >= 25 and len(st) < 2:
            st.append(f"{'doubled pawns on the ' + f + '-file' if kind == 'dbl' else 'an isolated ' + f + '-pawn'} for {foe} ({share}%)")
    if st:
        rows.append(dict(k="Structure", t="The structure they aim for: " + _and(st) + ".", arrows=[]))
    trade = [(v, s, sc) for v, s, sc in pick("x") if sc - base >= 4]
    if trade:
        v, s, sc = max(trade, key=lambda x: x[2])
        rows.append(dict(k="Trade", t=f"Giving up the {PIECE[v]} often went well: {SIDE[c]} scored {sc}% in those games ({base}% overall).", arrows=[]))
    return rows


def build(plies: list, left_theory: int) -> dict | None:
    """For the review: {ply, games, exact, score (White, %), white: rows, black: rows} or None."""
    if not plies or not data():
        return None
    boards = [chess.Board(q["fen"]) for q in plies]
    hit = lookup(boards, left_theory)
    if not hit:
        return None
    a, (n, score, white, black), exact = hit
    out = dict(ply=a, games=n, exact=exact, score=score, white=_side(boards[a], True, white, score),
               black=_side(boards[a], False, black, 100 - score))
    return out if out["white"] or out["black"] else None
