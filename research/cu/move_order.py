"""Why this move first? The question a player asks after "X was better": what if the same answer comes, and why not X one move later?

For a marked move M with the better move B and the opponent's best answer R, three things are really played and searched:
    B, then the same R        what is there to play instead of M?
    M, R, and only then B     does it still work?
The two roads often lead to one position: then the difference is what M stood in the way of. A reason that holds for both moves
("defends d4", when both defend d4) is no reason; `fits_both` finds those. Nothing is said when the test shows no difference."""
from __future__ import annotations

import re

import chess

from .basics import PN, sn

BAD = ("inaccuracy", "mistake", "blunder")
CAP = 1500


def _cp(r) -> int | None:
    if not r or not r.best:
        return None
    x = r.best
    return (CAP if x.mate > 0 else -CAP) if x.mate is not None else max(-CAP, min(CAP, x.cp))


def _guards(b: chess.Board, m: chess.Move, s: int) -> bool:
    """The move adds a protector to the own man on s."""
    a = b.copy(stack=False)
    a.push(m)
    return a.color_at(s) == b.turn and len(a.attackers(b.turn, s)) > len(b.attackers(b.turn, s))


def fits_both(q: dict, t: str) -> bool:
    """A reason for the better move that is just as true for the move that was played."""
    b, m = chess.Board(q["fen"]), chess.Move.from_uci(q["uci"])
    if m not in b.legal_moves:
        return False
    a = b.copy(stack=False)
    a.push(m)
    k = re.search(r"\b(defends|protects|guards|attacks) (?:the )?(?:\w+ )?(?:on )?([a-h][1-8])\b", t)
    if not k:
        return False
    s = chess.parse_square(k[2])
    if k[1] == "attacks":
        return a.color_at(s) == (not b.turn) and m.to_square in a.attackers(b.turn, s)
    return _guards(b, m, s)


def shared(b: chess.Board, m1: chess.Move, m2: chess.Move) -> str:
    """What both moves do: protect the same attacked man."""
    for s in sorted(chess.SquareSet(b.occupied_co[b.turn]), key=lambda s: -(b.piece_type_at(s) or 0)):
        if b.piece_type_at(s) != chess.KING and b.attackers(not b.turn, s) and _guards(b, m1, s) and _guards(b, m2, s):
            return f"the {PN[b.piece_type_at(s)]} on {sn(s)}"
    return ""


def _gone(b: chess.Board, y: chess.Board, m: chess.Move) -> str:
    """Why the move m, legal in b, is not possible in y."""
    if y.piece_at(m.from_square) != b.piece_at(m.from_square):
        return f"the {PN[b.piece_type_at(m.from_square)]} on {sn(m.from_square)} is no longer there"
    if y.is_check():
        return "the check has to be answered first"
    if y.color_at(m.to_square) == b.turn:
        return f"an own man stands on {sn(m.to_square)} now"
    if m not in y.pseudo_legal_moves:
        return "the way is closed" if b.piece_type_at(m.from_square) != chess.PAWN else "the pawn cannot go there now"
    return "the piece is pinned"


def _does(b: chess.Board, m: chess.Move) -> str:
    from .main_reason import _does as d
    return d({"fen": b.fen()}, {"uci": m.uci()})


def test(g: dict, pool, nodes: int) -> None:
    from .review import line_moves
    ps, jobs = g["plies"], []
    for i, q in enumerate(ps[:-1]):
        q.pop("order", None)
        q["lines"] = [x for x in q.get("lines") or [] if x.get("kind") != "order"]
        al, nx = q.get("alternatives") or [], ps[i + 1].get("alternatives") or []
        if q["cls"] not in BAD or float(q.get("loss") or 0) > 25 or not al or not nx or al[0]["uci"] == q["uci"]:
            continue
        b = chess.Board(q["fen"])
        B, M, R = chess.Move.from_uci(al[0]["uci"]), chess.Move.from_uci(q["uci"]), chess.Move.from_uci(nx[0]["uci"])
        if b.is_check() or M not in b.legal_moves:
            continue
        y = b.copy(stack=False)
        y.push(M)
        if R not in y.legal_moves or R.to_square == M.to_square or y.gives_check(R):      # taking it at once, or check: that is explained elsewhere
            continue
        rs = y.san(R)
        y.push(R)
        x = b.copy(stack=False)
        x.push(B)
        same = R in x.legal_moves
        if same:
            x.push(R)
        late = y.copy(stack=False)
        ok = B in y.legal_moves
        if ok:
            late.push(B)
        jobs.append(dict(i=i, b=b, B=B, M=M, R=R, rs=rs, x=x if same else None, y=y, late=late if ok else None))
    fens = [z[k].fen() for z in jobs for k in ("x", "late") if z[k] is not None and not z[k].is_game_over()]
    got = dict(zip(fens, pool.analyse(fens, nodes=nodes))) if fens else {}
    for z in jobs:
        q, b = ps[z["i"]], z["b"]
        t, lines = _tell(q, z, got)
        if t:
            q["order"] = t
            for nm, ms in lines:
                q["lines"].append(dict(name=nm, kind="order", start=q["fen"], moves=line_moves(q["fen"], [m.uci() if isinstance(m, chess.Move) else m for m in ms], 9)))


def _tell(q: dict, z: dict, got: dict) -> tuple:
    b, B, M, R, rs = z["b"], z["B"], z["M"], z["R"], z["rs"]
    bs, ms = b.san(B), b.san(M)
    rx = got.get(z["x"].fen()) if z["x"] is not None else None
    rl = got.get(z["late"].fen()) if z["late"] is not None else None
    vx, vl = _cp(rx), _cp(rl)
    vl = None if vl is None else -vl                            # both for the side that made the mistake
    both = shared(b, B, M)
    head = f"Both {bs} and {ms} protect {both}. " if both else ""
    lines = []
    if vx is None or not rx.best.pv:
        return "", []
    c1 = chess.Move.from_uci(rx.best.pv[0])
    if c1 not in z["x"].legal_moves:
        return "", []
    cs, cd = z["x"].san(c1), _does(z["x"], c1)
    say = cs + (f" ({cd})" if cd else "")
    lines.append((f"{bs}, and then {rs} too", [B, R, *rx.best.pv[:6]]))
    e = q["alternatives"][0].get("eval") or {}
    v0 = e.get("cp") if e.get("mate") is None else None
    v0 = None if v0 is None else v0 * (1 if b.turn else -1)
    # against the better move the same answer is a mistake: that is the difference
    if v0 is not None and vx - v0 >= 70:
        return head + f"The answer {rs}, which is good after {ms}, does not work after {bs}: then {say} is strong.", lines
    if B.from_square == M.from_square or B.to_square == M.to_square:                          # the same piece: "one move later" makes no sense
        return "", []
    if z["late"] is None:
        why = _gone(b, z["y"], B)
        return head + f"{bs} has to come at once: after {ms} {rs} it is not possible any more, {why}. After {bs} {rs}, {say} is there.", lines
    if vl is None or vx - vl < 25:
        return "", []
    d = (vx - vl) / 100
    d1 = chess.Move.from_uci(rl.best.pv[0]) if rl.best.pv else None
    lines.append((f"{bs} one move later", [M, R, B, *rl.best.pv[:5]]))
    y = z["x"].copy(stack=False)
    turned = M in y.legal_moves
    if turned:
        y.push(M)
        turned = y.epd().split(" ")[:3] == z["late"].epd().split(" ")[:3]
    ds = ""
    if d1 is not None and d1 in z["late"].legal_moves and (z["late"].is_capture(d1) or z["late"].gives_check(d1)):
        dd = _does(z["late"], d1)
        ds = f" It then runs into {z['late'].san(d1)}{f' ({dd})' if dd else ''}."
    if ds:
        return head + f"{bs} has to come first. After {ms} {rs} it is too late:{ds.replace(' It then runs', ' it runs')} After {bs} {rs}, {say} is there, about {d:.1f} pawns better.", lines
    if turned and c1 != M:
        return head + (f"With {bs} first, {ms} is not needed: after {bs} {rs}, {say} is about {d:.1f} pawns better than {ms}. "
                       f"{bs} one move later is still possible, but {ms} has then cost a move."), lines
    return head + f"One move later {bs} does less: after {ms} {rs} it is about {d:.1f} pawns worse than after {bs} {rs}, where {say} comes next.", lines
