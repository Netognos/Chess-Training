"""How a side carries out its plan, move by move, taken from one line of best play: so the moves fit together, and the order is right.

`route` picks the moves of one side out of the line, joins two moves of the same piece, leaves out what is only an answer (taking
back, stepping out of check) and gives each move the reason that the board shows at that moment."""
from __future__ import annotations

import re

import chess

from .basics import PN, fl, rk as _rk, sn
from . import square_map as SM
from .line_effect import _threat_after
from .plan_windows import _reason
from .positional import _passed
from .tactic_words import parried_threat, see_move

P, N, B, R, Q, K = chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING
VAL = {P: 1, N: 3, B: 3, R: 5, Q: 9, K: 0}


def _capture(x: chess.Board, m: chess.Move, rep: chess.Move | None = None) -> str:
    """'wins the pawn on a6', 'trades the bishop for the knight on f6', 'takes on d5'."""
    if x.is_en_passant(m):
        return "takes the pawn in passing"
    a, z, s = x.piece_type_at(m.from_square), x.piece_type_at(m.to_square), sn(m.to_square)
    y = x.copy(stack=False)
    y.push(m)
    back = any(y.is_legal(chess.Move(q, m.to_square)) or y.is_legal(chess.Move(q, m.to_square, Q)) for q in y.attackers(y.turn, m.to_square))
    if not back:
        return f"wins the {PN[z]} on {s}"
    if rep and rep.to_square != m.to_square and VAL[a] >= VAL[z] and not y.is_check() and not y.is_capture(rep):      # it could be taken back, but best play does not
        return f"wins the {PN[z]} on {s}"
    if VAL[z] == VAL[a]:
        return f"trades {PN[a]}s" if a == z else f"trades the {PN[a]} for the {PN[z]} on {s}"
    return f"wins the {PN[z]} on {s} for the {PN[a]}" if VAL[z] > VAL[a] else f"gives the {PN[a]} for the {PN[z]} on {s}"


def enables(x: chess.Board, m: chess.Move, nxt: chess.Move | None) -> str:
    """What the next move of the same side has to do with this one: it makes room, opens the line, or covers the square."""
    if nxt is None:
        return ""
    c, y = x.turn, x.copy(stack=False)
    y.push(m)
    a, t = nxt.from_square, nxt.to_square
    if m.to_square == a or x.piece_at(a) is None:
        return ""
    name = f"the {PN[x.piece_type_at(a)]}"
    if m.from_square == t:
        return f"makes room for {name} on {sn(t)}"
    if m.from_square in chess.SquareSet.between(a, t):
        return f"opens the way for {name} to {sn(t)}"
    if t in y.attacks(m.to_square) and t not in x.attacks(m.from_square) and y.attackers(not c, t):
        return f"covers {sn(t)}, so that {name} can go there"
    return ""


def guards(x: chess.Board, m: chess.Move) -> str:
    """Which own man that was attacked is safe now."""
    c, y = x.turn, x.copy(stack=False)
    y.push(m)
    if m.from_square != m.to_square and x.attackers(not c, m.from_square) and x.piece_type_at(m.from_square) not in (P, K):
        low = min(VAL[x.piece_type_at(q)] or 99 for q in x.attackers(not c, m.from_square))
        if low < VAL[x.piece_type_at(m.from_square)] or not x.attackers(c, m.from_square):
            return f"brings the {PN[x.piece_type_at(m.from_square)]} to safety"
    if x.piece_type_at(m.from_square) == P and x.attackers(not c, m.from_square) and not x.attackers(c, m.from_square) and (not y.attackers(not c, m.to_square) or y.attackers(c, m.to_square)):
        return "takes the attacked pawn out of danger"
    for s in sorted(chess.SquareSet(x.occupied_co[c]), key=lambda q: -VAL[x.piece_type_at(q)]):
        if s == m.from_square or x.piece_type_at(s) == K or not x.attackers(not c, s) or x.attackers(c, s):
            continue
        if y.attackers(c, s):
            return f"protects the {PN[x.piece_type_at(s)]} on {sn(s)}"
        if not y.attackers(not c, s):
            return f"blocks the attack on the {PN[x.piece_type_at(s)]} on {sn(s)}"
    return ""


def _why(x: chess.Board, m: chess.Move, nxt: chess.Move | None, last: chess.Move | None, rep: chess.Move | None = None) -> tuple:
    """(reason, weight). weight 0: only an answer, not a step of a plan. '' with weight 1: a good move without a reason to name."""
    c, pt = x.turn, x.piece_type_at(m.from_square)
    if x.is_check() or last and x.is_capture(m) and last.to_square == m.to_square:
        return "", 0
    if x.is_capture(m):
        return _capture(x, m, rep), 6
    if x.is_castling(m):
        return "brings the king to safety and the rook into play", 5
    if m.promotion:
        return "makes a new queen", 9
    y = x.copy(stack=False)
    y.push(m)
    t = _threat_after(x, m)
    if t:
        return t.replace("it ", "", 1), 6
    p = parried_threat(x, m)
    if p:
        return p.replace("it ", "", 1), 5
    if pt == P and _passed(x, m.from_square):
        return f"pushes the passed pawn: {8 - _rk(m.to_square, c)} more step{'s' if 8 - _rk(m.to_square, c) != 1 else ''}", 6
    r, w = _reason(x, m.from_square, m.to_square, c)
    if pt == R and "-file" in r:                                   # a rook on its file: that is the plan, whatever else it does
        return r, max(w, 4.6)
    e, g = enables(x, m, nxt), guards(x, m)
    if w >= 5:
        return r, w
    if g:
        return g, 4.5
    if e:
        return e, 4.4
    if w:
        return r, w
    if pt == P and _rk(m.to_square, c) >= 4 and not x.pieces(P, not c) & chess.SquareSet(chess.BB_FILES[fl(m.to_square)]) & chess.SquareSet([m.to_square]):
        g_ = "in the centre" if fl(m.to_square) in (3, 4) else "on the queenside" if fl(m.to_square) < 3 else "on the kingside"
        return f"gains space {g_}", 3
    if pt == P:
        z = m.to_square + (8 if c else -8)
        s = [q for q in y.attacks(m.to_square) if y.color_at(q) != (not c) and 2 <= fl(q) <= 5]
        if x.pieces(Q, not c) and chess.square_distance(m.from_square, x.king(c)) == 1 and fl(m.from_square) in (6, 7, 0, 1):
            return "gives the king air, so that there is no mate on the back rank", 2
        return (f"takes the square{'s' if len(s) > 1 else ''} {' and '.join(sn(q) for q in s)} away from the enemy pieces", 2) if s and _rk(m.to_square, c) >= 3 else ("", 1)
    if pt != K:
        for k, tx in SM.why(x, m.from_square, m.to_square, lasting=False):
            if "squares to go to" not in tx:
                return "there " + tx, k
    elif not x.queens:
        cen = lambda q: max(abs(fl(q) - 3.5), abs(chess.square_rank(q) - 3.5))      # noqa: E731
        if cen(m.to_square) < cen(m.from_square):
            return "brings the king closer to the centre", 3
    if pt == K and x.queens:
        return "steps to a safer square", 1.5
    return "", 1


def why(x: chess.Board, m: chess.Move, nxt: chess.Move | None, last: chess.Move | None, rep: chess.Move | None = None) -> tuple:
    """The reason of `_why`, with every attack checked on the board."""
    r, w = _why(x, m, nxt, last, rep)
    h = re.match(r"(?:to )?attacks? the (?:weak )?\w+ on ([a-h][1-8])", r or "")
    if not h:
        return r, w
    y, c = x.copy(stack=False), x.turn
    y.push(m)
    t = chess.parse_square(h[1])
    if t in y.attacks(m.to_square) or t in y.attacks(m.from_square) or any(m.from_square in chess.SquareSet.between(q, t) for q in y.attackers(c, t)):
        return r, w
    f = next((q for q in chess.SquareSet.between(m.to_square, t) if y.color_at(q) == c), None)      # only through a man of its own
    return (f"supports the {PN[y.piece_type_at(f)]} on {sn(f)}", 3) if f is not None else (f"gains space {'in the centre' if fl(m.to_square) in (3, 4) else 'on the queenside' if fl(m.to_square) < 3 else 'on the kingside'}", 3) if x.piece_type_at(m.from_square) == P and _rk(m.to_square, c) >= 4 else ("", 1)


def route(b: chess.Board, seq: list, c: bool, most: int = 3) -> list:
    """[{san, path, why, piece}] for side c out of one line [(board, move), ...]."""
    out, last = [], None
    mine = [(k, x, m) for k, (x, m) in enumerate(seq) if x.turn == c]
    for i, (k, x, m) in enumerate(mine):
        prev = seq[k - 1][1] if k else None
        nxt = mine[i + 1][2] if i + 1 < len(mine) else None
        r, w = why(x, m, nxt, prev, seq[k + 1][1] if k + 1 < len(seq) else None)
        if not w and not (x.is_check() and not out and i == 0 and not x.is_capture(m)):
            continue
        if not w:
            r, w = "gets the king out of check", 1
        pt = x.piece_type_at(m.from_square)
        flee = r.startswith(("takes the", "brings the", "steps to")) and r.endswith(("out of attack", "to safety", "safer square", "out of danger"))
        if flee and nxt and nxt.from_square == m.to_square and x.piece_at(nxt.to_square) and x.color_at(nxt.to_square) != c:
            r, w, flee = f"attacks the {PN[x.piece_type_at(nxt.to_square)]} on {sn(nxt.to_square)}", 5, False      # it goes there for something
        if out and out[-1]["path"][-1] == m.from_square and (flee or len(out[-1]["path"]) > 2):
            continue                                           # it only runs on: no new step
        if out and out[-1]["path"][-1] == m.from_square and m.to_square in out[-1]["path"]:
            continue                                           # and back again
        if flee and out:                                        # not a step of the plan, but without it the next one would lose a piece
            r, w = r if r.endswith("out of danger") else f"brings the {PN[pt]} to safety", 3
        if out and out[-1]["path"][-1] == m.from_square and out[-1]["k"] == i - 1 and not x.is_capture(m) and not out[-1]["cap"]:      # the same piece goes on
            if out[-1]["why"].startswith("there "):            # the reason is about the square it stands on now
                continue
            out[-1]["path"].append(m.to_square)
            out[-1]["k"] = i
            if w >= out[-1]["w"] or not out[-1]["why"]:
                out[-1]["why"], out[-1]["w"] = r, w
            continue
        if len(out) == most:
            break
        if out and (not r or w <= 2):
            continue                                           # the first move is always named, another one only with a reason
        came = next((seq[j][0].san(seq[j][1]).rstrip("+#") for j in range(k - 1, -1, -1) if seq[j][0].turn != c and f"on {sn(seq[j][1].to_square)}" in r
                     and b.piece_at(seq[j][1].to_square) != x.piece_at(seq[j][1].to_square)), "")      # the man that the reason names came there on the way
        if not came and x.is_capture(m):                       # the man that it takes came there on the way: say after which move
            v = m.to_square - (8 if c else -8) if x.is_en_passant(m) else m.to_square
            if b.piece_at(v) != x.piece_at(v):
                came = next((seq[j][0].san(seq[j][1]).rstrip("+#") for j in range(k - 1, -1, -1) if seq[j][0].turn != c and seq[j][1].to_square == v), "")
        if any((e["cap"] and x.is_capture(m) or e["piece"] == pt) and e["path"][-1] == m.to_square for e in out):
            continue
        out.append(dict(after=came, san=x.san(m), path=[m.from_square, m.to_square], why=r, w=w, piece=pt, side=c, k=i, castle=x.is_castling(m), cap=x.is_capture(m)))
    out = possible(b, out, c)
    for e in out:                                              # a piece that has moved unseen before: only its last move is named
        if b.piece_at(e["path"][0]) != chess.Piece(e["piece"], c) and len(e["path"]) > 2:
            e["path"] = e["path"][-2:]
            e["san"] = (chess.piece_symbol(e["piece"]).upper() if e["piece"] != P else "") + sn(e["path"][-1])
    return out


def possible(b: chess.Board, out: list, c: bool) -> list:
    """The steps up to the first one that could not be played after the steps before it (a move in between was left out)."""
    x = b.copy(stack=False)
    for n, e in enumerate(out):
        for a, t in zip(e["path"], e["path"][1:]):
            x.turn, x.ep_square = c, None
            pc = x.piece_at(a)
            m = chess.Move(a, t, Q if e["piece"] == P and chess.square_rank(t) in (0, 7) else None)
            if e["castle"]:
                x.castling_rights = b.castling_rights
            ok = pc == chess.Piece(e["piece"], c) and (x.is_pseudo_legal(m) or e["castle"]
                                                      or t in x.attacks(a) and x.piece_at(t) is None and e["piece"] == P and e.get("after"))       # the pawn takes what will come there
            if not ok:
                return out[:n] or out[:1]
            if e["castle"]:
                r0 = 0 if c else 56
                x.remove_piece_at(r0 + (7 if t > a else 0))
                x.set_piece_at(r0 + (5 if t > a else 3), chess.Piece(R, c))
            x.set_piece_at(t, x.remove_piece_at(a))
    return out


def hits(b: chess.Board, seqs: list, c: bool) -> dict:
    """{enemy pawn: share of the good lines in which side c takes it}, without pawns that a pawn protects."""
    n: dict = {}
    for seq in seqs:
        got = set()
        for x, m in seq:
            if x.turn != c or x.is_check():
                continue
            for p in b.pieces(P, not c):
                if x.piece_at(p) == chess.Piece(P, not c) and not any(x.piece_type_at(q) == P for q in x.attackers(not c, p)) \
                        and m.to_square == p:
                    got.add(p)
        for p in got:
            n[p] = n.get(p, 0) + 1
    return {p: k / len(seqs) for p, k in n.items()}


def text(e: dict) -> str:
    nm = e["san"].rstrip("+#")
    if len(e["path"]) > 2:
        nm = (chess.piece_symbol(e["piece"]).upper() if e["piece"] != P else "") + "-".join(sn(s) for s in e["path"])
    return nm + (f" ({'after ' + e['after'] + ': ' if e.get('after') else ''}{e['why']})" if e["why"] else "")
