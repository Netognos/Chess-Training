"""What a move gives over another one, a few moves deep.

For every move outside theory, the line that follows the move played is put next to the line that follows the other choice (the
engine's move, or the next best one when the move played was already the best). Both are walked the same number of moves and the
two positions at the end are compared: material, pawns, files, squares, pieces, the king. What one line has and the other has
not is what gets said, with the moves that lead there. No difference found: only the two lines, never an invented reason.

Uses what the review already has (p["after"]: the replies to the move played; p["alternatives"]: the other lines).
"""
from __future__ import annotations

import chess

DEPTH = 6                      # half-moves of each line, the first one included
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen", chess.KING: "king"}
SIDE = {True: "White", False: "Black"}


def _walk(b: chess.Board, ucis: list) -> tuple:
    """(end board, moves played): DEPTH half-moves, one or two more while a capture is still being answered."""
    x, done = b.copy(), []
    for u in ucis:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in x.legal_moves:
            break
        if len(done) >= DEPTH and not (x.is_capture(m) and x.move_stack and x.peek().to_square == m.to_square):
            break
        x.push(m)
        done.append(m)
        if len(done) >= DEPTH + 2:
            break
    return x, done


def _numbered(b: chess.Board, moves: list) -> str:
    return b.variation_san(moves).replace(". ", ".") if moves else ""


def _balance(b: chess.Board, c: bool) -> int:
    return sum(v * (len(b.pieces(t, c)) - len(b.pieces(t, not c))) for t, v in VAL.items())


def _passed(b: chess.Board, c: bool) -> set:
    out = set()
    for s in b.pieces(chess.PAWN, c):
        f, r = chess.square_file(s), chess.square_rank(s)
        if not any(abs(chess.square_file(t) - f) <= 1 and (chess.square_rank(t) > r if c else chess.square_rank(t) < r)
                   for t in b.pieces(chess.PAWN, not c)):
            out.add(s)
    return out


def _weak(b: chess.Board, c: bool) -> set:
    """Isolated and doubled pawns of this side."""
    files = [chess.square_file(s) for s in b.pieces(chess.PAWN, c)]
    return {s for s in b.pieces(chess.PAWN, c)
            if files.count(chess.square_file(s)) > 1 or (chess.square_file(s) - 1 not in files and chess.square_file(s) + 1 not in files)}


def _open_rooks(b: chess.Board, c: bool) -> set:
    own = {chess.square_file(s) for s in b.pieces(chess.PAWN, c)}
    return {chess.square_file(s) for s in b.pieces(chess.ROOK, c) if chess.square_file(s) not in own}


def _outposts(b: chess.Board, c: bool) -> set:
    out = set()
    for s in b.pieces(chess.KNIGHT, c):
        r, f = chess.square_rank(s), chess.square_file(s)
        if not (r in (3, 4, 5) if c else r in (2, 3, 4)):
            continue
        if not b.attackers(c, s) & b.pieces(chess.PAWN, c):
            continue
        if any(abs(chess.square_file(t) - f) == 1 and (chess.square_rank(t) > r if c else chess.square_rank(t) < r)
               for t in b.pieces(chess.PAWN, not c)):
            continue
        out.add(s)
    return out


def _shield(b: chess.Board, c: bool) -> int:
    k = b.king(c)
    r, f = chess.square_rank(k), chess.square_file(k)
    if r != (0 if c else 7) or 2 <= f <= 4:
        return -1
    step = 1 if c else -1
    return sum(1 for df in (-1, 0, 1) for d in (1, 2)
               if 0 <= f + df < 8 and b.piece_at(chess.square(f + df, r + step * d)) == chess.Piece(chess.PAWN, c))


def _developed(b: chess.Board, c: bool) -> int:
    home = (chess.B1, chess.G1, chess.C1, chess.F1) if c else (chess.B8, chess.G8, chess.C8, chess.F8)
    return len(b.pieces(chess.KNIGHT, c) | b.pieces(chess.BISHOP, c)) - sum(
        1 for s in home if (p := b.piece_at(s)) and p.color == c and p.piece_type in (chess.KNIGHT, chess.BISHOP))


def _active(b: chess.Board, c: bool) -> dict:
    """Squares each bishop, rook and queen or knight can use (not held by an own man or an enemy pawn)."""
    bad = 0
    for s in b.pieces(chess.PAWN, not c):
        bad |= int(b.attacks(s))
    return {s: chess.popcount(int(b.attacks(s)) & ~int(b.occupied_co[c]) & ~bad)
            for t in (chess.KNIGHT, chess.BISHOP, chess.ROOK) for s in b.pieces(t, c)}


def facts(start: chess.Board, end: chess.Board, c: bool) -> list:
    """[(weight, key, words)] about the end of a line, from the side of c. Words are about c and the other side by colour."""
    me, foe, out = SIDE[c], SIDE[not c], []
    if end.is_checkmate():
        return [(100, "mate", f"{SIDE[not end.turn]} mates")]
    d = _balance(end, c) - _balance(start, c)
    if d:
        who, n = (me, d) if d > 0 else (foe, -d)
        traded = len(end.pieces(chess.ROOK, c)) - len(end.pieces(chess.ROOK, not c)) != len(start.pieces(chess.ROOK, c)) - len(start.pieces(chess.ROOK, not c))
        what = "a pawn" if n == 1 else "the exchange" if n == 2 and traded else "two pawns" if n == 2 else "a piece" if n == 3 else "material"
        out.append((20 + n * 3, f"mat{d}", f"{who} has won {what}"))
    if not end.queens and start.queens:
        out.append((6, "noq", "the queens are off"))
    for col, who, other in ((c, me, foe), (not c, foe, me)):
        if len(end.pieces(chess.BISHOP, col)) == 2 and len(end.pieces(chess.BISHOP, not col)) < 2 <= len(start.pieces(chess.BISHOP, not col)):
            out.append((7, f"pair{int(col)}", f"{who} has the two bishops"))
        for s in sorted(_passed(end, col) - _passed(start, col))[:1]:
            out.append((9, f"pass{int(col)}", f"{who} has a passed pawn on {chess.square_name(s)}"))
        new = _weak(end, col) - _weak(start, col)
        if new and len(_weak(end, col)) > len(_weak(start, col)):
            s = sorted(new)[0]
            f = chess.square_file(s)
            dbl = sum(1 for t in end.pieces(chess.PAWN, col) if chess.square_file(t) == f) > 1
            out.append((6, f"weak{int(col)}", f"{who} is left with {'doubled ' + chess.FILE_NAMES[f] + '-pawns' if dbl else 'an isolated pawn on ' + chess.square_name(s)}"))
        for f in sorted(_open_rooks(end, col) - _open_rooks(start, col))[:1]:
            out.append((4, f"file{int(col)}", f"{who}'s rook has the {chess.FILE_NAMES[f]}-file"))
        for s in sorted(_outposts(end, col) - _outposts(start, col))[:1]:
            out.append((6, f"post{int(col)}", f"{who}'s knight sits safely on {chess.square_name(s)}"))
        a, z = _shield(start, col), _shield(end, col)
        if a >= 0 and z >= 0 and z < a:
            out.append((5, f"shield{int(col)}", f"the pawns in front of {who}'s king are loosened"))
        if start.has_castling_rights(col) and not end.has_castling_rights(col):
            k = chess.square_file(end.king(col))
            if k in (3, 4, 5) and end.queens:
                out.append((8, f"stuck{int(col)}", f"{who}'s king can no longer castle"))
    if start.fullmove_number <= 14 and _developed(end, c) - _developed(end, not c) >= _developed(start, c) - _developed(start, not c) + 1:
        out.append((3, "dev", f"{me} is further with development"))
    was, now = _active(start, c), _active(end, c)
    gain = [(v - was.get(s, v), s) for s, v in now.items() if s in was]
    if gain:
        g, s = max(gain)
        if g >= 4:
            out.append((2, f"act{s}", f"{me}'s {NAME[end.piece_type_at(s)]} on {chess.square_name(s)} gets much more room"))
        g, s = min(gain)
        if g <= -3 and now[s] <= 2 and end.piece_type_at(s) != chess.ROOK:
            out.append((2, f"shut{s}", f"{me}'s {NAME[end.piece_type_at(s)]} on {chess.square_name(s)} is shut in"))
    return sorted(out, key=lambda x: -x[0])


def _join(l: list) -> str:
    return l[0] if len(l) == 1 else f"{l[0]} and {l[1]}"


def one(p: dict, reply: list | None = None) -> dict | None:
    """reply: the engine's line from the position after the move (the next ply's pv)."""
    if p.get("cls") == "book" or not p.get("alternatives"):
        return None
    for e in (p.get("eval"), p.get("eval_after")):
        if e and e.get("mate") is not None:
            return None                                                # mates have their own words
    b = chess.Board(p["fen"])
    c = b.turn
    pv = p.get("pv") or []
    own = [[p["uci"]] + list(p.get("after") or []), pv if pv[:1] == [p["uci"]] else [], [p["uci"]] + list(reply or [])]
    own += [[m["uci"] for m in l.get("moves") or []] for l in p.get("lines") or [] if (l.get("moves") or [{}])[0].get("uci") == p["uci"]]
    mine = max(own, key=lambda x: min(len(x), DEPTH))
    alt = next((a for a in p["alternatives"] if a.get("uci") != p["uci"]), None)
    if not alt:
        return None
    theirs = [m["uci"] for m in alt.get("moves") or []] or [alt["uci"]]
    n = min(len(mine), len(theirs))
    if n < 3:
        return None
    e1, m1 = _walk(b, mine)
    e2, m2 = _walk(b, theirs)
    if min(len(m1), len(m2)) < 3:
        return None
    f1, f2 = facts(b, e1, c), facts(b, e2, c)
    k1, k2 = {k for _, k, _ in f1}, {k for _, k, _ in f2}
    only1, only2 = [t for _, k, t in f1 if k not in k2][:2], [t for _, k, t in f2 if k not in k1][:2]
    line1, line2 = _numbered(b, m1), _numbered(b, m2)
    bad = p.get("cls") in ("inaccuracy", "mistake", "blunder")
    san, other = p["san"], alt["san"]
    if bad:
        t = f"{other} was better than {san}. After {line1}" + (f", {_join(only1)}." if only1 else ".")
        t += f" With {line2}" + (f", {_join(only2)}." if only2 else f", none of that happens to {SIDE[c]}.")
    else:
        t = f"{san}: {line1}" + (f", and {_join(only1)}." if only1 else ".")
        t += f" The other choice was {line2}" + (f", where {_join(only2)}." if only2 else ".")
        if not only1 and not only2:
            gap = _gap(p, alt, c)
            t += " Neither gets anything the other does not." if gap < 40 else f" The first keeps about {gap / 100:.1f} pawns more."
    return dict(text=t, line=line1, material=any(k.startswith("mat") for _, k, _ in f1), other=other, lines=[[m.uci() for m in m1], [m.uci() for m in m2]], found=bool(only1 or only2))


def _gap(p: dict, alt: dict, c: bool) -> int:
    a, z = (p.get("eval_after") or {}).get("cp"), (alt.get("eval") or {}).get("cp")
    return 0 if a is None or z is None else abs((a - z) if c else (z - a))


def add(plies: list) -> None:
    for i, p in enumerate(plies):
        p.pop("variation", None)
        v = one(p, plies[i + 1].get("pv") if i + 1 < len(plies) else None)
        if v:
            p["variation"] = v
