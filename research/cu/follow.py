"""What the player who just moved wants next, and where it leads: the blue arrows with their reason and end goal.

Read from the engine's line after the move: the quiet moves of that player, piece by piece, each with a reason that can be
checked on the board. The end goal compares the position now with the end of that line: what is attacked more, which passed
pawn has moved up, what has been won. No reason, no arrow; no arrows and no goal, no plan.
"""
from __future__ import annotations

import re

import chess

from .basics import PN, SIDE, fl, mate_threat, sn
from . import playout as PO
from .line_notes import note
from .long_view import _rk, _weak
from .plan_windows import _reason
from .positional import _passed

BLUE = "#1f6fd1"


def _arrow(a: int, t: int, n: int) -> dict:
    return {"from": sn(a), "to": sn(t), "color": BLUE, "opacity": 0.85, "label": str(n), "layer": "plan"}


def short(b: chess.Board, path: list) -> list:
    """The route without detours: not twice over the same square, and straight there when nothing stands in between."""
    p = []
    for s in path:
        p = p[:p.index(s) + 1] if s in p else p + [s]
    if len(p) > 2 and b.piece_type_at(p[0]) in (chess.BISHOP, chess.ROOK, chess.QUEEN) and p[-1] in b.attacks(p[0]) and b.piece_at(p[-1]) is None:
        return [p[0], p[-1]]
    return p


def _ring(b: chess.Board, k: int, c: bool) -> set:
    """Pieces of colour c that attack a square next to the king on k."""
    out = set()
    for s in chess.SquareSet(chess.BB_KING_ATTACKS[k]):
        out |= {x for x in b.attackers(c, s) if b.piece_type_at(x) not in (chess.PAWN, chess.KING)}
    return out


def steps(b0: chess.Board, pv: list, c: bool, win: tuple | None = None, most: int = 3, only: list | None = None) -> tuple[list, chess.Board]:
    """The next quiet moves of side c in the line, one entry per piece, and the position at the end of the line. Every step and
    every reason is read from the board as it is now (`y`: the plan carried out while the other side stands still), so that
    nothing is said about a pawn that is not there yet or a file that is still closed. only: moves that also held against the
    other good answer (None: not tested)."""
    x, y = b0.copy(stack=False), b0.copy(stack=False)
    y.turn, y.ep_square = c, None
    got, who, prev, pc, stop = [], {}, None, False, False      # who: {square: entry of the piece that stands there}
    for n, u in enumerate(pv[:12]):
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            break
        k = who.pop(m.from_square, None) if x.turn == c else None
        if x.turn != c or x.is_capture(m):
            who.pop(m.to_square, None)                     # taken: whoever stands there now is another piece
        if x.turn == c and not stop:
            here = y.piece_at(m.from_square) == x.piece_at(m.from_square)
            if x.is_check() or x.is_capture(m):
                if x.is_check():
                    stop = True                            # forced from here on: no plan any more
                elif win and u == win[0]:                  # the capture that the plan is about
                    if here and y.piece_at(m.to_square) is not None and y.color_at(m.to_square) != c:
                        way, said = [m.from_square], []
                        if k is not None:                  # the piece walked there first: one route, from where it stands now
                            way, said = got[k]["path"], got[k]["sans"]
                            got[k] = dict(got[k], why="", path=way[:], sans=said[:])
                        got.append(dict(path=way + [m.to_square], sans=said + [x.san(m)], why=win[1], pt=x.piece_type_at(m.from_square), win=True, upto=len(way) + 1))
                    stop = True
            elif here and m in y.pseudo_legal_moves and not y.is_capture(m) and not (only is not None and n <= 3 and u not in only):
                castle = y.is_castling(m)
                if castle:
                    why = "the king gets safe and the rook comes into play"
                else:
                    t, _, w = note(y, m, prev, pc)
                    if re.search(r"^(covers|defends)|to safety", t):
                        t, w = "", 0
                    r, w2 = _reason(y, m.from_square, m.to_square, c)
                    why = t if w >= 4 else r if w2 >= 3 else t if w >= 3 else ""
                if k is not None:                          # the same piece goes on: one route, the last reason counts
                    e = got[k]
                    e["path"].append(m.to_square)
                    e["sans"].append(x.san(m))
                    if why:
                        e["why"], e["upto"] = why, len(e["path"])
                    who[m.to_square] = k
                else:
                    who[m.to_square] = len(got)
                    got.append(dict(path=[m.from_square, m.to_square], sans=[x.san(m)], why=why, pt=x.piece_type_at(m.from_square), upto=2, castle=castle))
                y.push(m)
                y.turn, y.ep_square = c, None
        prev, pc = m, x.is_capture(m)
        x.push(m)
    for e in got:                                          # the route ends where its reason is reached, without detours
        k = e.pop("upto")
        e["path"], e["sans"] = short(b0, e["path"][:k]), e["sans"][:k - 1]
    out = [e for e in got if e["why"] and len(e["path"]) > 1]
    can = PO.possible(b0, [(e["path"], bool(e.get("win")), bool(e.get("castle"))) for e in out], c)
    out = [e for e in out if any(e["path"] is p for p in can)]
    if len(out) > most:                                    # the winning capture is always shown
        out = out[:most - 1] + [out[-1]] if out[-1].get("win") else out[:most]
    return out, x


def _mating(b0: chess.Board, pv: list, c: bool) -> list:
    """The first moves of a forced mate, with what the board shows and no more."""
    x, out = b0.copy(stack=False), []
    for u in pv[:8]:
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            break
        if x.turn == c and len(out) < 2:
            san, cap = x.san(m), x.piece_type_at(m.to_square)
            a = x.copy(stack=False)
            a.push(m)
            t = mate_threat(a) if not a.is_game_over() else None
            out.append(dict(path=[m.from_square, m.to_square], sans=[san], pt=x.piece_type_at(m.from_square),
                            why="mate" if san.endswith("#") else "check" if san.endswith("+") else "threatens mate" if t else f"takes the {PN[cap]} and keeps the mate going" if cap else "keeps the mate going"))
        x.push(m)
    return out


def winner(b0: chess.Board, pv: list, c: bool, cp: int | None = None) -> tuple | None:
    """(uci, reason of the step, goal) of the capture by which c wins material in the line, or None: it takes exactly what is
    won, it does not just take back, the piece that takes is not taken in turn (or the exchange is what is won), and the
    evaluation shows the gain."""
    from .material import VAL, balance, outcome
    net = outcome(b0.fen(), pv[:12], c).net
    if net < 1 or cp is not None and cp * (1 if c else -1) < 100 * (balance(b0, c) + net) - (250 if net >= 3 else 120):
        return None
    x, ms = b0.copy(stack=False), []
    for u in pv[:12]:
        m = chess.Move.from_uci(u)
        if m not in x.legal_moves:
            break
        ms.append((x.copy(stack=False), m))
        x.push(m)
    for k, (y, m) in enumerate(ms):
        if y.turn != c or not y.is_capture(m):
            continue
        t, f = chess.PAWN if y.is_en_passant(m) else y.piece_type_at(m.to_square), y.piece_type_at(m.from_square)
        back = k + 1 < len(ms) and ms[k + 1][1].to_square == m.to_square and ms[k + 1][0].is_capture(ms[k + 1][1])
        won = VAL[t] - (VAL[f] if back else 0)
        took = k and ms[k - 1][0].is_capture(ms[k - 1][1]) and ms[k - 1][1].to_square == m.to_square
        if won != net or took or k + 1 >= len(ms):
            continue
        here = b0.piece_at(m.to_square) == chess.Piece(t, not c)
        gain = "the exchange" if back else f"the {PN[t]}" if here and t != chess.PAWN else f"a {PN[t]}"
        return m.uci(), f"takes the {PN[t]}", f"winning {gain} " + (f"on {sn(m.to_square)}" if here else f"with {y.san(m)}, a few moves from now")
    return None


def goal(b0: chess.Board, e: chess.Board, pv: list, c: bool, ev_: dict, sts: list) -> tuple[str, int]:
    """(where it leads, weight); every sentence is a comparison of the two boards."""
    s = 1 if c else -1
    mate = ev_.get("mate")
    if mate and mate * s > 0:
        return f"checkmate (forced, in {abs(mate)})", 9
    cand = []
    ends = {z["path"][-1] for z in sts}                    # the goal must be served by a move that is shown
    now = b0.copy(stack=False)                             # the board now, with only the steps that are shown
    for z in sts:
        pc = now.remove_piece_at(z["path"][0])
        if pc:
            now.set_piece_at(z["path"][-1], pc)
    w_ = winner(b0, pv, c, ev_.get("cp"))
    if w_ and any(z.get("win") for z in sts):
        cand.append((w_[2], 8))
    for p in b0.pieces(chess.PAWN, c):
        if _passed(b0, p):
            up = [q for q in e.pieces(chess.PAWN, c) if fl(q) == fl(p) and _rk(q, c) > _rk(p, c)]
            if up and any(z["pt"] == chess.PAWN and z["path"][0] == p for z in sts):
                cand.append((f"pushing the passed {chess.FILE_NAMES[fl(p)]}-pawn towards promotion (from {sn(p)} to {sn(up[0])} in this line)", 7))
    k0 = b0.king(not c)
    if b0.queens and e.pieces(chess.QUEEN, c):
        a0, a1 = len(_ring(b0, k0, c)), len(_ring(now, now.king(not c), c))
        if a1 >= 3 and a1 > a0 and _ring(now, now.king(not c), c) & ends:
            cand.append((f"an attack on the king: {a1} pieces aim at the squares around it instead of {a0}", 6))
    weak = _weak(e, not c)
    best = None
    for p in e.pieces(chess.PAWN, not c):
        if b0.piece_at(p) != chess.Piece(chess.PAWN, not c):
            continue
        a0, a1 = len(b0.attackers(c, p)), len(now.attackers(c, p))
        pd = any(x_.piece_type_at(q) == chess.PAWN for x_ in (b0, e) for q in x_.attackers(not c, p))      # protected now is protected
        if a1 > a0 and a1 >= 2 and not pd and set(now.attackers(c, p)) & ends:
            w = (a1 - a0) + (2 if p in weak else 0)
            if best is None or w > best[0]:
                kind = f"{weak[p]} " if weak.get(p) else ""
                best = (w, f"pressure on the {kind}pawn on {sn(p)}, which no pawn protects ({a1} attackers instead of {a0})")
    if best:
        cand.append((best[1], 5))
    for f in range(8):
        mask = chess.BB_FILES[f]
        mine = [r for r in e.pieces(chess.ROOK, c) if fl(r) == f]
        if set(mine) & ends and not (e.pawns & mask) and not any(fl(r) == f for r in b0.pieces(chess.ROOK, c)) and \
                not any(fl(r) == f for r in e.pieces(chess.ROOK, not c) | e.pieces(chess.QUEEN, not c)):
            opens = any(z["pt"] == chess.PAWN and f in (fl(z["path"][0]), fl(z["path"][-1])) for z in sts)
            cand.append((f"control of the open {chess.FILE_NAMES[f]}-file" if not b0.pawns & mask else f"opening the {chess.FILE_NAMES[f]}-file for the rooks" if opens
                         else f"a rook on the {chess.FILE_NAMES[f]}-file, which opens in this line", 4))
    big = lambda b: sum(len(b.pieces(t, z)) for t in (2, 3, 4, 5) for z in (True, False))
    cp = ev_.get("cp")
    if cp is not None and cp * s >= 200 and big(b0) - big(e) >= 2 and any("trade" in z["why"] for z in sts):
        cand.append(("trading pieces: with fewer pieces on the board the advantage counts for more", 4))
    if not b0.queens and any(z["pt"] == chess.KING for z in sts) and _rk(e.king(c), c) > _rk(b0.king(c), c):
        cand.append((f"an active king (from {sn(b0.king(c))} to {sn(e.king(c))})", 4))
    if any(z["sans"][0].startswith("O-O") for z in sts):
        cand.append(("castling first, so that the rooks can join in", 3))
    return max(cand, key=lambda z: z[1]) if cand else ("", 0)


def _plan(q: dict, pv: list) -> tuple:
    """(steps, goal, board after the move) of the player who made move q, read from the line pv that follows; ([], "", board): none."""
    b0 = chess.Board(q["fen"])
    c = b0.turn
    b0.push(chess.Move.from_uci(q["uci"]))
    ev_ = q.get("eval_after") or {}
    mt = ev_.get("mate")
    if mt and (mt > 0) == c:                               # a forced mate is no plan with reasons: show the way itself
        sts, e = _mating(b0, pv, c), b0
    else:
        sts, e = steps(b0, pv, c, winner(b0, pv, c, ev_.get("cp")), only=q.get("after_ok"))
    if not mt:                                             # a chase with checks or a walk over half the board is no plan
        sts = [z for z in sts if not any("+" in s for s in z["sans"]) and (len(z["path"]) <= 4 or z["pt"] in (chess.KING, chess.PAWN))]
        w_ = ev_.get("wp") if ev_.get("wp") is not None else 50
        if abs(ev_.get("cp") or 0) >= 1200 or (w_ if c else 100 - w_) < 6:      # over, or nothing left to plan for this side
            sts = []
    gl = goal(b0, e, pv, c, ev_, sts)[0] if sts else ""
    return (sts, gl, b0) if sts and gl else ([], "", b0)   # half an explanation is worse than none


def _line(g: dict, i: int) -> list:
    """The engine's line after move i, or [] where no plan is looked for."""
    plies, q = g["plies"], g["plies"][i]
    nx = plies[i + 1] if i + 1 < len(plies) else None
    pv = (nx.get("pv") if nx else [m["uci"] for m in (g.get("end_line") or {}).get("moves", [])]) or []
    if len(pv) < 4 and not (q.get("eval_after") or {}).get("mate") or q.get("cls") == "book" and nx and nx.get("cls") == "book":
        return []
    return pv


def test(g: dict, pool, nodes: int) -> None:
    """Plans that the engine's lines promise are played out against the best replies (`playout`); q["after"] is the line that held.
    The tail of a line is never searched deeply: without this test about half of the later steps lose something. When the other
    side has a second answer that is as good, the first two steps must work against it too (q["after_ok"])."""
    plies, jobs, at = g["plies"], [], []
    for i, q in enumerate(plies):
        q.pop("after", None)
        q.pop("after_ok", None)
        pv = _line(g, i)
        if not pv or (q.get("eval_after") or {}).get("mate") or not _plan(q, pv)[0]:
            continue
        b0 = chess.Board(q["fen"])
        b0.push(chess.Move.from_uci(q["uci"]))
        jobs.append(dict(fen=b0.fen(), c=not b0.turn, reply=pv[0], want=pv[1:10:2]))
        at.append((i, q))
    for (i, q), r in zip(at, PO.play(pool, jobs, nodes) if jobs else []):
        q["after"] = r["line"]
    jobs, twice = [], []
    for i, q in at:
        al = [a for a in (plies[i + 1].get("alternatives") or [] if i + 1 < len(plies) else []) if (a.get("eval") or {}).get("cp") is not None]
        best = next((a for a in al if a["uci"] == q["after"][0]), None) if q["after"] else None
        other = next((a for a in al if best and a is not best and abs(a["eval"]["cp"] - best["eval"]["cp"]) <= 40), None)
        own = q["after"][1:4:2]
        if other and own:
            b0 = chess.Board(q["fen"])
            b0.push(chess.Move.from_uci(q["uci"]))
            jobs.append(dict(fen=b0.fen(), c=not b0.turn, reply=other["uci"], want=own))
            twice.append(q)
    for q, r in zip(twice, PO.play(pool, jobs, nodes, plies=7) if jobs else []):
        q["after_ok"] = r["held"]
    g["plans_played_out"] = True


def apply(g: dict) -> None:
    last: dict = {}
    castle: set = set()
    for i, q in enumerate(g["plies"]):
        q.pop("plan_now", None)
        c = q["color"] == "w"
        pv = _line(g, i)
        if g.get("plans_played_out") and not (q.get("eval_after") or {}).get("mate"):
            pv = q.get("after") or []
        sts, gl, b0 = _plan(q, pv) if pv else ([], "", None)
        if len(sts) == 1 and any("x" in s for s in sts[0]["sans"]):
            continue                                           # taking something is no plan
        if len(sts) == 1 and sts[0]["sans"][0].startswith("O-O"):
            if c in castle:
                continue                                       # said once
            castle.add(c)
        if not sts:
            continue
        line, x = [], b0.copy(stack=False)
        for u in pv[:8]:
            m = chess.Move.from_uci(u)
            if m not in x.legal_moves:
                break
            line.append((f"{x.fullmove_number}.{'' if x.turn else '..'}" if x.turn or not line else "") + x.san(m))
            x.push(m)
        d = dict(side=SIDE[c], goal=gl, line=" ".join(line), steps=[
            dict(n=n, move=(" and ".join(z["sans"][:2]) if z["sans"][0].startswith("O-O") else f"{PN[z['pt']]} {'-'.join(sn(s) for s in z['path'])}" if len(z["path"]) > 2 else z["sans"][-1] if len(z["sans"]) == 1 else f"{chess.piece_symbol(z['pt']).upper() if z['pt'] != chess.PAWN else ''}{sn(z['path'][-1])}"), why=z["why"],
                 arrows=[_arrow(a, t, n) for a, t in zip(z["path"], z["path"][1:])]) for n, z in enumerate(sts, 1)])
        key = gl.split(" (")[0]
        if key == last.get(c, ("", 0))[0] and i - last[c][1] <= 24:
            d["same"] = True                               # the same goal as in this player's last plan
        last[c] = (key, i)
        q["plan_now"] = d
