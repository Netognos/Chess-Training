"""The big lines at the start of a new game phase, for both sides: the pawn structure, on which wing to play, the outposts, the
key pawn break, what each side wants to play, its strongest piece and the piece it would like to trade.

Two parts. `test` runs with the engine while a game is reviewed: several best lines for both sides, every pawn break played at
once, the weakest pieces traded off, the better squares of the pieces. `write` turns these numbers and the board into text
without an engine (scripts/rebuild_coach.py). A sentence is only written when the board shows it and the engine does not
contradict it; what the players made of it is told afterwards (`later`), never in the briefing itself.
"""
from __future__ import annotations

import re

import chess

from .basics import PN, SIDE, fl, rk as _rk, sn
from . import divide as DV
from . import how as HOW
from . import playout as PO
from . import route as RT
from . import square_map as SM
from . import structures as ST
from .material import balance
from .positional import _passed, safe_squares
from .reasons import by_force

KEY = {True: "white", False: "black"}
WINGS = {"queenside": (0, 1, 2), "centre": (3, 4), "kingside": (5, 6, 7)}
MINOR = (chess.KNIGHT, chess.BISHOP)


def wing(s: int) -> str:
    return next(w for w, fs in WINGS.items() if fl(s) in fs)


# ------------------------------------------------------------------------------------------------ where
def spots(boards: list, moves: list, lines: list, danger: list) -> list:
    """[(phase, index)]: the first quiet position of the middlegame and of the endgame (a phase often starts in the middle of an
    exchange or with a piece under attack; lines = the engine's line per position, danger = `square_map.dangers`). A phase of fewer than four plies is not introduced."""
    mid, end = DV.divide(boards)
    n, out = len(moves), []
    for ph, i, stop in (("middlegame", mid, end if end is not None else n), ("endgame", end, n)):
        if i is None or stop - i < 4:
            continue
        got = None
        for j in range(i, min(stop - 2, i + 9)):
            b, m = boards[j], chess.Move.from_uci(lines[j][0]) if lines[j] else None
            if m is None or m not in b.legal_moves or b.is_check() or danger[j].get("d"):
                continue
            if not b.is_capture(m) and not b.gives_check(m):
                got = j
                break
        if got is None:                                        # never quiet: at least not halfway through a trade
            got = next((j for j in range(i, min(stop - 2, i + 9)) if not boards[j].is_check() and not (j and boards[j - 1].is_capture(moves[j - 1]))), i)
        out.append((ph, got))
    return out


# ------------------------------------------------------------------------------------------------ with the engine
def _levers(b: chess.Board, moves=None) -> list:
    """Pawn moves of the side to move that attack or take an enemy pawn: [(move, 'push' | 'take', [pawns])]."""
    out = []
    for m in moves if moves is not None else b.legal_moves:
        if b.piece_type_at(m.from_square) != chess.PAWN or m.promotion:
            continue
        if b.is_capture(m):
            if b.is_en_passant(m) or b.piece_type_at(m.to_square) == chess.PAWN:
                out.append((m, "take", [m.to_square]))
            continue
        hit = [p for p in chess.SquareSet(chess.BB_PAWN_ATTACKS[b.turn][m.to_square]) if b.piece_at(p) == chess.Piece(chess.PAWN, not b.turn)]
        if hit:
            out.append((m, "push", hit))
    return out


def _wp(line, turn: bool) -> dict:
    from .review import ev
    return ev(line, turn)


def _holds(d: dict, c: bool, hops: list) -> dict | None:
    """What happened when side c played these moves one after another against the best replies (`playout`): {"pre": its other moves
    that had to come first}, or None when it did not work. While the tests run, a way that was not tried yet is noted and taken as
    good; reviews made before these tests existed show what they have."""
    if "held" not in d:
        return dict(pre=[])
    k = KEY[c] + ":" + ",".join(hops)
    if k not in d["held"] and d.get("ask") is not None:
        d["ask"][k] = (c, hops)
        return dict(pre=[])
    return d["held"].get(k)


def _hops(path: list) -> list:
    return [sn(a) + sn(t) for a, t in zip(path, path[1:])]


def _try(pool, b: chess.Board, d: dict, mp: dict | None, nodes: int) -> None:
    """Every way that the card would name is played out; what fails makes room for the next choice, so this is repeated."""
    d["held"], after = {}, []                                  # after: the board after the best move, and after another one that is as good
    top = [z for z in d["lines"] if z["fen"] == b.fen() and z["pv"]]
    for z in top[:2]:
        if z is not top[0] and (z.get("cp") is None or top[0].get("cp") is None or abs(z["cp"] - top[0]["cp"]) > 40):
            continue
        x = b.copy(stack=False)
        x.push(chess.Move.from_uci(z["pv"][0]))
        if not x.is_game_over():
            after.append(x.fen())
    for _ in range(4):
        d["ask"] = {}
        for c in (True, False):
            sts = steps(b, d, c)
            breaks(b, d, c)
            _outposts(b, d, mp, c)
            _good_trade(b, d, c, (_weak(b, d, mp, c, sts) or [None] * 4)[3])
        todo, d["ask"] = d["ask"], None
        if not todo:
            break
        jobs = [dict(fen=f, c=c, want=hops, key=k) for k, (c, hops) in todo.items() for f in ([b.fen()] if c == b.turn else after)]
        got = PO.play(pool, jobs, nodes, plies=2 * max(len(h) for _, h in todo.values()) + 5) if after else []
        for j, r in zip(jobs, got):
            k, c, hops, ok = j["key"], j["c"], j["want"], None
            if k in d["held"] and d["held"][k] is None:
                continue                                       # it failed against the other good answer
            if all(h in r["held"] for h in hops):
                x, pre = chess.Board(j["fen"]), []
                for u in r["line"]:
                    m = chess.Move.from_uci(u)
                    if u == hops[-1] and x.turn == c:
                        break
                    if x.turn == c and u not in hops:
                        pre.append(x.san(m))
                    x.push(m)
                ok = d["held"].get(k) or dict(pre=pre)
            d["held"][k] = ok
        for k in todo:
            d["held"].setdefault(k, None)
    d.pop("ask", None)
    # what does not work at once can still be the right aim: is the position better with the piece already there?
    ways = [(c, e["path"]) for c in (True, False) for e in steps(b, d, c, 6, True) if e.get("later") and not e["castle"]]
    base = {c: _null(b, not c) for c in (True, False)}
    ask = {}
    for c, path in ways:
        x = b.copy(stack=False)
        x.set_piece_at(path[-1], x.remove_piece_at(path[0]))
        f = _null(x, not c)
        if f and base[c]:
            ask[KEY[c] + ":" + ",".join(_hops(path))] = (c, f)
    fens = list(dict.fromkeys([f for _, f in ask.values()] + [f for f in base.values() if f]))
    got = dict(zip(fens, pool.analyse(fens, nodes=nodes))) if ask else {}
    cp = lambda f: (r.best.cp if r.best.mate is None else 3000 if r.best.mate > 0 else -3000) if (r := got.get(f)) and r.best else None
    d["aims"] = {k: cp(base[c]) - cp(f) for k, (c, f) in ask.items() if cp(f) is not None and cp(base[c]) is not None}


def skip_turn(pool, b: chess.Board, nodes: int) -> dict | None:
    """What the side that is not to move would do if it were its turn: the threat in this position. {cp (White's view), mate, pv}"""
    f = None if b.is_check() else _null(b, not b.turn)
    r = pool.analyse([f], nodes=nodes)[0] if f else None
    return dict(fen=f, pv=r.best.pv[:6], **_wp(r.best, not b.turn)) if r and r.best and r.best.pv else None


def _null(b: chess.Board, turn: bool) -> str | None:
    """The position with this side to move, or None when that is not a legal position."""
    x = b.copy(stack=False)
    x.turn, x.ep_square = turn, None
    x.castling_rights = x.clean_castling_rights()
    return x.fen() if x.is_valid() else None


def test(pool, boards: list, at: list, maps: list, nodes: int, play: int = 50_000) -> list:
    """The raw numbers for every spot of `spots` (see `write`). play: nodes per move when a plan is played out."""
    from .review import extend_lines
    out = []
    for ph, i in at:
        b = boards[i]
        d = dict(phase=ph, at=i, lines=[], breaks=dict(white=[], black=[]), trades=[], walks=[])
        first = pool.analyse([b.fen()], nodes=4 * nodes, multipv=4)[0]
        if not first.lines or not first.lines[0].pv:
            continue
        p1 = b.copy(stack=False)
        p1.push(chess.Move.from_uci(first.lines[0].pv[0]))
        second = pool.analyse([p1.fen()], nodes=4 * nodes, multipv=4)[0] if not p1.is_game_over() else None
        both = [(b, first), (p1, second)]
        todo = [(ln, x.fen()) for x, r in both if r for ln in r.lines[:3]]
        extend_lines(pool, [z[0] for z in todo], [z[1] for z in todo], nodes, target=14)
        for x, r in both:
            for ln in (r.lines if r else []):
                d["lines"].append(dict(fen=x.fen(), pv=ln.pv[:14], **_wp(ln, x.turn)))
        # every pawn break, played at once
        jobs = []
        for x, r in both:
            if not r or x.is_check():
                continue
            for m, kind, hit in _levers(x):
                a = x.copy(stack=False)
                a.push(m)
                if not a.is_game_over():
                    jobs.append((x, r, m, kind, hit, a.fen()))
        # the pieces that could be traded: each side's two least useful minor pieces (rooks when there are none)
        base = pool.analyse([b.fen()], nodes=2 * nodes)[0]
        mp = maps[i]
        tr = []
        for c in (True, False):
            for s in weakest(b, mp, c)[:2]:
                for e in SM.pieces(b, king=False):
                    if b.color_at(e) != c and SM.NOMINAL[b.piece_type_at(e)] == SM.NOMINAL[b.piece_type_at(s)]:
                        x = b.copy(stack=False)
                        x.remove_piece_at(s)
                        x.remove_piece_at(e)
                        x.castling_rights = x.clean_castling_rights()
                        x.ep_square = None
                        # taking both off at once can leave another piece en prise (the line that guarded it is gone):
                        # then the number measures a free capture, not the trade, so such a trade is not measured
                        loose = lambda y: {q for q in SM.pieces(y, king=False) if y.piece_type_at(q) != chess.PAWN
                                           and y.is_attacked_by(not y.color_at(q), q) and not y.is_attacked_by(y.color_at(q), q)}
                        y = x.copy(stack=False)
                        y.turn = not y.turn                  # the same trade with the other side to move
                        if x.is_valid() and y.is_valid() and not (loose(x) - loose(b)):
                            tr.append((s, e, x.fen(), y.fen()))
        fens = list(dict.fromkeys([j[-1] for j in jobs] + [t[2] for t in tr] + [t[3] for t in tr]))
        got = dict(zip(fens, pool.analyse(fens, nodes=nodes))) if fens else {}
        for x, r, m, kind, hit, f in jobs:
            z = got.get(f)
            if not z or not z.best:
                continue
            sg = 1 if x.turn else -1
            w0, w1 = _wp(r.best, x.turn), _wp(z.best, not x.turn)
            c0, c1 = w0.get("cp"), w1.get("cp")
            d["breaks"][KEY[x.turn]].append(dict(uci=m.uci(), san=x.san(m), kind=kind, hit=[sn(h) for h in hit], fen=x.fen(),
                                                 loss=round(max(0.0, sg * (w0["wp"] - w1["wp"])), 1), cp=None if c0 is None or c1 is None else sg * (c0 - c1),
                                                 reply=z.best.pv[:6]))
        for s, e, f, f2 in tr:
            z, z2 = got.get(f), got.get(f2)
            if b.piece_type_at(s) == b.piece_type_at(e) == chess.BISHOP and (chess.square_rank(s) + chess.square_file(s) + chess.square_rank(e) + chess.square_file(e)) % 2:
                continue                                       # bishops of opposite colours never meet
            if z and z.best and z2 and z2.best and base.best and base.best.cp is not None and z.best.cp is not None and z2.best.cp is not None:
                sg = 1 if b.turn == b.color_at(s) else -1
                # who moves first after taking them off changes a lot (a piece left loose); count the less favourable one,
                # so the advice measures the trade and not a free capture
                d["trades"].append(dict(give=sn(s), get=sn(e), gain=min(sg * (z.best.cp - base.best.cp), sg * (-z2.best.cp - base.best.cp))))
        # what the most valuable pieces hold: the opponent's best move if they were not there
        duty = []
        for c in (True, False):
            for s in sorted((s for s in SM.pieces(b, king=False) if b.color_at(s) == c and (SM.value(mp, s) or 0) >= SM.NOMINAL[b.piece_type_at(s)]), key=lambda s: -SM.value(mp, s) / SM.NOMINAL[b.piece_type_at(s)])[:3]:
                x = b.copy(stack=False)
                x.remove_piece_at(s)
                f = _null(x, not c)
                if f:
                    duty.append((s, f))
        for (s, f), r in zip(duty, pool.analyse([f for _, f in duty], nodes=nodes) if duty else []):
            if r and r.best and r.best.pv:
                d.setdefault("duty", {})[sn(s)] = chess.Board(f).san(chess.Move.from_uci(r.best.pv[0]))
        # better squares of the pieces: the map proposes, a real search decides
        items = []
        for c in (True, False):
            weak = weakest(b, mp, c)[:1]
            for s in SM.pieces(b):
                if b.color_at(s) != c:
                    continue
                top = sorted(((g, -len(p), t) for t, p in SM.reach(b, s, 3).items() if (g := SM.gain(mp, s, t)) is not None and g >= 0.3), reverse=True)[:3]
                if top or s in weak:
                    items.append((b, s, [t for _, _, t in top]))
        for (_, s, _), g in zip(items, SM.verify(pool, items, nodes)):
            d["walks"].append(dict(sq=sn(s), to={sn(t): v for t, v in g.items() if t != s}))
        d["null"] = skip_turn(pool, b, 2 * nodes)
        if d["lines"][0].get("mate") is None:
            _try(pool, b, d, mp, play)
        out.append(d)
    return out


def weakest(b: chess.Board, mp: dict | None, c: bool) -> list:
    """Pieces of colour c from the least useful on: worth now, plus half of what its best square within three moves would add.
    Minor pieces only; rooks when there are none. A piece that is attacked and hangs is a tactical matter, not a weak piece."""
    if not mp:
        return []
    from .tactic_words import see_square
    own = [s for s in SM.pieces(b, king=False) if b.color_at(s) == c and SM.value(mp, s) is not None and see_square(b, s, not c) <= 0]
    grp = [s for s in own if b.piece_type_at(s) in MINOR] or [s for s in own if b.piece_type_at(s) == chess.ROOK]
    score = {}
    for s in grp:
        x = SM.best_square(b, mp, s)
        score[s] = (SM.value(mp, s) + (x[1] if x else 0) / 2) / SM.NOMINAL[b.piece_type_at(s)]
    return sorted(grp, key=lambda s: score[s])


# ------------------------------------------------------------------------------------------------ pawn structure
def _names(ps: list) -> str:
    ps = [sn(p) for p in ps]
    return " and ".join([", ".join(ps[:-1]), ps[-1]] if len(ps) > 1 else ps)


def weak_pawns(b: chess.Board, c: bool) -> list:
    """[(pawn, kind)]: isolated or backward pawns of colour c that no pawn can protect, on a file the enemy can use, doubled
    ones after them. Passed pawns are assets and not listed."""
    w = ST.weak_pawns(b, c)
    foe = {fl(p) for p in b.pieces(chess.PAWN, not c)}
    out = [(p, "isolated") for p in w["isolated"] if not _passed(b, p)]
    out += [(p, "backward") for p in w["backward"] if not _passed(b, p) and fl(p) not in {f for f in foe if any(fl(q) == f and _rk(q, not c) < _rk(p, not c) for q in b.pieces(chess.PAWN, not c))}]
    seen = {p for p, _ in out}
    out += [(p, "doubled") for p in w["doubled"] if p not in seen and not _passed(b, p)]
    out.sort(key=lambda z: ({"isolated": 0, "backward": 0, "doubled": 1}[z[1]], abs(fl(z[0]) - 3.5)))
    return out


def _more(b: chess.Board, c: bool) -> str:
    """What c has more: 'a pawn up', 'a rook for a bishop up' ... as words for a sentence."""
    up, dn = [], []
    for t in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN):
        n = len(b.pieces(t, c)) - len(b.pieces(t, not c))
        (up if n > 0 else dn).extend([f"{'a' if abs(n) == 1 else ['', '', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight'][min(8, abs(n))]} {PN[t]}{'s' if abs(n) > 1 else ''}"] if n else [])
    j = lambda x: " and ".join([", ".join(x[:-1]), x[-1]] if len(x) > 1 else x)
    return (f"{j(up)} for {j(dn)}" if dn else f"{j(up)} more") if up else ""


def centre(b: chess.Board) -> tuple[str, str]:
    """(kind, sentence) for the four centre files c to f."""
    wp, bp = b.pieces(chess.PAWN, True), b.pieces(chess.PAWN, False)
    lock = [p for p in wp if 2 <= fl(p) <= 5 and p + 8 in bp]
    ten = [(p, q) for p in wp for q in chess.SquareSet(chess.BB_PAWN_ATTACKS[True][p]) if q in bp and 2 <= fl(p) <= 5 and 2 <= fl(q) <= 5]
    openf = [f for f in (3, 4) if not any(fl(p) == f for p in wp | bp)]
    if len(openf) == 2:
        return "open", "The centre is open: there are no pawns on the d- and e-file, so active pieces and a safe king count for more than pawn moves"
    if ten:
        p, q = min(ten, key=lambda z: abs(fl(z[0]) - 3.5) + abs(fl(z[1]) - 3.5))
        return "tension", f"There is tension in the centre: the pawns on {sn(p)} and {sn(q)} can take each other, and who takes first decides which lines open"
    if len(lock) >= 2 and not openf:
        lock.sort(key=lambda p: abs(fl(p) - 3.5))
        return "closed", f"The centre is closed: the pawns on {_names(lock[:2])} are blocked by those on {_names([p + 8 for p in lock[:2]])}, so the play moves to the wings and there is time to regroup pieces"
    if openf:
        f = chess.FILE_NAMES[openf[0]]
        on = [SIDE[c] for c in (True, False) if any(fl(q) == openf[0] for q in b.pieces(chess.ROOK, c))]
        if on:
            return "file", f"The {f}-file is open, and " + (f"{on[0]} already has a rook on it" if len(on) == 1 else "both sides already have a rook on it")
        return "file", f"The {f}-file is open: whoever puts the rooks on it first gets the more active game"
    half = {c: [f for f in range(2, 6) if not any(fl(p) == f for p in b.pieces(chess.PAWN, c)) and any(fl(p) == f for p in b.pieces(chess.PAWN, not c))] for c in (True, False)}
    if half[True] or half[False]:
        t = [f"{SIDE[c]} has the half-open {chess.FILE_NAMES[half[c][0]]}-file" for c in (True, False) if half[c]]
        return "half", " and ".join(t) + (": the rooks belong there" if len(t) == 1 else ": that is where the rooks belong")
    if lock:
        return "firm", f"The centre is fixed on the {chess.FILE_NAMES[fl(lock[0])]}-file ({sn(lock[0])} against {sn(lock[0] + 8)}); a pawn move next to it is needed to open lines"
    return "fluid", "The centre pawns have not met yet: both sides can still choose between keeping it closed and opening it"


def structure(b: chess.Board, phase: str) -> dict:
    """{name, text}: the pawn structure in words."""
    nm = ST.named_structures(b)
    if nm and centre(b)[0] == "tension" and re.search(r"\b(locked|closed|blocked)\b", nm[0]["summary"]):
        nm = []                                                # the pawns can still take each other: nothing is closed yet
    name, s = "", []
    if nm:
        name = nm[0]["name"]
        t = nm[0]["summary"]
        s.append((ST._mirror_text(t) if nm[0]["owner"] == "Black" else t).rstrip("."))
    kind, t = centre(b)
    if b.occupied & ~(b.kings | b.pawns) and (not nm or kind in ("open", "tension")):      # with only kings and pawns the centre is no subject
        s.append(t)
    for c in (True, False):
        pas = sorted((p for p in b.pieces(chess.PAWN, c) if _passed(b, p) and (_rk(p, c) >= 4 or phase == "endgame")), key=lambda p: -_rk(p, c))
        if pas:
            s.append(f"{SIDE[c]} has {'a passed pawn' if len(pas) == 1 else 'passed pawns'} on {_names(pas[:2])}")
    for c in (True, False):
        w = [z for z in weak_pawns(b, c) if (phase == "endgame" or fl(z[0]) not in (0, 7)) and not (nm and f"pawn on {sn(z[0])}" in s[0])]        # the structure's own text says it
        if w:
            k = w[0][1]
            same = [p for p, z in w if z == k][:2]
            if k == "doubled":
                f = {fl(p) for p in same}
                s.append(f"{SIDE[c]} has doubled pawns on the {chess.FILE_NAMES[min(f)]}-file")
            else:
                s.append(f"{SIDE[c]}'s pawn{'s' if len(same) > 1 else ''} on {_names(same)} {'are' if len(same) > 1 else 'is'} {k}: no pawn can protect {'them' if len(same) > 1 else 'it'}, so {'they are targets' if len(same) > 1 else 'it is a target'}")
    if phase == "endgame" or not (b.pieces(chess.QUEEN, True) or b.pieces(chess.QUEEN, False)):
        t, h = [], []
        for c in (True, False):
            t += [f"{SIDE[c]} has {m['own']} pawns against {m['opp']} {'in the centre' if m['wing'] == 'centre' else 'on the ' + m['wing']}" for m in ST.majorities(b, c) if m["opp"]]
            z = ST.held(b, c)
            if z:
                h.append(f"{SIDE[c]}'s {z['own']} pawns against {z['opp']} on the {z['wing']} are no real majority: {SIDE[not c]}'s pawn on {sn(z['by'])} helps to hold them")
        if t:
            s.append(" and ".join(t) + ": there a passed pawn can be made")
        s += h
    if not b.pieces(chess.ROOK, True) and not b.pieces(chess.ROOK, False):      # advice for rooks needs a rook
        s = [z for z in s if "rook" not in z]
    return dict(name=name, text=". ".join(s) + "." if s else "")


# ------------------------------------------------------------------------------------------------ one side's plan
def _good_lines(d: dict, slack: float = 4.0) -> list:
    """The engine's lines from this position in which the side to move is not worse off than in the best one: [(boards, moves)]."""
    out = []
    for f in dict.fromkeys(z["fen"] for z in d["lines"]):
        ls = [z for z in d["lines"] if z["fen"] == f]
        turn = " w " in f
        w = lambda z: z["wp"] if turn else 100 - z["wp"]
        top = max(w(z) for z in ls)
        for z in ls:
            if top - w(z) > slack:
                continue
            x, seq = chess.Board(f), []
            for u in z["pv"]:
                m = chess.Move.from_uci(u)
                if m not in x.legal_moves:
                    break
                seq.append((x.copy(stack=False), m))
                x.push(m)
            out.append(seq)
    return out


def breaks(b: chess.Board, d: dict, c: bool) -> list:
    """The pawn breaks of side c, the most important first: {to, frm, san, hit, now (loss), when, before, votes, kind}."""
    out: dict = {}
    for z in d["breaks"][KEY[c]]:
        m = chess.Move.from_uci(z["uci"])
        out[(m.from_square, m.to_square)] = dict(frm=m.from_square, to=m.to_square, san=z["san"], hit=z["hit"], kind=z["kind"], loss=z["loss"], cp=z["cp"],
                                                 fen=z["fen"], reply=z["reply"], votes=0, before=None, first=False)
    seqs = _good_lines(d)
    for seq in seqs:
        own, seen = [], set()
        for k, (x, m) in enumerate(seq):
            if x.turn != c:
                continue
            lv = _levers(x, [m])
            if lv:
                _, kind, hit = lv[0]
                start = m.from_square                            # the pawn may have taken a step first: find where it stands now
                for y, mm in reversed([z for z in seq[:k] if z[0].turn == c]):
                    if mm.to_square == start and y.piece_type_at(mm.from_square) == chess.PAWN:
                        start = mm.from_square
                if b.piece_at(start) == chess.Piece(chess.PAWN, c) and (kind == "take" or fl(start) == fl(m.to_square)):
                    e = out.setdefault((start, m.to_square), dict(frm=start, to=m.to_square, san=x.san(m), hit=[sn(h) for h in hit], kind=kind, loss=None, cp=None,
                                                                 fen=None, reply=[], votes=0, before=None, first=False))
                    if (start, m.to_square) not in seen:
                        seen.add((start, m.to_square))
                        e["votes"] += 1
                        if e["before"] is None:
                            e["before"] = [mm.uci() for y, mm in seq[:k] if y.turn == c and not y.is_capture(mm) and not y.is_check()]
                        e["first"] = e["first"] or not own and k <= 1
            own.append(m)
    named = {p["to"] for p in ST.analyse(b)["plans"][c] if p["kind"] == "break" and p.get("to") and not p["source"].startswith("generic")}
    rows = []
    for e in out.values():
        e["hit"] = [h for h in e["hit"] if b.piece_at(chess.parse_square(h)) == chess.Piece(chess.PAWN, not c)]
        if not e["hit"] or e["kind"] == "take" and (e["votes"] < 2 or fl(e["to"]) in (0, 1, 6, 7)):
            continue
        w = 2.5 * (sn(e["to"]) in named) + 1.2 * min(e["votes"], 4) + (2 if e["loss"] is not None and e["loss"] <= 2 else 0) - (1.5 if e["loss"] is not None and e["loss"] > 8 and not e["votes"] else 0)
        w += {3: 0.6, 4: 0.6, 2: 0.4, 5: 0.4}.get(fl(e["to"]), 0) + (0.5 if e["kind"] == "push" else 0)
        rows.append((w, e))
    rows.sort(key=lambda z: -z[0])
    out, late = [], []
    for w, e in rows:
        if w < 1.8 or len(out) == 2:
            break
        way = _pawn_way(e["frm"], e["to"], c)
        if e["kind"] == "push" and not PO.possible(b, [(way, False, False)], c):
            continue
        got = _holds(d, c, _hops(way))
        if got is None and e["before"]:                        # not at once: with the preparation of the engine's line?
            prep = [u for u in e["before"] if u[:2] != sn(way[0])][-2:]
            got = _holds(d, c, prep + _hops(way)) if prep else None
            e["prep"] = prep
        if got is not None:
            e["pre"] = got["pre"]
            out.append(e)
        elif sn(e["to"]) in named and e["loss"] is not None and e["kind"] == "push" and len(way) == 2:
            late.append({**e, "late": True})
    return out or late[:1]


def _pawn_way(a: int, t: int, c: bool) -> list:
    """The squares a pawn goes over from a to t."""
    if fl(a) != fl(t):
        return [a, t]
    way, up = [a], 8 if c else -8
    while way[-1] != t:
        s = way[-1]
        way.append(s + (2 * up if _rk(s, c) == 2 and abs(t - s) >= 16 else up))
    return way


def _opens(b: chess.Board, e: dict, c: bool) -> str:
    """What the break does for the pieces: a file for the rooks or a diagonal for a bishop (checked on the board)."""
    x = b.copy(stack=False)
    if x.piece_at(e["frm"]) is None:
        return ""
    x.remove_piece_at(e["frm"])
    for s in b.pieces(chess.BISHOP, c):
        if len(x.attacks(s)) >= len(b.attacks(s)) + 2:
            return f"it gives the bishop on {sn(s)} a diagonal"
    f = fl(e["frm"])
    if not any(fl(p) == f for p in x.pieces(chess.PAWN, c)) and b.pieces(chess.ROOK, c):
        half = any(fl(p) == f and sn(p) not in e["hit"] for p in b.pieces(chess.PAWN, not c))
        return f"it gives the rooks the half-open {chess.FILE_NAMES[f]}-file" if half and e["kind"] != "push" else "" if half else f"when the pawns are traded the {chess.FILE_NAMES[f]}-file opens for the rooks"
    return ""


def _ready(e: dict) -> bool:
    """It costs nothing to play it now: in the test of all breaks, and when it was played out."""
    return e["loss"] is not None and e["loss"] <= 2 and (e["cp"] is None or e["cp"] <= 25) and not e.get("pre") and not e.get("prep") and not e.get("late")


def _break_text(b: chess.Board, e: dict, c: bool) -> str:
    mv = f"{sn(e['frm'])}-{sn(e['to'])}" if e["kind"] == "push" else e["san"]
    does = f"it attacks the pawn{'s' if len(e['hit']) > 1 else ''} on {' and '.join(e['hit'])}" if e["kind"] == "push" else f"it takes the pawn on {e['hit'][0]}"
    more = _opens(b, e, c)
    t = f"{mv}: {does}" + (f", and {more}" if more else "")
    if _ready(e):
        return t + (". It can be played at once" + (" and is the engine's first choice" if e["first"] and not e["before"] else "") )
    if e.get("late"):
        x = chess.Board(e["fen"])
        m = next((m for m in x.legal_moves if x.san(m) == e["san"]), None)
        a = x.copy(stack=False)
        a.push(m)
        r = chess.Move.from_uci(e["reply"][0]) if e["reply"] else None
        ans = a.san(r) if r and r in a.legal_moves else ""
        first = ""                                             # the best move of the other side that was played before it in the test
        for z in b.legal_moves if x.turn != b.turn else []:
            y = b.copy(stack=False)
            y.push(z)
            if y.board_fen() == x.board_fen():
                first = b.san(z)
        when = f"after {first} {e['san']}" if first else "now"
        return t + ". It is the break this structure asks for, but not yet" + (f": {when} {ans} is a good answer" if ans else "")
    pre, last, x = list(e.get("pre") or []), {}, b.copy(stack=False)
    for u in e.get("prep") or []:
        m = chess.Move.from_uci(u)
        if x.color_at(m.from_square) == c:
            pre.append("castle" if x.piece_type_at(m.from_square) == chess.KING and chess.square_distance(m.from_square, m.to_square) > 1
                       else ("" if x.piece_type_at(m.from_square) == chess.PAWN else chess.piece_symbol(x.piece_type_at(m.from_square)).upper()) + sn(m.to_square))
            x.set_piece_at(m.to_square, x.remove_piece_at(m.from_square))
    for m in pre:                                              # one move per piece: a piece that goes on is named where it ends
        last[m[0] if m[0] in "NBRQKO" else m] = m
    pre = list(last.values())[:2]
    return t + (". A longer plan, for when nothing urgent is going on" if e.get("aim") else f". First {' and '.join(pre)}, then the break" if pre else ". It can follow in the next moves")


def steps(b: chess.Board, d: dict, c: bool, most: int = 3, every: bool = False) -> list:
    """What side c wants to play: where its pieces go in the engine's lines, the wishes that come back in several lines first.
    [{piece, frm, to, path, why, votes, castle, later}]. later: it fails when it is played now, but the piece stands well there
    (every=True: whether it does or not, for the test itself)."""
    from .follow import short
    from .plan_windows import _reason
    got: dict = {}
    seqs = _good_lines(d)
    now = {(m.from_square, m.to_square) for seq in seqs[:1] for x, m in seq[:2] if x.turn == c}
    for n, seq in enumerate(seqs):
        here, dest, cap, when = {}, {}, set(), {}
        for k, (x, m) in enumerate(seq):
            o = here.pop(m.from_square, m.from_square)
            if x.is_check() and x.turn == c:
                break                                          # forced from here on
            if x.is_castling(m):
                if x.turn == c:
                    got.setdefault(("castle", m.to_square), dict(castle=True, frm=m.from_square, to=m.to_square, path=[m.from_square, m.to_square], why="the king gets safe and the rook comes into play", w=4.5, votes=set(), at=n, ply=k, piece=chess.KING, san=x.san(m)))["votes"].add(n)
                continue
            here[m.to_square] = o
            if x.turn != c:
                continue
            if x.is_capture(m):
                cap.add(o)
                dest.pop(o, None)
                continue
            dest.setdefault(o, [o]).append(m.to_square)
            when.setdefault(o, k)
        for o, path in dest.items():
            t = path[-1]
            pc = b.piece_at(o)
            if o in cap or t == o or pc is None or pc.color != c or b.piece_at(t) and b.color_at(t) == c and t not in dest:
                continue
            p = []
            for s in path:
                p = p[:p.index(s) + 1] if s in p else p + [s]
            if len(p) > (3 if pc.piece_type != chess.KNIGHT else 4):
                continue                                       # a tour through a long line is no plan
            p = short(b, p)
            e = got.setdefault((o, t), dict(castle=False, frm=o, to=t, path=p, why="", w=0, votes=set(), at=n, ply=when[o], piece=pc.piece_type))
            e["votes"].add(n)
    out = []
    for e in got.values():
        if not e["castle"]:
            r, w = _reason(b, e["frm"], e["to"], c) if b.piece_at(e["to"]) is None or b.color_at(e["to"]) == c else ("", 0)
            if e["piece"] != chess.PAWN:
                y = SM.why(b, e["frm"], e["to"], lasting=(e["frm"], e["to"]) not in now) if b.piece_at(e["to"]) is None else []
                if y and (not r or y[0][0] > w):
                    r, w = "there " + y[0][1], y[0][0]
            if not r:
                continue
            e["why"], e["w"] = r, w
        e["votes"] = len(e["votes"])
        out.append(e)
    out.sort(key=lambda e: (-(e["votes"] * 1.5 + e["w"] + (2.5 if e["at"] == 0 else 0)), e["at"]))
    keep, used, said = [], set(), set()
    for e in out:
        ways = [(z["path"], False, z["castle"]) for z in keep if not z.get("later")] + [(e["path"], False, e["castle"])]
        if e["frm"] in used or e["why"] in said or len(PO.possible(b, ways, c)) < len(ways):
            continue
        if _holds(d, c, _hops(e["path"])) is None:
            if not (every or e["castle"] or d.get("aims", {}).get(KEY[c] + ":" + ",".join(_hops(e["path"])), 0) >= 25):
                continue
            e["later"] = True
        used.add(e["frm"])
        said.add(e["why"])
        keep.append(e)
        if len(keep) == most:
            break
    return sorted(keep, key=lambda e: (bool(e.get("later")), e["at"] > 0, e["ply"]))


def _outposts(b: chess.Board, d: dict, mp: dict | None, c: bool) -> list:
    """[(square, sentence, arrows)], the useful ones first."""
    prot = ST.outposts(b, c)
    holes = [s for s in chess.SQUARES if 5 <= _rk(s, c) <= 6 and 1 <= fl(s) <= 6 and s not in prot and not SM.chasers(b, s, c) and b.piece_type_at(s) != chess.PAWN
             and not any(b.piece_type_at(a) == chess.PAWN for a in b.attackers(not c, s))]
    ver = {(w["sq"], t): v for w in d["walks"] for t, v in w["to"].items()}
    out = []
    for s in prot + holes:
        pc = b.piece_at(s)
        tail = f"no {'black' if c else 'white'} pawn can attack it" + (" and a pawn protects it" if s in prot else "")
        if pc and pc.color == c and pc.piece_type in MINOR:
            out.append((6 + (s in prot), s, f"{sn(s)}: the {PN[pc.piece_type]} already stands there; {tail}", []))
            continue
        if pc:
            continue
        best = None
        for q in b.pieces(chess.KNIGHT, c) | b.pieces(chess.BISHOP, c):
            p = SM.reach(b, q, 3).get(s)
            g = SM.gain(mp, q, s)
            v = ver.get((sn(q), sn(s)))
            if not p or g is None or g < 0.2 or (v is not None and v < 20):
                continue
            k = (g + (0.5 if b.piece_type_at(q) == chess.KNIGHT else 0) - 0.35 * (len(p) - 2) + (0.5 if v is not None else 0), q, p, g)
            if best is None or k > best:
                best = k
        if best:
            _, q, p, g = best
            n = len(p) - 1
            now, there = SM.value(mp, q), None
            if now is not None:
                there = round(now + g, 1)
            out.append((4 + best[0] + 1.5 * (s in prot), s, f"{sn(s)}: {tail}; the {PN[b.piece_type_at(q)]} on {sn(q)} gets there in {['one move', 'two moves', 'three moves'][n - 1]}"
                        + (f" ({'-'.join(sn(z) for z in p[1:])})" if n > 1 else ""),
                        [(a, z) for a, z in zip(p, p[1:])]))
    out.sort(key=lambda z: -z[0])
    seen, keep = set(), []
    for w, s, t, ar in out:
        k = ar[0][0] if ar else s
        if k in seen:
            continue
        if ar and _holds(d, c, [sn(a) + sn(z) for a, z in ar]) is None:
            if s not in prot or any(x == s for x, _, _ in keep):
                continue                                       # a square nobody can use now
            t, ar = f"{t.split('; the ')[0]}, but it is too early to go there", []
        seen.add(k)
        keep.append((s, t, ar))
        if len(keep) == 2:
            break
    return keep


def where(b: chess.Board, d: dict, c: bool, phase: str, brk: list, posts: list, castles: bool = False) -> tuple:
    """([wing], [reasons]) for side c."""
    foe, w = not c, {k: [] for k in WINGS}
    ek, ok = b.king(foe), b.king(c)
    ez, oz = wing(ek), wing(ok)
    queens = bool(b.pieces(chess.QUEEN, c))
    if queens:
        ring = chess.SquareSet(chess.BB_KING_ATTACKS[ek])
        aim = {a for s in ring for a in b.attackers(c, s) if b.piece_type_at(a) not in (chess.PAWN, chess.KING)}
        if ez == "centre" and _rk(ek, foe) <= 2 and not castles:
            w["centre"].append((3, f"{SIDE[foe]}'s king, which is still in the middle"))
        elif ez != oz and _storm(b, c):
            ps = _storm(b, c)
            w[ez].append((3 + 0.5 * len(ps), f"the king on {sn(ek)}, where the pawn{'s' if len(ps) > 1 else ''} on {_names(ps)} {'are' if len(ps) > 1 else 'is'} already on the way"))
        elif ez != "centre" and oz != "centre" and ez != oz:
            w[ez].append((3.5, "the enemy king, with a pawn storm because the kings are on opposite wings"))
        elif ez != "centre" and len(aim) >= 2:
            w[ez].append((1.2 + 0.6 * len(aim), f"the enemy king, at which {['', '', 'two', 'three', 'four', 'five', 'six', 'seven'][min(7, len(aim))]} pieces already aim"))
    for p, k in weak_pawns(b, foe)[:3]:
        if k != "doubled" and (fl(p) not in (0, 7) or phase == "endgame"):
            w[wing(p)].append((2.2, f"the {k} pawn on {sn(p)}"))
    for ch in ST.chains(b, c):
        z = "kingside" if ch["points"] == "kingside" else "queenside"
        if _rk(ch["head"], c) >= 5 and sum(b.piece_type_at(q) == chess.PAWN for q in b.attackers(c, ch["head"])) == 1:
            w[z].append((2.2, f"the pawn chain {sn(ch['base'])}-{sn(ch['head'])}, which points there and gives space"))
            break
    end = phase == "endgame" or not b.queens
    for m in ST.majorities(b, c):
        if m["opp"] and (end or m["own"] - m["opp"] >= 2) and not any(_passed(b, p) and wing(p) == m["wing"] for p in b.pieces(chess.PAWN, c)):      # the passed pawn says it already
            w[m["wing"]].append((2.4 if end else 1.2, f"the majority of {HOW.NUM[m['own']]} pawns against {HOW.NUM[m['opp']]}"))
    if b.pieces(chess.ROOK, c):
        for f in range(8):
            if any(fl(p) == f for p in b.pieces(chess.PAWN, c)):
                continue
            op = not any(fl(p) == f for p in b.pieces(chess.PAWN, foe))
            z = next(k for k, fs in WINGS.items() if f in fs)
            w[z].append((1.3 if op else 1.0, f"the {'open' if op else 'half-open'} {chess.FILE_NAMES[f]}-file for the rooks"))
    for p in b.pieces(chess.PAWN, c):
        if _passed(b, p):
            w[wing(p)].append((3 if end else 1.6, f"the passed pawn on {sn(p)}"))
    if brk and not brk[0].get("late"):                         # a break that does not work yet is no reason to play there
        e = brk[0]
        w[wing(e["to"])].append((2.4, f"the break {sn(e['frm'])}-{sn(e['to'])}" if e["kind"] == "push" else f"the break {e['san']}"))
    if posts:
        w[wing(posts[0][0])].append((1.0, f"the outpost on {sn(posts[0][0])}"))
    # what the engine really does there: only used to weigh the wings
    act = {k: 0.0 for k in WINGS}
    for seq in _good_lines(d)[:6]:
        for x, m in seq:
            if x.turn == c and not x.is_check() and not x.is_castling(m) and x.piece_type_at(m.from_square) != chess.KING:
                act[wing(m.to_square)] += 1
    tot = sum(act.values()) or 1
    score = {k: sum(x for x, _ in w[k][:4]) + 4.5 * act[k] / tot for k in WINGS}
    for k in WINGS:
        w[k].sort(key=lambda z: -z[0])
    order = sorted((k for k in WINGS if w[k]), key=lambda k: -score[k])
    if not order:
        return [], []
    top = order[:1] + [k for k in order[1:2] if score[k] >= 0.85 * score[order[0]] and act[k] >= 0.8 * act[order[0]]]
    for k in top:                                              # the break has its own line in the card
        if len(w[k]) > 1:
            w[k] = [z for z in w[k] if not z[1].startswith("the break ")]
    rs = [t for _, t in w[top[0]][:2 if len(top) == 1 else 1]] + ([w[top[1]][0][1]] if len(top) > 1 else [])
    return top, rs


def _storm(b: chess.Board, c: bool) -> list:
    """Pawns of side c that already stand on their fourth rank or further, on the wing where the enemy king has castled."""
    ek = b.king(not c)
    if wing(ek) == "centre" or _rk(ek, not c) > 2:
        return []
    return sorted((p for p in b.pieces(chess.PAWN, c) if wing(p) == wing(ek) and abs(fl(p) - fl(ek)) <= 2 and _rk(p, c) >= 4), key=lambda p: -_rk(p, c))[:2]


def _kings(b: chess.Board, phase: str) -> str:
    """What the places of the two kings mean for the plans; '' when there is nothing special about them."""
    ks = {c: b.king(c) for c in (True, False)}
    if phase == "endgame" and not b.queens:
        far = {c: min(chess.square_distance(ks[c], z) for z in (chess.D4, chess.E4, chess.D5, chess.E5)) for c in ks}
        c = far[True] < far[False]
        if abs(far[True] - far[False]) >= 2:
            return f"{SIDE[c]}'s king on {sn(ks[c])} is already in play and {SIDE[not c]}'s on {sn(ks[not c])} is not. In the endgame the king is a strong piece: bring it to the centre first."
        return ""
    if not b.queens or phase == "endgame":
        return ""
    z = {c: wing(ks[c]) if _rk(ks[c], c) <= 2 else "out" for c in ks}
    out = []
    if {z[True], z[False]} == {"kingside", "queenside"}:
        out.append(f"The kings are on opposite wings (White's on {sn(ks[True])}, Black's on {sn(ks[False])}): both sides can push pawns at the enemy king, and the faster attack wins.")
    for c in (True, False):
        ps = _storm(b, c)
        if ps and z[c] != z[not c]:
            out.append(f"{SIDE[not c]}'s king stands on the wing where {SIDE[c]}'s pawn{'s' if len(ps) > 1 else ''} on {_names(ps)} {'have' if len(ps) > 1 else 'has'} already gone forward.")
    if z[True] == z[False] == "centre" and all(b.has_castling_rights(c) for c in z):
        return f"Both kings are still in the centre ({sn(ks[True])} and {sn(ks[False])}) and can castle."
    for c in (True, False):
        if z[c] == "centre":
            out.append(f"{SIDE[c]}'s king is still on {sn(ks[c])} and can " + ("castle." if b.has_castling_rights(c) else "no longer castle."))
    return " ".join(out)


def _worth(b: chess.Board, mp: dict, s: int) -> str:
    """The number never stands alone: '(worth 2.7, normal is 3)'."""
    return f"(worth {SM.value(mp, s)}, normal is {SM.NOMINAL[b.piece_type_at(s)]})"


def _home(b: chess.Board, s: int) -> bool:
    """A knight or bishop that has not left its first square, or a rook in its corner that is still shut in."""
    p = b.piece_at(s)
    if p and p.piece_type == chess.ROOK and _rk(s, p.color) == 1 and fl(s) in (0, 7):
        return b.has_castling_rights(p.color) or any(fl(q) == fl(s) for q in b.pieces(chess.PAWN, p.color)) and len(b.attacks(s)) <= 4
    return p is not None and s in {(chess.KNIGHT, True): (chess.B1, chess.G1), (chess.KNIGHT, False): (chess.B8, chess.G8),
                                   (chess.BISHOP, True): (chess.C1, chess.F1), (chess.BISHOP, False): (chess.C8, chess.F8)}.get((p.piece_type, p.color), ())


def _duty(b: chess.Board, d: dict, s: int) -> str:
    """What the piece holds: the opponent's best move if it were not there takes something it guards, or mates on such a square."""
    san = (d.get("duty") or {}).get(sn(s))
    if not san:
        return ""
    x = b.copy(stack=False)
    c = x.color_at(s)
    x.remove_piece_at(s)
    x.turn, x.ep_square = not c, None
    x.castling_rights = x.clean_castling_rights()
    try:
        m = x.parse_san(san)
    except ValueError:
        return ""
    t = m.to_square
    shut = s in chess.SquareSet(chess.between(m.from_square, t))
    if not (t in b.attacks(s) or shut) or not (x.is_capture(m) or "#" in san):
        return ""
    y = b.copy(stack=False)                                    # with the piece on the board the same move is no good
    y.turn, y.ep_square = not c, None
    if m in y.legal_moves and "#" not in san:
        from .tactic_words import see_move
        if see_move(y, m) > 0:
            return ""
    line = f"the {chess.FILE_NAMES[fl(t)]}-file" if fl(t) == fl(m.from_square) else "the rank" if t // 8 == m.from_square // 8 else "the diagonal"
    return (f"it closes {line} to {sn(t)}" if shut else f"it guards {sn(t)}") + f"; without it {san} would follow"


def _strong(b: chess.Board, d: dict, mp: dict | None, c: bool) -> tuple | None:
    """(square, sentence, worth) for the piece that does most for its kind, with a reason the board shows. Without a reason only a
    piece that is worth clearly more than usual is named."""
    from .tactic_words import see_square
    best = None
    for s in SM.pieces(b, king=False):
        v = SM.value(mp, s)
        if b.color_at(s) != c or v is None or see_square(b, s, not c) > 0:
            continue
        w = SM.good_at(b, s) or _duty(b, d, s)
        r = v / SM.NOMINAL[b.piece_type_at(s)] - (0.12 if b.piece_type_at(s) == chess.QUEEN else 0) - (0 if w else 0.1)
        if r >= (0.95 if w else 9 if _rk(s, c) == 1 else 1.0) and (best is None or r > best[0]):
            best = (r, s, w, v)
    if not best:                                               # nothing stands out: the one that does most all the same
        own = [(SM.value(mp, s) / SM.NOMINAL[b.piece_type_at(s)] - (0.12 if b.piece_type_at(s) == chess.QUEEN else 0), s) for s in SM.pieces(b, king=False)
               if b.color_at(s) == c and SM.value(mp, s) is not None and see_square(b, s, not c) <= 0 and not _home(b, s)]
        if len(own) < 2:
            return None
        s = max(own)[1]
        return s, f"the {PN[b.piece_type_at(s)]} on {sn(s)} {_worth(b, mp, s)} does the most at the moment", None
    _, s, w, v = best
    return s, f"the {PN[b.piece_type_at(s)]} on {sn(s)} {_worth(b, mp, s)}" + (f": {w}" if w else ""), v


def _offer(b: chess.Board, s: int, e: int, c: bool) -> tuple | None:
    """A square, one or two moves away, from which the piece on s can be traded for the piece on e: (path, already)."""
    if e in b.attacks(s):
        return [s], True
    cand = []
    for t, p in SM.reach(b, s, 2).items():
        x = SM._put(b, s, t)
        if e in x.attacks(t) and (x.attackers(c, t) or not x.attackers(not c, t)):
            cand.append((len(p), t, p))
    return (min(cand)[2], False) if cand else None


def _weak(b: chess.Board, d: dict, mp: dict | None, c: bool, sts: list, best: int | None = None) -> tuple | None:
    """(square, sentence, arrows, the trade it names, is it weak): the least useful piece, and whether to improve or to trade it."""
    ver = {(w["sq"], t): v for w in d["walks"] for t, v in w["to"].items()}
    order = weakest(b, mp, c)
    if len([s for s in SM.pieces(b, king=False) if b.color_at(s) == c]) < 2:
        return None                                            # its only piece is not a weak one
    for s in order[:2]:
        pt, v = b.piece_type_at(s), SM.value(mp, s)
        nominal, home = SM.NOMINAL[pt], _home(b, s)
        if v > nominal * 0.93:
            continue
        back = SM.held_back(b, s)
        go = next((z for z in sts if z["frm"] == s), None)
        head = f"the {PN[pt]} on {sn(s)} {_worth(b, mp, s)}" + (f": {back}" if back else "")
        route = SM.reach(b, s, 3)
        up = [(cp, t, route[t]) for q, x in ver if q == sn(s) and (t := chess.parse_square(x)) in route and (cp := ver[(q, x)]) >= 45 and SM.why(b, s, t, lasting=True) and _holds(d, c, _hops(route[t])) is not None]
        tr = max((t for t in d["trades"] if t["give"] == sn(s)), key=lambda t: t["gain"], default=None)
        swap = f"; otherwise try to trade it {_trade_text(b, d, tr, c)[0]}" if tr and tr["gain"] >= 40 and not home else ""
        if go and go["why"]:
            return s, f"{head}. {'It still has to be developed' if home else 'It gets better'} with {_step(go)}{swap}", list(zip(go["path"], go["path"][1:])), (tr["give"], tr["get"]) if swap else None, True
        if up:
            cp, t, p = max(up)
            y, g, n = SM.why(b, s, t, lasting=True)[0][1], SM.gain(mp, s, t) or 0, len(p) - 1
            return s, (f"{head}. {'It still has to be developed' if home else 'It can be improved'}: on {sn(t)}, {['one move', 'two moves', 'three moves'][n - 1]} away" + (f" ({'-'.join(sn(z) for z in p[1:])})" if n > 1 else "")
                       + f", it is worth {round(v + max(g, 0.1), 1)}, because {y}{swap}"), [(a, z) for a, z in zip(p, p[1:])], (tr["give"], tr["get"]) if swap else None, True
        if home:
            return s, f"{head}. It still has to be developed", [], None, True
        if tr and tr["gain"] >= 40:
            t, ar = _trade_text(b, d, tr, c)
            return s, f"{head}. It has no better square within three moves, so try to trade it {t}", ar, (tr["give"], tr["get"]), True
        if back:
            return s, f"{head}. It has no better square within reach", [], None, True
    # nothing is really weak: say which piece does least where it stands
    own = [s for s in SM.pieces(b, king=False) if b.color_at(s) == c and s != best and SM.value(mp, s) is not None and b.piece_type_at(s) != chess.QUEEN]
    if not own:
        return None
    s = min(own, key=lambda s: SM.value(mp, s) / SM.NOMINAL[b.piece_type_at(s)])
    if _home(b, s):
        return s, f"the {PN[b.piece_type_at(s)]} on {sn(s)} {_worth(b, mp, s)}: it still has to come into play", [], None, False
    tr = max((t for t in d["trades"] if t["give"] == sn(s) and _offer(b, s, chess.parse_square(t["get"]), c)), key=lambda t: t["gain"], default=None)
    good = tr and 25 <= tr["gain"] <= 400
    return (s, f"the {PN[b.piece_type_at(s)]} on {sn(s)} {_worth(b, mp, s)} does the least of {SIDE[c]}'s pieces" + (", but it stands well" if SM.value(mp, s) > SM.NOMINAL[b.piece_type_at(s)] else "") + (f". Try to trade it {_trade_text(b, d, tr, c)[0]}" if good else ""),
            _trade_text(b, d, tr, c)[1] if good else [], (tr["give"], tr["get"]) if good else None, False)


def _trade_text(b: chess.Board, d: dict, tr: dict, c: bool) -> tuple[str, list]:
    s, e = chess.parse_square(tr["give"]), chess.parse_square(tr["get"])
    of = _offer(b, s, e, c)
    if of and not of[1] and _holds(d, c, _hops(of[0])) is None:
        of = None                                              # the way to the trade does not work: name the trade alone
    how = "" if not of else ", which they can do at once" if of[1] else f", for example with {chess.piece_symbol(b.piece_type_at(s)).upper()}{'-'.join(sn(z) for z in of[0][1:])}"
    gain = "is clearly better off" if tr["gain"] > 150 else f"is {tr['gain'] / 100:.1f} pawns better off"
    return (f"for the {PN[b.piece_type_at(e)]} on {sn(e)}{how}: without these two pieces {SIDE[c]} {gain}",
            list(zip(of[0], of[0][1:])) if of and not of[1] else [])


def _good_trade(b: chess.Board, d: dict, c: bool, done: tuple | None, stands: tuple = ()) -> tuple | None:
    """The trade that helps side c most, if it is not already told with the weakest piece. stands: pieces on an outpost stay."""
    ts = [t for t in d["trades"] if b.color_at(s := chess.parse_square(t["give"])) == c and 45 <= t["gain"] <= 400 and not _home(b, s) and s not in stands
          and _offer(b, s, chess.parse_square(t["get"]), c)]
    if not ts:
        return None
    t = max(ts, key=lambda t: t["gain"])
    if (t["give"], t["get"]) == done:
        return None
    x, ar = _trade_text(b, d, t, c)
    return f"the {PN[b.piece_type_at(chess.parse_square(t['give']))]} on {t['give']} {x}", ar, chess.parse_square(t["give"])


# ------------------------------------------------------------------------------------------------ text
def _stand(cp, mate) -> tuple[bool | None, str]:
    if mate is not None:
        return mate > 0, f"{SIDE[mate > 0]} has a forced mate"
    a = abs(cp)
    who = cp > 0
    if a <= 35:
        return None, "The position is about equal"
    return who, f"{SIDE[who]} is " + ("slightly better" if a <= 90 else "clearly better" if a <= 250 else "winning") + f" ({a / 100:.1f} pawns)"


def _because(b: chess.Board, who: bool, castles: bool = False) -> list:
    """Facts on the board that speak for the better side, the most important first."""
    out = []
    m = balance(b, who)
    if not m and any(len(b.pieces(t, True)) != len(b.pieces(t, False)) for t in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)) \
            and len(b.pieces(chess.KNIGHT, True) | b.pieces(chess.BISHOP, True)) != len(b.pieces(chess.KNIGHT, False) | b.pieces(chess.BISHOP, False)):
        out.append((3, _more(b, who)))
    if m:
        out.append((3 if m > 0 else 0, f"{_more(b, who)}" if m > 0 else ""))
    ek = b.king(not who)
    if b.pieces(chess.QUEEN, who):
        if fl(ek) in (3, 4) and _rk(ek, not who) <= 2 and not castles and len(b.pieces(chess.PAWN, True) | b.pieces(chess.PAWN, False)) <= 13:
            out.append((2.5, f"{SIDE[not who]}'s king still in the centre"))
        else:
            h = (ST.king_shelter(b, not who) or {}).get("holes", [])
            if len(h) >= 2:
                out.append((2, f"{SIDE[not who]}'s king without its pawn cover"))
    pas = [p for p in b.pieces(chess.PAWN, who) if _passed(b, p) and _rk(p, who) >= 5]
    if pas and not [p for p in b.pieces(chess.PAWN, not who) if _passed(b, p) and _rk(p, not who) >= 5]:
        out.append((2, f"the passed pawn on {sn(max(pas, key=lambda p: _rk(p, who)))}"))
    x, y = (sum(b.piece_type_at(s) in MINOR and _rk(s, z) == 1 for s in chess.SquareSet(b.occupied_co[z])) for z in (who, not who))
    if y - x >= 2 and DV.pieces(b) > 6:
        out.append((2, f"a lead in development ({y - x} more pieces out)"))
    if len(b.pieces(chess.BISHOP, who)) == 2 and len(b.pieces(chess.BISHOP, not who)) < 2:
        out.append((1.4, "the bishop pair"))
    w = [p for p, k in weak_pawns(b, not who) if k != "doubled"]
    if len(w) > len([1 for p, k in weak_pawns(b, who) if k != "doubled"]):
        out.append((1.5, f"{SIDE[not who]}'s weak pawn on {sn(w[0])} as a target"))
    sp = lambda z: sum(_rk(p, z) >= 5 for p in b.pieces(chess.PAWN, z))
    if sp(who) - sp(not who) >= 2:
        out.append((1.3, "more space"))
    mob = lambda z: sum(len(safe_squares(b, s)) for s in SM.pieces(b, king=False) if b.color_at(s) == z)
    a, z = mob(who), mob(not who)
    if a >= z + 8:
        out.append((1.2, "more active pieces"))
    out.sort(key=lambda t: -t[0])
    return [t for k, t in out if t]


REASON = {"few": "ten or fewer queens, rooks, bishops and knights are left", "white out": "few pieces are left on White's first rank",
          "black out": "few pieces are left on Black's last rank", "both out": "few pieces are left on the back ranks",
          "mixed": "the pieces of both sides are in contact with each other"}


def write(g: dict) -> None:
    """g["briefing"]: one card per phase, ready to show, from g["briefing_tests"]."""
    g.pop("briefing", None)
    plies, out = g["plies"], []
    for d in g.get("briefing_tests") or []:
        i, ph = d["at"], d["phase"]
        if i >= len(plies):
            continue
        q = plies[i]
        b, mp = chess.Board(q["fen"]), q.get("map")
        e = d["lines"][0]
        who, stand = _stand(e.get("cp") or 0, e.get("mate"))
        plan = {c: steps(b, d, c) for c in (True, False)} if e.get("mate") is None else {True: [], False: []}
        soon = lambda c: b.has_castling_rights(c) and any(x["castle"] for x in plan[c])      # it will not stay there
        why = _because(b, who, soon(not who)) if who is not None else []
        i0 = (g.get("phase_start") or {}).get(ph)
        start = (REASON.get(g.get("phase_why") or "", "") if ph == "middlegame" else f"only {DV.pieces(chess.Board(plies[i0]['fen'])) if i0 is not None else DV.pieces(b)} queens, rooks, bishops and knights are left")
        now = by_force(q, plies[i - 1] if i else None) if who is not None and who == b.turn and balance(b, who) < 3 else ""
        card = dict(ply=i, phase=ph, start=start, kings=_kings(b, ph), stand=stand + (f": {now}" if now else ", with " + " and ".join(why[:2]) if why else "") + "." + (
            f" {SIDE[who]} wants to trade pieces from here, {SIDE[not who]} wants to keep them on." if who is not None and abs(e.get("cp") or 0) >= 200 and balance(b, who) >= 2 else ""),
                    structure=structure(b, ph), sides={})
        card["stand"] += _uneven(b, card["stand"])
        if ph == "endgame":
            from .endgame_types import classify
            t = classify(b)
            if t:
                card["type"] = dict(name=t["name"], result=t["result"], stronger=t["stronger"], attack=t["attack"], defend=t["defend"])
        if e.get("mate") is not None:                          # nothing left to plan
            card["stand"] = f"{stand}, so there is nothing left to plan."
            out.append(card)
            continue
        aims, say, good = [], {}, _good_lines(d)
        routes = {c: RT.route(b, good[0], c) for c in (True, False)} if good else {}
        for c in (True, False):
            top, rs = where(b, d, c, ph, breaks(b, d, c), _outposts(b, d, mp, c), soon(not c))
            say[c] = rs
            aims.append(any("king" in r and "pieces already aim" in r or "the enemy king" in r for r in rs))
        how = HOW.rows(b, mp, ph == "endgame" or not b.queens, tuple(aims), say, good, routes)
        now_ = _now(b, d, q)
        for c in (True, False):
            brk, posts = breaks(b, d, c), _outposts(b, d, mp, c)
            sts = plan[c]
            if not brk:                                        # a pawn break among the plans is the break of this side
                e = next((x for x in sts if x["piece"] == chess.PAWN and x["why"].startswith("to challenge the pawn on ")), None)
                if e:
                    brk = [dict(frm=e["frm"], to=e["to"], san=sn(e["to"]), hit=[e["why"].split()[5]], kind="push", loss=None, cp=None, votes=1, first=False, before=[], pre=[], aim=bool(e.get("later")))]
            sts = [x for x in sts if not brk or x["frm"] != brk[0]["frm"]]         # it has its own line in the card
            z, rs = where(b, d, c, ph, brk, posts, soon(not c))
            lead = [dict(k="Right now", t=now_[c])] if c in now_ else []
            up = _ahead(b, c, d["lines"][0].get("cp") or 0)
            if up:
                lead.append(dict(k="Material", t=up))
            rows = lead                                        # what is not there (a break, an outpost, a weak piece) is not mentioned
            if brk and z and wing(brk[0]["to"]) not in z and (brk[0]["first"] or _ready(brk[0])):      # the break decides on which side the play is
                z, rs = [wing(brk[0]["to"])], [f"the break {sn(brk[0]['frm'])}-{sn(brk[0]['to'])}"]
            if z:
                if len(z) == 1 and len(rs) == 2 and all(r.endswith(" for the rooks") for r in rs):
                    rs[0] = rs[0][:-len(" for the rooks")]
                at = lambda w: ("in the " if w == "centre" else "on the ") + w
                place = f"{at(z[0])} ({rs[0]}) and {at(z[1])} ({rs[1]})" if len(z) > 1 and len(rs) > 1 else at(z[0]) + (f": {('; also ' if any(' and ' in r for r in rs) else ' and ').join(rs)}" if rs else "")
                card.setdefault("place", {})[KEY[c]] = place[0].upper() + place[1:] + "."
                go = {wing(e["path"][-1]) for e in routes.get(c) or []}
                if not any(r["k"] == "Plan" for r in how.get(c) or []) and (not go or go & set(z)):      # the plan names the place itself; and the moves have to go there
                    rows.append(dict(k="Where to play", t=place))
            rows += how.pop(c, [])
            if not brk and c not in now_ and routes.get(c) and not any(r["k"] in ("Plan", "Where to play") for r in rows) and abs(d["lines"][0].get("cp") or 0) < 600:
                rows.append(dict(k="Plan", t=_idea(b, routes[c], c, ph)))
            if brk:
                t_, (k_, r_) = _break_text(b, brk[0], c), HOW._cost(mp, brk[0]["frm"], brk[0]["to"])
                t_ = _verdict(t_, brk[0], routes.get(c), k_, r_)
                if t_:
                    rows.append(dict(k="Key pawn break", t=t_, arrows=[(brk[0]["frm"], brk[0]["to"])]))
            if posts:
                rows.append(dict(k="Outposts", t="; ".join(t for _, t, _ in posts), arrows=[a for _, _, ar in posts for a in ar], marks=[s for s, _, _ in posts]))
            sts = _best_first(b, d, mp, c, sts, brk)
            tk = next((re.search(r"can be taken now: (.*)$", r["t"]) for r in rows if r["k"] == "Plan" and "can be taken now" in r["t"]), None)
            if tk:                                             # the first move carries out the plan
                a, t_ = next(r["arrows"][0] for r in rows if r["k"] == "Plan")
                if not (sts and sts[0]["path"][:2] == [a, t_]):
                    sts = [dict(castle=False, frm=a, to=t_, path=[a, t_], why="it takes the pawn", piece=b.piece_type_at(a), san=tk[1].replace(sn(a), ""))] + [x for x in sts if x["frm"] != a][:2]
            if routes.get(c):
                rt = routes[c]
                tk = tk if c == b.turn and rt[0]["w"] < 6 and c not in now_ else None
                if tk and rt[0]["path"][:2] != sts[0]["path"][:2]:
                    rt = [dict(sts[0], why="wins the pawn", cap=True, after="")] + [e for e in rt if e["path"][-1] != sts[0]["path"][1] and e["path"][0] != sts[0]["path"][0] and not e["cap"]][:2]
                if not rt[0]["why"] and "answer that first" in now_.get(c, ""):
                    rt = [dict(rt[0], why="answers the threat best")] + rt[1:]
                start = "" if c == b.turn or tk else f"against {b.san(good[0][0][1])}: "
                rt = rt if tk else _one_story(b, rows, good[0], rt, c, (card.get("place") or {}).get(KEY[c], ""))
                rows.append(dict(k="Next moves", t=start + "; ".join(f"{n}. {RT.text(z)}" for n, z in enumerate(rt, 1)), arrows=[(a, z) for e in rt for a, z in zip(e["path"], e["path"][1:]) if b.piece_at(e["path"][0])]))
            elif good and c != b.turn and len(good[0]) > 1:       # it only has to answer: say what the answer is
                (x0, m0), (x1, m1) = good[0][:2]
                w_ = RT.why(x1, m1, None, None, good[0][2][1] if len(good[0]) > 2 else None)[0]
                whr = next((r for r in rows if r["k"] == "Where to play"), None)
                rows = [r for r in rows if r is not whr]
                go_ = f". After that: play {_low(whr['t'])}" if whr else ""
                go_ = re.sub(r"play in the centre: (the (?:half-)?open [a-h]-file) for the rooks$", lambda m: ("castle and " if b.has_castling_rights(c) else "") + f"put a rook on {m[1]}", go_)
                rows.append(dict(k="Plan", t=f"if {SIDE[not c]} plays {x0.san(m0)}, the best answer is {x1.san(m1)}" + (f", which {w_}" if w_ and not w_.startswith(("to ", "there ")) else f", {w_}" if w_ else "") + go_, arrows=[(m1.from_square, m1.to_square)] if b.piece_at(m1.from_square) else []))
            elif sts:
                now, late = [z for z in sts if not z.get("later")], [z for z in sts if z.get("later")]
                t = "; ".join(f"{n}. {_step(z)}" for n, z in enumerate(now, 1))
                more = "; ".join(_step(z) for z in late)
                rows.append(dict(k="Next moves", t=t + (f". Later: {more}" if t and more else f"later, when nothing urgent is going on: {more}" if more else ""),
                                 arrows=[(a, z) for s in now or late for a, z in zip(s["path"], s["path"][1:])]))
            st = _strong(b, d, mp, c)
            wk = _weak(b, d, mp, c, sts, st[0] if st else None)
            gt = _good_trade(b, d, c, wk[3] if wk else None, tuple(s for s, _, _ in posts))
            if st:
                keep = "" if b.piece_type_at(st[0]) == chess.QUEEN or who == c and "wants to trade" in card["stand"] else ". Keep it"
                if gt and gt[2] == st[0]:                       # the one trade that is worth giving the best piece for
                    keep, gt = f". Give it up only {gt[0].split(' ', 4)[-1]}", None
                rows.append(dict(k="Strongest piece", t=st[1] + (keep if st[2] is not None else ""), marks=[st[0]]))
            over = (d["lines"][0].get("cp") or 0) * (1 if c else -1)      # a side that is winning easily has no weak piece to mend
            if wk and over < 700:
                rows.append(dict(k="Weakest piece", t=wk[1], arrows=wk[2], marks=[wk[0]]))
            if gt and over < 700:
                rows.append(dict(k="Good trade", t=gt[0], arrows=gt[1]))
            if abs(over) >= 700:                               # decided: how to go on is enough
                rows = [r for r in rows if r["k"] in ("Right now", "Material", "Where to play", "Plan", "Next moves", "Watch out")]
            if "material is lost" in now_.get(c, "") or "material is won" in now_.get(c, "") or "wins material (" in now_.get(c, ""):
                rows = [r for r in rows if r["k"] in ("Right now", "Material", "Next moves")]      # first this, then a plan
            card["sides"][KEY[c]] = _dress(rows)
        out.append(card)
    for card in out:                                           # the other side is to move: nothing can be taken "now"
        for c in (True, False):
            for r in card["sides"].get(KEY[c], []):
                if card["ply"] < len(plies) and (plies[card["ply"]]["color"] == "w") != c and "It can be taken now" in r["t"]:
                    r["t"] = re.sub(r"It can be taken now(: [^.]*)?", "It can be taken if nothing is done about it", r["t"])
    for card in out:                                           # "two bishops for two knights and the bishop pair" says it twice
        if "two bishops" in card.get("stand", ""):
            card["stand"] = re.sub(r",? and the bishop pair|the bishop pair,? and ", "", card["stand"])
    if out:
        g["briefing"] = out
    _turns(g)
    if out:
        g["briefing"] = sorted(out + _new_endings(g, [c["ply"] for c in out]), key=lambda c: c["ply"])


def _now(b: chess.Board, d: dict, q: dict) -> dict:
    """{colour: sentence}: what is about to happen, before any plan. Material that falls in every good line, or the threat."""
    out, t = {}, b.turn
    runs = []
    for ln in [z for z in d["lines"] if z["fen"] == b.fen()][:3]:
        x, sans, seen = b.copy(stack=False), [], []
        for u in ln["pv"][:9]:
            m = chess.Move.from_uci(u)
            if m not in x.legal_moves:
                break
            sans.append(x.san(m))
            cap = x.is_capture(m)
            x.push(m)
            seen.append((balance(x, t), cap))
        ends = [k for k in range(len(seen)) if not (k + 1 < len(seen) and seen[k + 1][1]) and k >= 1]      # nothing is taken on the next move
        if ends:
            k = ends[-1]
            runs.append((seen[k][0] - balance(b, t), sans[:next(j for j in range(k + 1) if seen[j][0] - balance(b, t) == seen[k][0] - balance(b, t)) + 1]))
    if len(runs) >= 2 and max(r[0] for r in runs) <= -2:
        line = " ".join(min(runs, key=lambda r: len(r[1]))[1][:5])
        out[t] = f"material is lost whatever {SIDE[t]} plays ({line}). Lose as little as possible, then look for active play"
        out[not t] = f"{SIDE[t]} cannot save everything: material is won ({line}). Take it first, plans come later"
    elif runs and runs[0][0] >= 2 and len(runs[0][1]) <= 5 and ((lead := (d["lines"][0].get("cp") or 0) * (1 if t else -1)) >= 150
                                       or len(runs) > 1 and lead - (d["lines"][1].get("cp") or 0) * (1 if t else -1) >= 150):      # or everything else is much worse
        line = " ".join(runs[0][1][:5])
        out[t] = f"{runs[0][1][0]} wins material ({line})"
        out[not t] = f"{SIDE[t]} is about to win material with {runs[0][1][0]} ({line})"
    elif d.get("null") and (z := d["null"])["pv"]:
        e, sg = d["lines"][0], -1 if t else 1
        val = lambda y: sg * (y["cp"] if y.get("mate") is None else 3000 if y["mate"] > 0 else -3000)      # noqa: E731
        up = val(z) - val(e)
        x, sans, start = chess.Board(z["fen"]), [], None
        for u in z["pv"][:5]:
            m = chess.Move.from_uci(u)
            if m not in x.legal_moves:
                break
            sans.append(x.san(m))
            x.push(m)
        if up >= 80 and val(z) > -300 and sans:
            what = f"mate in {abs(z['mate'])}" if z.get("mate") is not None else "and that wins material" if up >= 150 and balance(x, not t) - balance(b, not t) >= 2 else "and that wins a pawn" if balance(x, not t) - balance(b, not t) >= 1 else "with a strong attack on the king" if up >= 150 and "+" in "".join(sans[:3]) else ""
            if what:
                line = f" ({' '.join(sans)})" if len(sans) > 1 else ""
                out[t] = f"{SIDE[not t]}'s threat is {sans[0]}{',' if what[0] == 'a' else ''} {what}{line}: answer that first"
                out[not t] = f"the threat is {sans[0]}{',' if what[0] == 'a' else ''} {what}{line}: see how {SIDE[t]} answers it"
    else:
        z = next((x for x in q.get("lines") or [] if x.get("kind") == "threat"), None)
        m = z and re.search(r"\((mate in \d+|([\d.]+) pawns)\)", z.get("name") or "")
        if m and z.get("moves") and (m[2] is None or float(m[2]) >= 1.5):
            y = z["moves"][0]["san"]
            does = f"with {m[1]}" if m[2] is None else "and that wins a pawn" if "x" in y and b.piece_type_at(chess.parse_square(y.rstrip("+#")[-2:])) == chess.PAWN else "and that wins material"
            out[t] = f"{SIDE[not t]} threatens {y}, {does}: answer that first"
            out[not t] = f"the threat is {y}, {does}: see how {SIDE[t]} answers it"
    return out


def _verdict(t: str, e: dict, rt: list | None, k: int | None, r: str) -> str:
    """When the break is played: as in the moves that the card shows. '' when they have nothing to do with it and it is no good now."""
    does = re.split(r"\. (?:It can be played at once|It can follow in the next moves|It is the break this structure|First .*?, then the break|A longer plan)", t)[0].rstrip(".")
    if not rt:
        return t
    n = next((i for i, z in enumerate(rt) if z["path"][0] == e["frm"] and e["to"] in z["path"][1:]), None)
    if n == 0:
        return does + ". It comes at once"
    if n:
        return does + ". It comes after " + " and ".join(RT.text(z).split(" (")[0] for z in rt[:n])
    if k is not None and k <= 3:
        return does + ". It is possible now too, as a second idea"
    return does + (f". Not yet: now {r} is a good answer" if r and k and k > 5 else ". It is an idea for later")


def _serves(b: chess.Board, goal: str, rt: list, c: bool) -> list:
    """The steps that have to do with the goal: they go to its square, file or wing, attack or guard it, or do what it says."""
    goal = goal.split(". ")[0]
    brk = re.search(r"break (?:from )?([a-h][1-8])(?:-| to )([a-h][1-8])", goal)
    sqs = {chess.parse_square(q) for q in ([brk[2]] if brk else re.findall(r"\b[a-h][1-8]\b", goal))}
    files = {chess.FILE_NAMES.index(f) for f in re.findall(r"\b([a-h])-file", goal)}
    wings = {w for w in ("kingside", "queenside") if f"on the {w}" in goal}
    fresh = "development" in goal or "into play" in goal
    out = []
    for n, e in enumerate(rt):
        t, x = e["path"][-1], b.copy(stack=False)
        x.set_piece_at(t, chess.Piece(e["piece"], c))
        near = x.attacks(t) & chess.SquareSet(sqs)
        if e["castle"]:
            hit = fresh or "king" in goal and "safe" in goal or bool(files) or not (sqs or wings or files)
        elif brk:
            hit = t in sqs or bool(near) and e["piece"] == chess.PAWN or "to prepare" in e["why"] and brk[2] in e["why"]
        else:
            hit = t in sqs or bool(near) or any(sn(q) in e["why"] for q in sqs) or fl(t) in files and e["piece"] in (chess.ROOK, chess.QUEEN) \
                or bool(wings) and wing(t) in wings and (e["piece"] == chess.PAWN or not sqs) or fresh and e["piece"] in MINOR
        if "pawn majority" in goal or "make a passed pawn" in goal or re.search(r"(?:pawns? against|passed pawn)", goal):
            hit = hit and (e["piece"] in (chess.PAWN, chess.KING) or t in sqs or bool(near))
        if hit:
            out.append(n)
    return out


def _own_goal(rt: list) -> str:
    """What the steps themselves are for, when they do not carry out the plan yet."""
    e = max(rt, key=lambda x: x["w"])
    w = e["why"]
    if re.match(r"wins the|threatens", w):
        return "first something concrete: " + (w.replace("wins", "win", 1).split(", because")[0] if w.startswith("wins") else f"the {PN[e['piece']]} goes to {sn(e['path'][-1])} with a threat")
    if re.match(r"stops ", rt[0]["why"]):
        return "first answer the threat"
    if any(x["castle"] for x in rt):
        return "first get the king to safety"
    if re.match(r"to (?:take the open|use the half-open)", w):
        return "first " + w[3:]
    if re.match(r"trades|takes back", w):
        return "first " + w.replace("trades", "trade", 1)
    if "into play" in w or e["piece"] in MINOR and _rk(e["path"][0], e["side"]) == 1:
        return "first bring the pieces into play"
    if e["piece"] == chess.KING:
        return "first a better square for the king"
    return f"first a better place for the {PN[e['piece']]}, on {sn(e['path'][-1])}" if e["piece"] != chess.PAWN else f"first the pawn to {sn(e['path'][-1])}"


def _one_story(b: chess.Board, rows: list, seq: list, rt: list, c: bool, place: str = "") -> list:
    """Goal and steps have to belong together: a later step of the same line that serves the goal is taken in; if there is none,
    the goal is said to come later, and the steps get the goal that they do serve."""
    r = next((r for r in rows if r["k"] == "Plan"), None) or next((r for r in rows if r["k"] == "Where to play"), None)
    if not r and place and rt and not any(x["k"] == "Right now" for x in rows):
        r = dict(k="Where to play", t=place.rstrip("."))
        rows.append(r)
    if not r or any(x["k"] == "Right now" for x in rows) or _serves(b, r["t"], rt[:3 if c == b.turn or len(rt) > 2 else 2], c):
        return rt
    more = RT.route(b, seq, c, 7)
    for n in _serves(b, r["t"], more, c):
        for keep in (more[:2], more[:1], []):
            new = RT.possible(b, [dict(e) for e in keep if e is not more[n]] + [dict(more[n])], c)
            if n >= len(keep) and len(new) == len(keep) + 1:
                return new
    was = re.split(r"(?<=[a-z0-9)])\. ", r["t"].rstrip("."))[0]
    if r["k"] == "Where to play" and not re.match(r"(?:play )?(?:in|on) the", was, re.I):
        return rt
    r["t"] = f"{_own_goal(rt)}. The plan after that: {('play ' if r['k'] == 'Where to play' else '') + _low(was)}"
    return rt


def _idea(b: chess.Board, rt: list, c: bool, ph: str) -> str:
    """The plan of a side without a target: what its best moves have in common."""
    weak = [z for z in weak_pawns(b, not c) if z[1] == "isolated"][:1]
    later = f"the target for later is the isolated pawn on {sn(weak[0][0])}; first " if weak else "there is nothing to attack yet: "
    home = [e for e in rt if e["piece"] in MINOR and _rk(e["path"][0], c) == 1]
    if any(e["castle"] for e in rt) or len(home) >= 2:
        return later + ("finish the development, with the king in safety" if any(e["castle"] for e in rt) else "bring the last pieces into play")
    push = [e for e in rt if e["piece"] == chess.PAWN]
    if len(push) >= 2:
        z = wing(push[0]["path"][-1])
        return f"gain space with the pawns {'in the centre' if z == 'centre' else 'on the ' + z}, and only then look for a target"
    e = max(rt, key=lambda x: (not x["cap"], x["piece"] != chess.PAWN, len(x["path"]), x["w"]))
    if e["cap"]:
        return "there is no weak point to attack yet: first a trade on " + sn(e["path"][-1])
    if e["piece"] == chess.PAWN:
        return later.replace("there is nothing to attack yet: ", "") + f"more space with the pawn to {sn(e['path'][-1])}, then the pieces follow"
    if ph == "endgame" and any(x["piece"] == chess.KING for x in rt):
        return later.replace("there is nothing to attack yet: ", "nothing falls at the moment: ") + "bring the king into play and wait for a weak point"
    return (later if weak else "there is no weak point to attack yet: first ") + f"a better place for the {PN[e['piece']]}, on {sn(e['path'][-1])}"


def _uneven(b: chess.Board, said: str) -> str:
    """What each side has that the other has not, when the sentence above does not tell it."""
    diff = [len(b.pieces(t, True)) - len(b.pieces(t, False)) for t in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)]
    if not any(diff) or not any(diff[1:]) and abs(diff[0]) < 1:
        return ""
    c = balance(b, True) > 0 or balance(b, True) == 0 and next((d for d in reversed(diff) if d), 0) > 0
    t = _more(b, c)
    if t and "bishop pair" in said and "two bishops for" in t:
        return ""
    return "" if not t or _low(t) in said.lower() else f" {SIDE[c]} has {_low(t)}."


def _low(t: str) -> str:
    return t[0].lower() + t[1:]


def _best_first(b: chess.Board, d: dict, mp: dict | None, c: bool, sts: list, brk: list) -> list:
    """The steps of side c, starting with its first move in the best line; steps that lose something now are left out."""
    from .plan_windows import _reason
    x, m, sts = b.copy(stack=False), None, list(sts)
    pv = d["lines"][0]["pv"] if d["lines"] and d["lines"][0]["fen"] == b.fen() else []
    for u in pv[:2]:
        z = chess.Move.from_uci(u)
        if x.turn == c:
            m = z
            break
        x.push(z)
    sts = [s for s in sts if s.get("later") or s["castle"] or (k := HOW._cost(mp, s["path"][0], s["path"][1])[0]) is None or k <= 5]
    if m is None or m not in x.legal_moves:
        return sts
    same = next((s for s in sts if s["path"][0] == m.from_square and s["path"][1] == m.to_square), None)
    if same:
        return [{k: v for k, v in same.items() if k != "later"}] + [s for s in sts if s is not same]
    if x.is_castling(m) or b.piece_at(m.from_square) != x.piece_at(m.from_square) or b.piece_at(m.to_square) != x.piece_at(m.to_square):      # an answer to a move that was not played yet
        return sts
    pt, tgt = x.piece_type_at(m.from_square), x.piece_at(m.to_square)
    why = ""
    if tgt:
        why = f"it takes the {PN[tgt.piece_type]}"
    elif x.gives_check(m):
        why = "check"
    elif brk and brk[0]["frm"] == m.from_square and brk[0]["to"] == m.to_square:
        why = "the pawn break"
    elif b.piece_at(m.to_square) is None:
        why = _reason(b, m.from_square, m.to_square, c)[0] or next((f"there {y[1]}" for y in (SM.why(b, m.from_square, m.to_square, lasting=False) if pt != chess.PAWN else []) if "squares to go to" not in y[1]), "")
    if not why:
        y, run = x.copy(stack=False), []
        for u in pv[pv.index(m.uci()):][:4]:
            z = chess.Move.from_uci(u)
            if z not in y.legal_moves:
                break
            run.append(y.san(z))
            y.push(z)
        why = f"the best line goes {' '.join(run)}"
    first = dict(castle=False, frm=m.from_square, to=m.to_square, path=[m.from_square, m.to_square], why=why, piece=pt, san=x.san(m))
    return [first] + [s for s in sts if s["frm"] != m.from_square][:2]


def _ahead(b: chess.Board, c: bool, cp: int) -> str:
    """The general rule for a side that is ahead or behind in material."""
    m = balance(b, c)
    if abs(m) < 1.5 or m * (cp if c else -cp) <= 0:
        return ""
    if m < 0 and abs(cp) >= 600:
        return f"{SIDE[not c]} has {_low(_more(b, not c))}, and that is lost against good play: the only chance is active pieces and a mistake of the other side"
    if m > 0:
        return f"{_more(b, c)}: trade pieces, not pawns, and stop the other side's play first"
    return f"{SIDE[not c]} has {_low(_more(b, not c))}: keep the pieces on, trade pawns, and look for activity"


def _dress(rows: list) -> list:
    """Card rows with full sentences and square names."""
    for r in rows:
        r["t"] = (r["t"] if re.match(r"[a-h][1-8]|[a-h]x", r["t"]) else r["t"][0].upper() + r["t"][1:]) + "."
        r["arrows"] = [[sn(a), sn(t)] for a, t in r.get("arrows") or []]
        r["marks"] = [sn(s) for s in r.get("marks") or []]
    return rows


def _new_endings(g: dict, at: list) -> list:
    """After trades the endgame is another one (a rook ending, a pawn ending) with other plans: a short card there, at most two."""
    plies, out = g["plies"], []
    a = (g.get("phase_start") or {}).get("endgame")
    if a is None:
        return out
    from .endgame_types import classify
    sig = lambda b: tuple(len(b.pieces(t, c)) for t in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT) for c in (True, False))
    B = [chess.Board(q["fen"]) for q in plies]
    kinds = lambda b: (bool(b.pieces(chess.QUEEN, True) or b.pieces(chess.QUEEN, False)), bool(b.pieces(chess.ROOK, True) or b.pieces(chess.ROOK, False)),
                       bool(b.pieces(chess.BISHOP, True) or b.pieces(chess.BISHOP, False) or b.pieces(chess.KNIGHT, True) or b.pieces(chess.KNIGHT, False)))
    last = kinds(B[max(at)]) if at else None
    for i in range(max([a] + at) + 4, len(B) - 5):
        if len(out) == 2:
            break
        now, e = kinds(B[i]), plies[i].get("eval") or {}
        if now == last or any(sig(B[j]) != sig(B[i]) for j in range(i, i + 6)) or B[i].is_check() or B[i].is_capture(chess.Move.from_uci(plies[i]["uci"])):
            continue
        last = now
        if e.get("mate") is not None:
            continue
        b, t = B[i], classify(B[i])
        who, stand = _stand(e.get("cp") or 0, None)
        d = dict(lines=[dict(fen=b.fen(), pv=[m["uci"] for m in a["moves"]], cp=a["eval"].get("cp"), mate=a["eval"].get("mate"), wp=a["eval"].get("wp"))
                        for a in plies[i].get("alternatives") or [] if a.get("moves") and a.get("eval")])
        good = _good_lines(d) if d["lines"] and all(z["wp"] is not None for z in d["lines"]) else []
        routes = {c: RT.route(b, good[0], c) for c in (True, False)} if good else {}
        now_ = _now(b, d, plies[i]) if good else {}
        how = HOW.rows(b, plies[i].get("map"), True, seqs=good or None, routes=routes or None)
        for c in (True, False):
            up = _ahead(b, c, e.get("cp") or 0)
            lead = ([dict(k="Right now", t=now_[c])] if c in now_ else []) + ([dict(k="Material", t=up)] if up else [])
            if any(w in now_.get(c, "") for w in ("material is lost", "material is won", "wins material (")):
                how[c] = []
            rt = routes.get(c)
            if rt and not how[c] and c not in now_ and abs(e.get("cp") or 0) < 600:
                how[c] = [dict(k="Plan", t=_idea(b, rt, c, "endgame"))]
            how[c] = lead + how[c]
            if rt:
                start = "" if c == b.turn else f"against {b.san(good[0][0][1])}: "
                rt = _one_story(b, how[c], good[0], rt, c)
                how[c].append(dict(k="Next moves", t=start + "; ".join(f"{n}. {RT.text(z)}" for n, z in enumerate(rt, 1)), arrows=[(a, z) for y in rt for a, z in zip(y["path"], y["path"][1:]) if b.piece_at(y["path"][0])]))
        if not any(how.values()):
            continue
        name = "queens" if now[0] else "rooks" if now[1] and not now[2] else "rooks and minor pieces" if now[1] else "minor pieces" if now[2] else ""
        card = dict(ply=i, phase="endgame", title="Now it is another endgame", start=f"only kings{', ' + name if name and ' and ' in name else ' and ' + name if name else ''}{' and pawns' if b.pawns else ''} are left" if name else "only kings and pawns are left",
                    kings=_kings(b, "endgame"), stand=stand + "." + _uneven(b, stand), structure=structure(b, "endgame"), sides={KEY[c]: _dress(how[c]) for c in (True, False)})
        if t:
            card["type"] = dict(name=t["name"], result=t["result"], stronger=t["stronger"], attack=t["attack"], defend=t["defend"])
        out.append(card)
    return out


def _new_passer(g: dict, first: int) -> None:
    """plies[i]["structure_now"] for a passed pawn that is born after ply `first` and stays: what both sides do about it. Once per side."""
    plies, done = g["plies"], set()
    cards = [d["at"] for d in g.get("briefing_tests") or []]
    for i in range(first, len(plies) - 8):
        w = (plies[i].get("eval_after") or {}).get("wp", 50)
        if plies[i].get("structure_now") or not 8 < w < 92 or any(0 <= at - i <= 3 for at in cards):
            continue
        b, a = chess.Board(plies[i]["fen"]), chess.Board(plies[i]["fen_after"])
        for c in (True, False):
            if c in done or any(_passed(b, p) for p in b.pieces(chess.PAWN, c)):
                continue
            new = [p for p in a.pieces(chess.PAWN, c) if _passed(a, p) and _rk(p, c) >= 4]
            z = chess.Board(plies[i + 8]["fen"])
            new = [p for p in new if any(fl(q) == fl(p) and _passed(z, q) and _rk(q, c) >= _rk(p, c) for q in z.pieces(chess.PAWN, c))]
            if not new:
                continue
            p = max(new, key=lambda q: _rk(q, c))
            nxt = p + (8 if c else -8)
            if a.color_at(nxt) == c or _rk(nxt, c) == 8:
                continue                                       # its own piece stands there: not the moment for the lesson
            own = "bring a rook behind it" if a.pieces(chess.ROOK, c) else "bring the king next to it" if not a.queens else "protect it with a piece"
            stop = "a knight" if a.pieces(chess.KNIGHT, not c) else "a bishop" if any((fl(q) + chess.square_rank(q)) % 2 == (fl(nxt) + chess.square_rank(nxt)) % 2 for q in a.pieces(chess.BISHOP, not c)) \
                else "the king" if not a.queens else "a piece"
            plies[i]["structure_now"] = dict(title=f"{SIDE[c]} has a passed {chess.FILE_NAMES[fl(p)]}-pawn", text=f"No {SIDE[not c].lower()} pawn can stop the pawn on {sn(p)} any more.",
                                             **{KEY[c]: [f"{own} and push it whenever the square in front of it is free"], KEY[not c]: [f"put {stop} in front of it, on {sn(nxt)}, before it gets there"]})
            done.add(c)
            break


def _turns(g: dict) -> None:
    """plies[i]["structure_now"]: the pawns got another well-known structure with this move, and it stayed. With what both sides usually do."""
    plies, ps = g["plies"], g.get("phase_start") or {}
    for q in plies:
        q.pop("structure_now", None)
    a, z = ps.get("middlegame"), ps.get("endgame") or len(plies)
    if a is None:
        return
    seen = [(ST.named_structures(chess.Board(plies[i]["fen"])) or [None])[0] for i in range(a, z)]
    key = lambda x: x and (x["id"], x["owner"])
    last, n = key(seen[0]) if seen else None, 0
    for k in range(1, len(seen) - 5):
        x, w = seen[k], (plies[a + k].get("eval") or {}).get("wp", 50)
        if n == 2 or k <= 3 or not x or key(x) == last or any(key(y) != key(x) for y in seen[k:k + 6]) or not 12 < w < 88:
            continue
        last, n = key(x), n + 1
        t = lambda c: [p["text"] for p in x["plans"].get(c, [])][:2]
        plies[a + k - 1]["structure_now"] = dict(title=f"The pawn structure is now: {x['name']}", text=ST._mirror_text(x["summary"]) if x["owner"] == "Black" else x["summary"], white=t(chess.WHITE), black=t(chess.BLACK))
    _new_passer(g, a + 4)


def _step(s: dict) -> str:
    if s["castle"]:
        return f"castle ({s['why']})"
    if s.get("san"):
        return f"{s['san']} ({s['why']})"
    nm = "-".join(sn(z) for z in s["path"]) if s["piece"] == chess.PAWN else f"{chess.piece_symbol(s['piece']).upper()}{'-'.join(sn(z) for z in s['path'])}"
    return nm + ("" if s["why"] == "to bring it into play" else f" ({s['why']})")


# ------------------------------------------------------------------------------------------------ what became of it
def _follow(plies: list, s: int, i: int, j: int) -> tuple:
    """The piece on s at ply i, until ply j: (square at the end or None, ply where it was taken, [(ply, square)])."""
    way = []
    for k in range(i, j):
        m = chess.Move.from_uci(plies[k]["uci"])
        if m.from_square == s:
            s = m.to_square
            way.append((k, s))
        elif m.to_square == s:
            return None, k, way
        b = chess.Board(plies[k]["fen"])
        if b.is_castling(m):
            r = chess.square_rank(m.from_square)
            a, z = (chess.square(7, r), chess.square(5, r)) if fl(m.to_square) == 6 else (chess.square(0, r), chess.square(3, r))
            if s == a:
                s = z
                way.append((k, s))
    return s, None, way


def later(g: dict) -> dict:
    """{phase: {white: [sentences], black: [...]}}: what became of the key break, the plan and the weakest piece in that phase.
    Told in the story of the game, after the moves have been played."""
    if "_later" in g:                                          # asked for several times while one report is written
        return g["_later"]
    plies, out = g["plies"], g.setdefault("_later", {})
    nm = lambda k: f"{plies[k]['num']}{plies[k]['san']}"
    bad = lambda k: plies[k].get("cls") in ("inaccuracy", "mistake", "blunder")
    end_ = (g.get("phase_start") or {}).get("endgame")
    for d in g.get("briefing_tests") or []:
        i = d["at"]
        stop = end_ if d["phase"] == "middlegame" and end_ and end_ > i else len(plies)
        if i >= len(plies) or d["lines"][0].get("mate") is not None:
            continue
        b, mp = chess.Board(plies[i]["fen"]), plies[i].get("map")
        res = out.setdefault(d["phase"], {"white": [], "black": []})
        for c in (True, False):
            got, sts, brk = [], steps(b, d, c), breaks(b, d, c)
            if brk:
                e = brk[0]
                if e["kind"] != "push" or abs(chess.square_rank(e["frm"]) - chess.square_rank(e["to"])) > 2:
                    brk = []                               # a capture that was on the board, or a pawn that still had to walk: not a break that 'came'
            if brk:
                k = next((k for k in range(i, min(len(plies), stop + 6)) if chess.Board(plies[k]["fen"]).turn == c and chess.Move.from_uci(plies[k]["uci"]).to_square == e["to"]
                          and chess.Board(plies[k]["fen"]).piece_type_at(chess.Move.from_uci(plies[k]["uci"]).from_square) == chess.PAWN
                          and fl(chess.Move.from_uci(plies[k]["uci"]).from_square) == fl(e["frm"])), None)
                mv = f"{sn(e['frm'])}-{sn(e['to'])}" if e["kind"] == "push" else e["san"]
                if k is not None:
                    got.append(f"the break {mv} came with {nm(k)}" + (", at a bad moment" if bad(k) else ""))
                elif not e.get("late") and sum(15 < ((plies[k].get("eval") or {}).get("wp") or 50) < 85 for k in range(i, stop)) >= 10:
                    got.append(f"the break {mv} never came")   # only while there was still a game
            w = _weak(b, d, mp, c, sts)
            w0 = (plies[i].get("eval") or {}).get("wp", 50)
            if w and w[4] and 12 < w0 < 88:                    # in a decided position no piece is told apart by its square any more
                s = w[0]
                p = PN[b.piece_type_at(s)]
                z, k, way = _follow(plies, s, i, min(len(plies), stop + 2))
                if k is not None and k - i > 24:
                    pass                                       # by then it was another piece in another game
                elif k is not None:
                    back = k + 1 < len(plies) and chess.Move.from_uci(plies[k + 1]["uci"]).to_square == chess.Move.from_uci(plies[k]["uci"]).to_square
                    took = k > i and way and way[-1][0] == k - 1 and chess.Board(plies[k - 1]["fen"]).is_capture(chess.Move.from_uci(plies[k - 1]["uci"]))
                    got.append(f"the weak {p} from {sn(s)} was {'traded' if back or took else 'taken'} on move {chess.Board(plies[k]['fen']).fullmove_number}")
                elif way and any(chess.Board(plies[n]["fen"]).is_check() for n, _ in way):
                    pass                                       # it had to block a check: no plan
                elif way and z != s:
                    g0, g1 = SM.value(mp, s), SM.value(plies[min(stop, len(plies) - 1)].get("map"), z)
                    if g0 is not None and g1 is not None:
                        got.append(f"the weak {p} from {sn(s)} went to {sn(z)}" + (f" and got better ({g0} to {g1})" if g1 >= g0 + 0.3 else " without getting better" if g1 <= g0 + 0.1 else ""))
                elif stop - i >= 14 and not _follow(plies, s, i, len(plies))[2]:
                    got.append(f"the weak {p} on {sn(s)} never moved")
            if not brk:
                x = next((s for s in sts if not s["castle"] and s["piece"] != chess.KING), None)
                if x:
                    z, k, way = _follow(plies, x["frm"], i, stop)
                    hit = next((k for k, t in way if t == x["to"]), None)
                    if hit is not None and not bad(hit) and 15 < ((plies[hit].get("eval_after") or {}).get("wp") or 50) < 85:
                        got.append(f"the {PN[x['piece']]} went to {sn(x['to'])} as planned ({nm(hit)})")
            res[KEY[c]] = got
    return out
