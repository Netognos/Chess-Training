"""Middlegame plans checked against the position: static profile + structural plans + engine verdict.

    rep = middlegame_report(pool, board)        # static profile, named structures, plan status for both sides
    text = render(rep)

Middlegame only: the opening is covered by the book, the endgame by tablebases and the endgame knowledge base, so
`phase()` returns "opening" or "endgame" for those and the plan check is skipped there.

For each structural plan of a side the engine decides its status in the current position:
    ready        a move that carries out the plan is as good as the best move (loss <= READY)
    playable     it costs a little (loss <= PLAYABLE)
    premature    it costs more; the refutation line is given
    not yet      no move carries it out now; the reason is given (square occupied, pawn missing, path blocked,
                 piece too far: then the route)
The opponent's plans are checked with a null move (what they would do if it were their turn): a ready opponent
break means prevention belongs to the plan.
"""
from __future__ import annotations

import chess

from . import structures as ST
from .engine import EnginePool
from .scoring import win_pct
from .understand import san_line, value_of

READY, PLAYABLE = 2.0, 6.0
NOMINAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def phase(b: chess.Board) -> str:
    npm = sum(NOMINAL[p.piece_type] for p in b.piece_map().values() if p.piece_type != chess.PAWN)
    if b.fullmove_number <= 8 and npm >= 56:
        return "opening"
    if npm <= 26:
        return "endgame"
    return "middlegame"


# ------------------------------------------------------------------------------------------------ static profile
def _bad_bishop(b: chess.Board, sq: int) -> dict:
    col = b.color_at(sq)
    light = (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
    own = [p for p in b.pieces(chess.PAWN, col) if ((chess.square_file(p) + chess.square_rank(p)) % 2 == 1) == light]
    fixed = [p for p in own if b.piece_at(p + (8 if col else -8)) is not None] if own else []
    behind = bool(fixed) and ST.rel_rank(sq, col) < max(ST.rel_rank(p, col) for p in fixed)
    x = b.copy(stack=False)
    x.turn = col
    mob = sum(1 for m in x.pseudo_legal_moves if m.from_square == sq)
    return dict(own_pawns_same_colour=len(own), fixed=len(fixed), mobility=mob, bad=len(fixed) >= 2 and mob <= 4 and behind)


def static_profile(b: chess.Board) -> dict:
    out = {}
    for c in (chess.WHITE, chess.BLACK):
        f = ST.features(b, c)
        mat = sum(NOMINAL[p.piece_type] for p in b.piece_map().values() if p.color == c)
        x = b.copy(stack=False)
        x.turn = c
        mob = sum(1 for m in x.pseudo_legal_moves if b.piece_type_at(m.from_square) not in (chess.PAWN, chess.KING))
        bishops = {chess.square_name(s): _bad_bishop(b, s) for s in b.pieces(chess.BISHOP, c)}
        knights_on_outposts = [chess.square_name(s) for s in b.pieces(chess.KNIGHT, c) if s in f["outposts"]]
        rooks_open = [chess.square_name(s) for s in b.pieces(chess.ROOK, c)
                      if chess.FILE_NAMES[chess.square_file(s)] in f["files"]["open"] + f["files"]["half_open"]]
        seventh = [chess.square_name(s) for s in b.pieces(chess.ROOK, c) if ST.rel_rank(s, c) == 6]
        space = sum(1 for p in b.pieces(chess.PAWN, c) if ST.rel_rank(p, c) >= 4)
        out["white" if c else "black"] = dict(
            material=mat, mobility=mob,
            bishop_pair=len(b.pieces(chess.BISHOP, c)) == 2 and len(b.pieces(chess.BISHOP, not c)) < 2,
            bad_bishops=[k for k, v in bishops.items() if v["bad"]], bishops=bishops,
            knights_on_outposts=knights_on_outposts, rooks_on_open_files=rooks_open, rooks_on_seventh=seventh,
            advanced_pawns=space, passed=[chess.square_name(p["square"]) for p in f["passed"]],
            weak=sorted({chess.square_name(s) for k in ("isolated", "backward", "doubled") for s in f["weak"][k]}),
            shelter=f["shelter"])
    return out


# ------------------------------------------------------------------------------------------------ dynamic check
def _knight_route(b: chess.Board, frm: int, to: int, max_len: int = 3) -> list[int] | None:
    """Shortest knight route over squares not occupied by own pieces (captures allowed only at the end)."""
    col = b.color_at(frm)
    prev, frontier = {frm: None}, [frm]
    for _ in range(max_len):
        nxt = []
        for s in frontier:
            for t in chess.SquareSet(chess.BB_KNIGHT_ATTACKS[s]):
                if t in prev or b.color_at(t) == col:
                    continue
                prev[t] = s
                if t == to:
                    path = [t]
                    while prev[path[-1]] is not None:
                        path.append(prev[path[-1]])
                    return list(reversed(path))
                nxt.append(t)
        frontier = nxt
    return None


def _candidates(b: chess.Board, item: dict) -> tuple[list[chess.Move], str | None]:
    """Legal moves that carry out a plan item now, or the reason why there are none."""
    k = item["kind"]
    legal = list(b.legal_moves)
    if k in ("break", "majority", "against-majority") and item.get("to"):
        to = chess.parse_square(item["to"])
        ms = [m for m in legal if b.piece_type_at(m.from_square) == chess.PAWN and m.to_square == to]
        if ms:
            return ms, None
        via = [chess.parse_square(v) for v in item.get("via") or []]
        prep = [m for m in legal if b.piece_type_at(m.from_square) == chess.PAWN and m.to_square in via]
        if prep:
            return prep, "prep"
        occ = b.piece_at(to)
        f = chess.square_file(to)
        own_on_file = [p for p in b.pieces(chess.PAWN, b.turn) if chess.square_file(p) == f]
        if occ:
            return [], f"{item['to']} is occupied by a {chess.piece_name(occ.piece_type)}"
        if not own_on_file:
            return [], f"no pawn on the {chess.FILE_NAMES[f]}-file to play it"
        if any(m.to_square == to and b.piece_type_at(m.from_square) == chess.PAWN for m in b.pseudo_legal_moves):
            return [], "the pawn is pinned or the king is in the way"
        return [], f"the pawn cannot reach {item['to']} yet (path blocked or too far)"
    if k == "break":
        return [], "no pawn lever against it is available"
    if k in ("outpost", "blockade"):
        sqs = [chess.parse_square(s) for s in item.get("squares") or []]
        ms = [m for m in legal if m.to_square in sqs and b.piece_type_at(m.from_square) in (chess.KNIGHT, chess.BISHOP, chess.ROOK)]
        if ms:
            return ms, None
        for s in sqs:
            if b.color_at(s) == b.turn:
                return [], f"{chess.square_name(s)} is already occupied by an own piece"
        for n in b.pieces(chess.KNIGHT, b.turn):
            for s in sqs:
                r = _knight_route(b, n, s)
                if r:
                    first = [m for m in legal if m.from_square == n and m.to_square == r[1]]
                    if first:
                        return first, "route " + "-".join(chess.square_name(x) for x in r)
        return [], "no piece can reach it within three moves"
    if k == "file":
        fs = {chess.FILE_NAMES.index(f) for f in item.get("files") or []}
        ms = [m for m in legal if b.piece_type_at(m.from_square) == chess.ROOK and not b.is_capture(m)
              and chess.square_file(m.to_square) in fs and chess.square_file(m.from_square) not in fs]
        return (ms, None) if ms else ([], "no rook can reach the file now")
    if k == "target":
        sqs = {chess.parse_square(s) for s in item.get("squares") or []}
        ms = []
        for m in legal:
            if b.piece_type_at(m.from_square) == chess.KING:
                continue
            a = b.copy(stack=False)
            a.push(m)
            if any(s in a.attacks(m.to_square) and a.piece_type_at(s) == chess.PAWN and a.color_at(s) != b.turn for s in sqs):
                ms.append(m)
        return (ms, None) if ms else ([], "nothing can attack the target now")
    return [], None


def check_plans(pool: EnginePool, b: chess.Board, nodes: int = 400_000, per_side: int = 6,
                kinds=("break", "outpost", "file", "target", "majority", "blockade")) -> dict:
    """Status of each structural plan for the side to move, and the opponent's plans via a null move."""
    out = {}
    for who, board in (("to_move", b), ("opponent", _null(b))):
        if board is None:
            out[who] = []
            continue
        top = pool.analyse([board.fen()], nodes=nodes)[0]
        if not top.best:
            out[who] = []
            continue
        best_cp = top.best.value
        best_san = board.san(chess.Move.from_uci(top.best.pv[0]))
        plans = ST.analyse(board)["plans"][board.turn]
        plans = [p for p in plans if not p["source"].startswith("generic")] + \
                [p for p in plans if p["source"].startswith("generic")]
        rows, seen = [], set()
        for p in plans:
            if p["kind"] not in kinds:
                continue
            key = (p["kind"], p.get("to"), tuple(p.get("squares") or []), tuple(p.get("files") or []))
            if key in seen:
                continue
            seen.add(key)
            ms, note = _candidates(board, p)
            row = dict(plan=p["text"], short=p["text"].split(":")[0], source=p["source"], kind=p["kind"])
            if not ms:
                row.update(status="not yet", reason=note)
            else:
                scored = []
                for m in ms[:4]:
                    v = value_of(pool, board, m.uci(), nodes)
                    scored.append((v, m))
                v, m = max(scored, key=lambda t: t[0])
                loss = round(max(0.0, win_pct(best_cp) - win_pct(v)), 1)
                san = board.san(m)
                status = "ready" if loss <= READY else ("playable" if loss <= PLAYABLE else "premature")
                if note == "prep" or (note or "").startswith("route"):
                    status = {"ready": "preparation ready", "playable": "preparation playable"}.get(status, status)
                row.update(status=status, move=san, loss=loss, note=note if note != "prep" else "prepares it")
                if status == "premature":
                    a = board.copy(stack=False)
                    a.push(m)
                    r = pool.analyse([a.fen()], nodes=nodes)[0]
                    row["refutation"] = san_line(a, r.best.pv[:5]) if r.best else None
            rows.append(row)
            if len(rows) >= per_side:
                break
        out[who] = dict(side="White" if board.turn else "Black", best=best_san, rows=rows)
    return out


def _null(b: chess.Board) -> chess.Board | None:
    if b.is_check():
        return None
    x = b.copy(stack=False)
    x.push(chess.Move.null())
    x.ep_square = None
    return x if x.is_valid() else None


# ------------------------------------------------------------------------------------------------ report
def middlegame_report(pool: EnginePool, b: chess.Board, nodes: int = 400_000) -> dict:
    ph = phase(b)
    st = ST.analyse(b)
    rep = dict(fen=b.fen(), phase=ph, named=[dict(id=n["id"], name=n["name"], owner=n["owner"]) for n in st["named"]],
               static=static_profile(b), balance=ST.pawn_balance(b))
    if ph == "middlegame":
        rep["plans"] = check_plans(pool, b, nodes)
    else:
        rep["plans"] = None
        rep["note"] = ("opening: use the opening book and its plans" if ph == "opening"
                       else "endgame: use tablebases and the endgame knowledge base")
    return rep


def _gain(r: dict) -> str:
    g = r["engine_gain"]
    return f"the trade {'gains' if g > 0 else 'costs'} {r['side'].capitalize()} about {abs(g):.1f}"


def render_trade_checks(rows: list[dict]) -> str:
    """Sentences for check_trade_ideas results, resolving conflicts between rules by the engine."""
    s, done = [], set()
    for r in rows:
        key = (r["side"], r["what"])
        if key in done or r["verdict"] == "unclear":
            continue
        side = r["side"].capitalize()
        if r["verdict"] == "tactical":
            s.append(f"No trade verdict: a tactic is in progress ({r['tactic']}).")
            break
        if r["conflict"]:
            done.add(key)
            win = next(x for x in rows if (x["side"], x["what"]) == key and x["verdict"] == "agrees")
            lose = next(x for x in rows if (x["side"], x["what"]) == key and x["verdict"] == "disagrees")
            s.append(f"Two ideas pull {side} in different directions on trading {r['what']}: {lose['why']}, but "
                     f"{win['why']}. The engine sides with the second: {_gain(win)}.")
        elif r["verdict"] == "agrees":
            done.add(key)
            s.append(f"{side} {'wants' if r['want'] else 'should avoid'} trading {r['what']} ({r['why']}); "
                     f"the engine agrees: {_gain(r)}.")
        elif r["verdict"] == "disagrees":
            done.add(key)
            s.append(f"The rule says {side} {'wants' if r['want'] else 'should avoid'} trading {r['what']} "
                     f"({r['why']}), but the engine disagrees: {_gain(r)}.")
    return " ".join(s)


def render(rep: dict) -> str:
    s = []
    if rep.get("balance"):
        s.append(ST.describe_balance(rep["balance"]))
    if rep["named"]:
        s.append("Structure: " + "; ".join(f"{n['name']} ({n['owner']})" for n in rep["named"]) + ".")
    for side in ("white", "black"):
        p = rep["static"][side]
        bits = []
        if p["bishop_pair"]:
            bits.append("the bishop pair")
        if p["bad_bishops"]:
            bits.append("a bad bishop on " + ", ".join(p["bad_bishops"]))
        if p["knights_on_outposts"]:
            bits.append("a knight on an outpost (" + ", ".join(p["knights_on_outposts"]) + ")")
        if p["rooks_on_seventh"]:
            bits.append("a rook on the seventh rank")
        if p["passed"]:
            bits.append("a passed pawn on " + ", ".join(p["passed"]))
        if p["weak"]:
            bits.append("weak pawns on " + ", ".join(p["weak"]))
        if p["shelter"]:
            bits.append("holes in the king's shelter (" + ", ".join(p["shelter"]["holes"]) + ")")
        if bits:
            s.append(f"{side.capitalize()} has " + ", ".join(bits) + ".")
    if rep.get("note"):
        s.append(rep["note"].capitalize() + ".")
        return " ".join(s)
    pl = rep["plans"]
    for who in ("to_move", "opponent"):
        d = pl.get(who)
        if not d:
            continue
        lead = f"{d['side']} (to move)" if who == "to_move" else f"{d['side']} (if it were their move)"
        parts = []
        for r in d["rows"]:
            if r["status"] in ("ready", "preparation ready"):
                parts.append(f"{r['short']}: {r['status']} now with {r['move']}")
            elif r["status"] == "playable":
                parts.append(f"{r['short']}: playable with {r['move']} (costs a little)")
            elif r["status"] == "premature":
                parts.append(f"{r['short']}: premature, {r['move']} fails to {r.get('refutation')}")
            elif r["status"] == "not yet" and r["kind"] == "break":
                parts.append(f"{r['short']}: not possible yet ({r['reason']})")
        if parts:
            s.append(f"{lead}: " + "; ".join(parts[:4]) + ".")
        elif who == "to_move":
            s.append(f"{lead}: no structural plan is directly playable; the engine's move is {d['best']}.")
        ready = [r for r in d["rows"] if r["status"] == "ready" and r["kind"] in ("break", "outpost")]
        if who == "opponent" and ready:
            s.append(f"Prevention matters: with a free move the opponent would play {ready[0]['move']} "
                     f"({ready[0]['short']}).")
    return " ".join(s)


# ------------------------------------------------------------------------------------------------ trade ideas vs engine
def check_trade_ideas(pool: EnginePool, b: chess.Board, nodes=(300_000, 900_000), noise: float = 0.5) -> list[dict]:
    """Test every trade preference from structures.pawn_balance with the engine (cu.piece_values).

    queens        -> trade of the two queens
    minor pieces  -> mean gain over every knight/bishop for knight/bishop trade
    verdict: agrees / disagrees when the gain is beyond +-noise (internal pawns), unclear inside it.
    """
    from .piece_values import Evaluator, PieceValues
    bal = ST.pawn_balance(b)
    from .piece_values import without
    pv = PieceValues(Evaluator(pool, nodes=nodes), b)
    need = [b]
    for side in bal["trades"]:
        col = chess.WHITE if side == "white" else chess.BLACK
        for w in bal["trades"][side]:
            if w["what"] == "queens":
                need += [without(b, [a, c]) for a in b.pieces(chess.QUEEN, col) for c in b.pieces(chess.QUEEN, not col)]
            else:
                mins = [s for pt in (chess.KNIGHT, chess.BISHOP) for s in b.pieces(pt, col)]
                omins = [s for pt in (chess.KNIGHT, chess.BISHOP) for s in b.pieces(pt, not col)]
                need += [without(b, [a, c]) for a in mins for c in omins]
    pv.ev.prefetch(need)                       # only the boards the trade wishes need
    tactic = pv.tactical()
    out = []
    for side, wishes in bal["trades"].items():
        col = chess.WHITE if side == "white" else chess.BLACK
        for w in wishes:
            if w["what"] == "queens":
                pairs = [(a, c) for a in b.pieces(chess.QUEEN, col) for c in b.pieces(chess.QUEEN, not col)]
            else:
                mins = (chess.KNIGHT, chess.BISHOP)
                pairs = [(a, c) for pt in mins for a in b.pieces(pt, col) for pt2 in mins for c in b.pieces(pt2, not col)]
            gains = [g for g in (pv.trade(a, c) for a, c in pairs) if g]
            if not gains:
                continue
            g = sum(x["gain"] for x in gains) / len(gains)
            verdict = "unclear" if abs(g) < noise else ("agrees" if (g > 0) == w["want"] else "disagrees")
            if tactic:
                verdict = "tactical"
            out.append(dict(side=side, what=w["what"], want=w["want"], why=w["why"], engine_gain=round(g, 2),
                            conflict=w.get("conflict", False), tactic=tactic,
                            n_trades=len(gains), verdict=verdict,
                            expected_score_gain=round(sum(x["gain_expected"] for x in gains) / len(gains), 1)))
    return out
