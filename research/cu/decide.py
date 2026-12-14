"""Offline decisions, claims, verification and text from a position dossier (cu.dossier).

    cl = claims(d, cfg)          # what the coach says, from the BASE numbers only
    v  = verify(cl, d)           # each claim checked against the DEEP numbers (the referee) and the game continuation
    t  = render(d, cl, cfg)      # coach text in step order, with long-term setup
    s  = setup_plan(d, cl, cfg)  # long-term plan: prevention, ready plan moves, piece setup, later breaks

The referee is fixed (REFEREE) and is never tuned: a claim is right, wrong, or unclear (the deep numbers fall in the
grey zone). Only the coach's own thresholds (cfg) are tuned. Abstaining ("unclear") is allowed and is counted as lost
coverage, not as an error.
"""
from __future__ import annotations

import chess

from . import structures as ST

DEFAULT = dict(
    tactic_gap=10.0,         # base: best move stands out by this many win% ...
    tactic_plies=4,          # ... and the line has a capture/check/promotion by the mover within these plies
    ready_loss=2.0,          # base: a plan move is ready if it loses at most this
    premature_loss=6.0,      # base: ... premature if it loses more than this (in between: playable, no claim)
    hands_over_loss=10.0,    # base: the move played hands over a tactic if it loses this much ...
    hands_over_gap=5.0,      # ... and the reply stands out by this much with a concrete line
    threat_gain=10.0,        # base: passing would cost this much win% -> a threat
    trade_noise=0.5,         # base: |trade gain| (internal pawns) needed for a trade claim
    plan_pick="first_ready",  # which plan to present as the plan: first_ready | best_value | named_first
    plan_min_value=0.0,      # presented plan's move must lose at most ready_loss + this
    plan_pv_lines=3,         # pv_* picks: how many of the base engine lines to read
    plan_pv_moves=3,         # ... and how many own moves of each line
    plan_ml_weight=0.3,      # hybrid pick: model probability + weight * share of engine lines voting for the kind
    setup_rank="knowledge",  # knowledge | engine: rank setup squares/files/breaks by support in the engine's lines
    setup_min=0,             # engine ranking: minimum support to state a step (0 none, 1 playable move, 2 in a top line)
    tactic_abstain_ml=1.01,  # abstain ("sharp, check deeper") when the learned model's tactic probability >= this
    tactic_grey=None,        # abstain when the base gap is between this and tactic_gap with a concrete line
)
REFEREE = dict(ready=4.0, premature=8.0, tactic_gap=8.0, tactic_no=5.0, hands_over=8.0, hands_over_no=4.0,
               threat=8.0, threat_no=4.0, trade=0.3, move_class_tol=1)
KMAP = {"break": "break", "majority": "passed", "against-majority": "break", "passed": "passed", "outpost": "outpost",
        "blockade": "outpost", "file": "file", "target": "target", "attack": "attack", "trade": "trade"}
KIND_TEXT = {"break": "a pawn break", "passed": "play with the passed pawn", "outpost": "a piece to a strong square",
             "file": "a rook to an open file", "target": "pressure on a weak pawn", "attack": "an attack on the king's wing",
             "trade": "a useful exchange", "prophylaxis": "prophylaxis"}
CLASSES = [(2, "best"), (5, "good"), (10, "inaccuracy"), (15, "mistake"), (999, "blunder")]


def _cls(loss: float) -> int:
    return next(i for i, (lim, _) in enumerate(CLASSES) if loss <= lim)


def _concrete(fen: str, pv: list[str], plies: int) -> bool:
    x = chess.Board(fen)
    for k, u in enumerate(pv[:plies]):
        m = chess.Move.from_uci(u)
        if k % 2 == 0 and (x.is_capture(m) or x.gives_check(m) or m.promotion):
            return True
        x.push(m)
    return False


def _root(d, depth):
    return sorted(d["root"][str(d[depth])], key=lambda x: -x["wp"])


def _mv(d, fen, u, depth):
    """Value of a move; when the move is one of the root lines of the same search depth, that line's value is used,
    so the text never contradicts the engine's top list (same move, same depth, one number)."""
    v = d["move_values"].get(f"{fen}|{u}", {}).get(str(d[depth]))
    if fen == d["fen"]:
        rl = next((x for x in d["root"][str(d[depth])] if x["move"] == u), None)
        if rl:
            v = dict(v or {"reply": []}, value=rl["wp"])
    elif d.get("null") and fen == d["null"]["fen"]:
        rl = next((x for x in d["null"]["lines"][str(d[depth])] if x["move"] == u), None)
        if rl:
            v = dict(v or {"reply": []}, value=rl["wp"])
    return v


VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def material_after(fen: str, pv: list[str], side: chess.Color, plies: int = 6) -> tuple[int, bool]:
    """Material change for `side` along a line (and whether it ends in mate against `side`)."""
    b = chess.Board(fen)

    def mat(x):
        return sum(VAL[p.piece_type] * (1 if p.color == side else -1) for p in x.piece_map().values())
    m0 = mat(b)
    worst = 0
    for i, u in enumerate(pv[:plies]):
        try:
            b.push(chess.Move.from_uci(u))
        except Exception:        # noqa: BLE001
            break
        if b.is_checkmate():
            return worst, b.turn == side
        if b.turn != side or i == len(pv[:plies]) - 1:
            worst = min(worst, mat(b) - m0) if b.turn == side else worst
    return mat(b) - m0, False


def exchange_words(fen: str, pv: list[str], side: chess.Color, plies: int = 6) -> str | None:
    """'the queen for a bishop', 'a pawn', 'a piece' ... what `side` loses along the line (None if nothing)."""
    b = chess.Board(fen)
    lost, won = [], []
    quiet = 0
    for u in pv[:plies]:
        m = chess.Move.from_uci(u)
        forced = b.is_capture(m) or b.gives_check(m) or b.is_check() or m.promotion
        if not forced:
            quiet += 1
            if quiet >= 1 and (lost or won):
                break                      # the forced part is over: count only what it won or lost
        else:
            quiet = 0
        cap = b.piece_at(m.to_square) if b.is_capture(m) else None
        if b.is_en_passant(m):
            cap = chess.Piece(chess.PAWN, not b.turn)
        if cap:
            (lost if cap.color == side else won).append(cap.piece_type)
        b.push(m)
        if b.is_checkmate():
            return "mate"
    net = sum(VAL[x] for x in lost) - sum(VAL[x] for x in won)
    if net <= 0 or not lost:
        return None
    nm = {chess.PAWN: "a pawn", chess.KNIGHT: "a knight", chess.BISHOP: "a bishop", chess.ROOK: "a rook",
          chess.QUEEN: "the queen"}
    big = max(lost, key=lambda x: VAL[x])
    if won:
        got = max(won, key=lambda x: VAL[x])
        if VAL[big] - VAL[got] == net and VAL[big] > VAL[got]:
            return "the exchange" if (big, got) in ((chess.ROOK, chess.KNIGHT), (chess.ROOK, chess.BISHOP)) \
                else f"{nm[big]} for {nm[got]}"
    return {1: "a pawn", 2: "two pawns", 3: "a piece", 4: "a piece and a pawn", 5: "a rook", 6: "a rook and a pawn",
            9: "the queen"}.get(net, f"{net} points of material")


def loss_words(delta: int, mated: bool) -> str:
    if mated:
        return "it walks into mate"
    if delta <= -9:
        return "it loses the queen"
    if delta <= -5:
        return "it loses a rook"
    if delta <= -3:
        return "it loses a piece"
    if delta == -2:
        return "it loses the exchange or two pawns"
    if delta == -1:
        return "it loses a pawn"
    return "the position gets worse"


def forcing_facts(b: chess.Board) -> list[str]:
    """Things a player must see first: own pieces en prise, enemy pieces en prise, pinned pieces, check."""
    out = []
    us = b.turn
    nm = {chess.WHITE: "White's", chess.BLACK: "Black's"}
    if b.is_check():
        out.append("the king is in check")
    for side, who in ((us, "own"), (not us, "enemy")):
        for sq, p in b.piece_map().items():
            if p.color != side or p.piece_type in (chess.KING, chess.PAWN):
                continue
            att = b.attackers(not side, sq)
            if not att:
                continue
            low = min(VAL[b.piece_type_at(a)] for a in att)
            if not b.is_attacked_by(side, sq) or low < VAL[p.piece_type]:
                out.append(f"{nm[side]} {chess.piece_name(p.piece_type)} on {chess.square_name(sq)} is en prise")
    for sq in b.pieces(chess.PAWN, us):
        if b.is_attacked_by(not us, sq) and not b.is_attacked_by(us, sq):
            out.append(f"{nm[us]} pawn on {chess.square_name(sq)} is attacked and undefended")
    for sq, p in b.piece_map().items():
        if p.color == us and p.piece_type not in (chess.KING, chess.PAWN) and b.is_pinned(us, sq):
            out.append(f"{nm[us]} {chess.piece_name(p.piece_type)} on {chess.square_name(sq)} is pinned")
    return out[:3]


def settled(fen: str, pv: list[str], max_plies: int = 6) -> chess.Board:
    """The position after the forced part of a line: captures, checks and recaptures are played out."""
    b = chess.Board(fen)
    for u in pv[:max_plies]:
        m = chess.Move.from_uci(u)
        forced = b.is_capture(m) or b.gives_check(m) or b.is_check() or \
            (b.move_stack and b.move_stack[-1].to_square == m.to_square)
        if not forced:
            break
        b.push(m)
    return b


import functools
import re


@functools.lru_cache(maxsize=200_000)
def kinds_of(fen: str, u: str) -> frozenset:
    b = chess.Board(fen)
    try:
        m = ST.move_vs_plans(b, chess.Move.from_uci(u))
    except Exception:            # noqa: BLE001
        return frozenset()
    ks = {KMAP[x["kind"]] for x in m["serves"] if x["kind"] in KMAP}
    if m["prevents_levers"]:
        ks.add("prophylaxis")
    return frozenset(ks)


# ------------------------------------------------------------------------------------------------ claims
def claims(d: dict, cfg: dict | None = None) -> list[dict]:
    c = dict(DEFAULT, **(cfg or {}))
    out = []
    root = _root(d, "base")
    if not root:
        return out
    best = root[0]
    gap = best["wp"] - root[1]["wp"] if len(root) > 1 else 50.0
    mate = best["mate"] is not None and best["mate"] > 0
    conc = _concrete(d["fen"], best["pv"], c["tactic_plies"])
    tac = mate or (gap >= c["tactic_gap"] and conc)
    val = bool(tac)
    if not tac and ((d.get("ml_p_tactic") or 0) >= c["tactic_abstain_ml"]
                    or (c["tactic_grey"] is not None and gap >= c["tactic_grey"] and conc)):
        val = None                                   # sharp: the coach says it is unclear rather than guess
    out.append(dict(type="tactic", value=val, move=best["move"], san=best["san"], gap=round(gap, 1)))
    # threat if we passed
    nl = d.get("null", {}).get("lines", {}).get(str(d["base"]))
    if nl:
        gain = nl[0]["wp"] - (100 - best["wp"])
        if gain >= c["threat_gain"] and _concrete(d["null"]["fen"], nl[0]["pv"], 4):
            them = not chess.Board(d["fen"]).turn
            delta, mated = material_after(d["null"]["fen"], nl[0]["pv"], not them)
            mate = (nl[0]["mate"] is not None and nl[0]["mate"] > 0) or mated
            ew = exchange_words(d["null"]["fen"], nl[0]["pv"], not them)
            out.append(dict(type="threat", value=True, san=nl[0]["san"], gain=round(gain, 1), line=nl[0]["pv"][:4],
                            mate=mate, words=("it would be mate" if mate else (f"it would win {ew}" if ew else
                                              f"it would cut your winning chances by about {gain:.0f}%"))))
    if d["phase"] != "middlegame":
        return out
    # plans of the side to move: ready / premature (playable = no claim)
    b0 = chess.Board(d["fen"])
    for p in d["plans"]:
        mvs = p["moves"]
        if p["kind"] == "file":       # rook moves to the file only (not queen moves, not captures)
            mvs = [u for u in mvs if b0.piece_type_at(chess.Move.from_uci(u).from_square) == chess.ROOK
                   and not b0.is_capture(chess.Move.from_uci(u))]
        vals = [(u, _mv(d, d["fen"], u, "base")) for u in mvs]
        vals = [(u, v) for u, v in vals if v]
        if not vals:
            continue
        u, v = max(vals, key=lambda t: t[1]["value"])
        loss = best["wp"] - v["value"]
        st = "ready" if loss <= c["ready_loss"] else ("premature" if loss > c["premature_loss"] else None)
        if st:
            ref = v["reply"][0] if v.get("reply") else None
            after = chess.Board(d["fen"])
            mover = after.turn
            after.push(chess.Move.from_uci(u))
            words, by_tac = None, False
            if st == "premature" and ref:
                delta, mated = material_after(after.fen(), ref["pv"], mover)
                ew = exchange_words(after.fen(), ref["pv"], mover)
                words = "it walks into mate" if mated or ew == "mate" else (
                    f"it loses {ew}" if ew else f"winning chances drop by {loss:.0f}%")
                by_tac = mated or delta <= -1
                if loss >= c.get("veto_loss", 25.0) and delta <= -3:
                    continue                       # a move that simply drops material is not a plan: say nothing
            th = next((x for x in out if x["type"] == "threat"), None)
            ptxt = p["text"]
            if p["kind"] == "file":
                ptxt = f"rooks to the {chess.FILE_NAMES[chess.square_file(chess.Move.from_uci(u).to_square)]}-file"
            out.append(dict(type="plan_" + st, kind=p["kind"], source=p["source"], text=ptxt, move=u,
                            san=chess.Board(d["fen"]).san(chess.Move.from_uci(u)), loss=round(loss, 1),
                            refutation=ref["san"] if ref and st == "premature" else None, words=words,
                            by_tactic=by_tac, threat_unmet=bool(th and ref and ref["san"] == th["san"]),
                            note=p.get("note")))
    # the opponent's plans if it were their move
    if d.get("opp_plans") and d.get("null"):
        nroot = d["null"]["lines"][str(d["base"])]
        for p in d["opp_plans"]:
            vals = [(u, _mv(d, d["null"]["fen"], u, "base")) for u in p["moves"]]
            vals = [(u, v) for u, v in vals if v]
            if not vals or p["kind"] not in ("break", "outpost"):
                continue
            u, v = max(vals, key=lambda t: t[1]["value"])
            loss = nroot[0]["wp"] - v["value"]
            if loss <= c["ready_loss"]:
                out.append(dict(type="opp_ready", kind=p["kind"], text=p["text"], move=u,
                                san=chess.Board(d["null"]["fen"]).san(chess.Move.from_uci(u)), loss=round(loss, 1)))
    # the move played
    if d.get("game_move"):
        v = _mv(d, d["fen"], d["game_move"], "base")
        if v:
            loss = max(0.0, best["wp"] - v["value"])
            cl = dict(type="move_class", move=d["game_move"], loss=round(loss, 1), cls=_cls(loss))
            out.append(cl)
            rep = v["reply"]
            if rep:
                a = chess.Board(d["fen"])
                a.push(chess.Move.from_uci(d["game_move"]))
                rgap = rep[0]["wp"] - rep[1]["wp"] if len(rep) > 1 else 50.0
                ho = loss >= c["hands_over_loss"] and rgap >= c["hands_over_gap"] and _concrete(a.fen(), rep[0]["pv"], 4)
                out.append(dict(type="hands_over", value=bool(ho), loss=round(loss, 1), reply=rep[0]["san"]))
    # trades
    for t in d.get("trades") or []:
        if t["gain_base"] is not None and c["trade_noise"] <= abs(t["gain_base"]) <= c.get("trade_tactical", 4.0):
            out.append(dict(type="trade", side=t["side"], what=t["what"], wants=t["gain_base"] > 0, why=t["why"],
                            rule_want=t["want"], gain=t["gain_base"]))
    # the plan to present (long-term)
    ready = [x for x in out if x["type"] == "plan_ready"]
    if c["plan_pick"] in ("pv_line", "pv_consensus", "ml_top", "hybrid", "prior"):
        votes = {}
        for ln in root[:c["plan_pv_lines"]]:
            if best["wp"] - ln["wp"] > c["ready_loss"] + 1:
                continue
            b = chess.Board(d["fen"])
            seen = set()
            for i, u in enumerate(ln["pv"][:2 * c["plan_pv_moves"]]):
                if i % 2 == 0:
                    seen |= kinds_of(b.fen(), u)
                b.push(chess.Move.from_uci(u))
            for k in seen:
                votes[k] = votes.get(k, 0) + 1
        need = 2 if c["plan_pick"] == "pv_consensus" else 1
        cands = sorted([(n, k) for k, n in votes.items() if n >= need and k != "prophylaxis"], reverse=True)
        mlk = dict(d.get("ml_kinds") or [])
        if c["plan_pick"] == "ml_top" and mlk:
            k0 = max((k for k in mlk if k != "prophylaxis"), key=lambda k: mlk[k], default=None)
            cands = [(1, k0)] if k0 else []
        elif c["plan_pick"] == "hybrid" and (mlk or votes):
            nl = max(1, min(c["plan_pv_lines"], len(root)))
            sc = {k: mlk.get(k, 0.0) + c["plan_ml_weight"] * votes.get(k, 0) / nl for k in set(mlk) | set(votes)
                  if k != "prophylaxis"}
            cands = [(1, max(sc, key=sc.get))] if sc else []
        elif c["plan_pick"] == "prior":
            cands = [(1, c.get("prior_kind", "target"))]
        if cands:
            k = cands[0][1]
            item = next((x for x in ready if x["kind"] == k), None)
            if item:
                out.append(dict(type="the_plan", kind=k, text=item["text"], move=item["move"], san=item["san"],
                                votes=cands[0][0]))
            else:
                carrier, prep = None, []
                bb = chess.Board(d["fen"])
                for i, u in enumerate(root[0]["pv"][:2 * c["plan_pv_moves"]]):
                    mm = chess.Move.from_uci(u)
                    if i % 2 == 0 and k in kinds_of(bb.fen(), u):
                        carrier = (bb.san(mm), u)
                        break
                    if i % 2 == 0 and not bb.is_capture(mm):
                        prep.append(bb.san(mm))
                    bb.push(mm)
                if carrier:
                    txt = KIND_TEXT[k] + (f": prepare it with {', '.join(prep)}, then {carrier[0]}" if prep
                                          else f" with {carrier[0]}")
                    out.append(dict(type="the_plan", kind=k, text=txt, move=carrier[1], san=carrier[0],
                                    votes=cands[0][0], from_line=True, prep=prep))
        return out
    if ready:
        if c["plan_pick"] == "best_value":
            pick = min(ready, key=lambda x: x["loss"])
        elif c["plan_pick"] == "named_first":
            named = [x for x in ready if not x["source"].startswith("generic")]
            pick = named[0] if named else ready[0]
        else:
            pick = ready[0]
        if pick["loss"] <= c["ready_loss"] + c["plan_min_value"]:
            out.append(dict(type="the_plan", kind=pick["kind"], text=pick["text"], move=pick["move"], san=pick["san"]))
    return out


# ------------------------------------------------------------------------------------------------ verification
def verify(cl: list[dict], d: dict) -> list[dict]:
    R = REFEREE
    deep = _root(d, "deep")
    if not deep:
        return []
    dbest = deep[0]
    out = []
    for x in cl:
        v = "unclear"
        if x["type"] == "tactic":
            dgap = dbest["wp"] - deep[1]["wp"] if len(deep) > 1 else 50.0
            dmate = dbest["mate"] is not None and dbest["mate"] > 0
            truth_yes = dmate or (dgap >= R["tactic_gap"] and _concrete(d["fen"], dbest["pv"], 4))
            truth_no = not dmate and dgap < R["tactic_no"]
            if x["value"] is None:
                v = "abstain"
            elif x["value"]:
                v = "right" if truth_yes else ("wrong" if truth_no else "unclear")
            else:
                v = "right" if truth_no else ("wrong" if truth_yes else "unclear")
        elif x["type"] == "threat":
            nl = d["null"]["lines"][str(d["deep"])]
            gain = nl[0]["wp"] - (100 - dbest["wp"])
            v = "right" if gain >= R["threat"] else ("wrong" if gain < R["threat_no"] else "unclear")
        elif x["type"] in ("plan_ready", "plan_premature"):
            dv = _mv(d, d["fen"], x["move"], "deep")
            if dv:
                dl = dbest["wp"] - dv["value"]
                if x["type"] == "plan_ready":
                    v = "right" if dl <= R["ready"] else ("wrong" if dl >= R["premature"] else "unclear")
                else:
                    v = "right" if dl >= R["premature"] else ("wrong" if dl <= R["ready"] else "unclear")
        elif x["type"] == "opp_ready":
            dv = _mv(d, d["null"]["fen"], x["move"], "deep")
            nd = d["null"]["lines"][str(d["deep"])]
            if dv:
                dl = nd[0]["wp"] - dv["value"]
                v = "right" if dl <= R["ready"] else ("wrong" if dl >= R["premature"] else "unclear")
        elif x["type"] == "move_class":
            dv = _mv(d, d["fen"], x["move"], "deep")
            if dv:
                dc = _cls(max(0.0, dbest["wp"] - dv["value"]))
                v = "right" if abs(dc - x["cls"]) <= R["move_class_tol"] - 1 else (
                    "wrong" if abs(dc - x["cls"]) > R["move_class_tol"] else "unclear")
        elif x["type"] == "hands_over":
            dv = _mv(d, d["fen"], d["game_move"], "deep")
            if dv:
                dl = dbest["wp"] - dv["value"]
                if x["value"]:
                    v = "right" if dl >= R["hands_over"] else ("wrong" if dl < R["hands_over_no"] else "unclear")
                else:
                    v = "right" if dl < R["hands_over_no"] else ("wrong" if dl >= R["hands_over"] else "unclear")
        elif x["type"] == "trade":
            t = next(t for t in d["trades"] if t["side"] == x["side"] and t["what"] == x["what"])
            g = t["gain_deep"]
            v = "unclear" if abs(g) < R["trade"] else ("right" if (g > 0) == x["wants"] else "wrong")
        elif x["type"] == "the_plan":
            # long-term, judged twice: by the game (what the champion did with the next three own moves; independent)
            # and by the deep engine line (not independent of a plan read from the base engine line)
            def seq_kinds(full):
                b, ks = chess.Board(d["fen"]), set()
                for i, u in enumerate(full[:6]):
                    if not u:
                        break
                    if i % 2 == 0:
                        ks |= kinds_of(b.fen(), u)
                    try:
                        b.push(chess.Move.from_uci(u))
                    except Exception:   # noqa: BLE001
                        break
                return ks
            kg = seq_kinds([d["game_move"]] + d["game_next"])
            kp = seq_kinds(dbest["pv"])
            out.append(dict(x, type="the_plan_engine", verdict="right" if x["kind"] in kp else "wrong"))
            v = "right" if x["kind"] in kg else "wrong"
        out.append(dict(x, verdict=v))
    return out


def score(verified: list[list[dict]], n_positions: int) -> dict:
    """Per claim type: count, right, wrong, unclear, error rate (wrong / (right + wrong)), coverage per position."""
    agg = {}
    for vs in verified:
        for x in vs:
            key = x["type"] + (":" + str(x["value"]) if x["type"] in ("tactic", "hands_over") else "")
            a = agg.setdefault(key, dict(n=0, right=0, wrong=0, unclear=0, abstain=0))
            a["n"] += 1
            a[x["verdict"]] += 1
    for k, a in agg.items():
        dec = a["right"] + a["wrong"]
        a["error"] = round(a["wrong"] / dec, 3) if dec else None
        a["coverage"] = round(a["n"] / max(1, n_positions), 3)
    return agg


# ------------------------------------------------------------------------------------------------ long-term setup
def king_attack(d: dict) -> str | None:
    """'us' if the engine's main line attacks the opponent's king, 'them' if it is our king under attack."""
    root = _root(d, "base")
    if not root:
        return None
    b = chess.Board(d["fen"])
    us = b.turn
    score = {True: 0, False: 0}
    for u in root[0]["pv"][:8]:
        m = chess.Move.from_uci(u)
        mover = b.turn
        k = b.king(not mover)
        zone = set(chess.SquareSet(chess.BB_KING_ATTACKS[k])) | {k} if k is not None else set()
        if b.gives_check(m) or (m.to_square in zone and b.piece_type_at(m.from_square) != chess.KING):
            score[mover == us] += 1
        b.push(m)
    if not (b.pieces(chess.QUEEN, chess.WHITE) and b.pieces(chess.QUEEN, chess.BLACK)):
        return None                       # the line trades queens: that is simplification, not an attack
    if score[True] >= 2 and score[True] > score[False]:
        return "us"
    if score[False] >= 2 and score[False] > score[True]:
        return "them"
    return None


def setup_plan(d: dict, cl: list[dict], cfg: dict | None = None) -> list[dict]:
    """Long-term plan for the side to move, in setup -> break -> follow-up shape, read from the position after the
    forced part of the engine's line (so it never relies on a pawn that is about to be exchanged):
      0 meet the threat; 1 stop an advanced enemy passed pawn; 2 king to the centre without queens;
      3 prevent the opponent's ready plan; 4 the plan now; 5 piece placement; 6 the break; 7 follow-up."""
    steps, seen = [], set()

    def add(step, text, kind=None):
        key = (kind, text.split(":")[0].split(",")[0])
        if key not in seen:
            seen.add(key)
            steps.append(dict(step=step, text=text, kind=kind))
    b0 = chess.Board(d["fen"])
    us = b0.turn
    root = _root(d, "base")
    sb = settled(d["fen"], root[0]["pv"]) if root else b0
    th = [x for x in cl if x["type"] == "threat"]
    if th:
        ans = root[0]["san"] if root else None
        add("defend", f"meet the threat {th[0]['san']}" + (f" with {ans}" if ans else " first"))
    bal = ST.pawn_balance(sb)
    op = bal["profile"]["black" if us else "white"]
    # king safety first: does the engine's main line attack a king?
    att = king_attack(d)
    if att == "us":
        add("attack", "attack the king: the engine's line "
            + b0.variation_san([chess.Move.from_uci(u) for u in root[0]["pv"][:4]]) + " goes for it; keep the queens on")
    elif att == "them":
        add("defend-king", "defend the king first: the opponent's pieces are aiming at it; trade the attackers if you can")
    me = bal["profile"]["white" if us else "black"]
    for p in me["passed"]:
        if p["rank"] >= 4:
            add("passer", f"push the passed pawn on {p['square']} when it is safe, with a rook behind it", "passed")
            break
    for p in op["passed"]:
        if p["rank"] >= 4 and p["stop"]:
            add("blockade", f"stop the enemy passed pawn on {p['square']}: blockade it on {p['stop']} and keep the "
                            f"blockader", "outpost")
    if not (sb.pieces(chess.QUEEN, chess.WHITE) or sb.pieces(chess.QUEEN, chess.BLACK)):
        k = sb.king(us)
        if k is not None and chess.square_file(k) in (0, 1, 6, 7):
            add("king", "bring the king towards the centre: without queens it is a strong piece")
    for x in [x for x in cl if x["type"] == "opp_ready"][:1]:
        dest = chess.square_name(chess.Move.from_uci(x["move"]).to_square)
        goal = x["text"].split(":")[0]
        add("prevent", f"prevent the opponent's {goal} (they want {x['san']}"
            + (f", heading for {goal.split()[-1]}" if x["kind"] == "outpost" and dest not in goal else "") + ")")
    tp = [x for x in cl if x["type"] == "the_plan"]
    if tp and steps and steps[0]["step"] == "defend" and root and tp[0]["move"] == root[0]["move"]:
        tp = []                                       # the plan move is the answer to the threat: said once
    if tp:
        x = tp[0]
        if x.get("from_line"):
            add("now", _clean(x["text"]), x["kind"])
        else:
            pr = next((y for y in cl if y["type"] == "plan_premature" and y["move"] == x["move"]), None)
            add("now", f"{_clean(x['text'].split(':')[0])}, starting with {x['san']}"
                + (f" (not yet: {pr['refutation']} refutes it now)" if pr else ""), x["kind"])
    plans = ST.analyse(sb)["plans"][us]
    named = [p for p in plans if not p["source"].startswith("generic")]
    heavy = bool(sb.pieces(chess.ROOK, us))
    bad_routes = {x["move"] for x in cl if x["type"] == "plan_premature"}
    c = dict(DEFAULT, **(cfg or {}))
    if c["setup_rank"] == "engine":
        return _setup_engine(d, cl, c, sb, us, steps, add, named + plans, heavy)
    have_n = bool(sb.pieces(chess.KNIGHT, us))
    for p in named + plans:
        if p["kind"] in ("outpost", "blockade") and p.get("squares"):
            sq = p["squares"][0]
            who = "a knight" if have_n else "a piece"
            add("setup", f"put {who} on {sq} ({'a strong square no pawn can attack' if p['kind'] == 'outpost' else 'the blockade square'})",
                "outpost")
            steps[-1]["square"] = sq
            break
    done_files = {k for k in seen if k[0] == "file"}
    for p in named + plans:
        if p["kind"] == "file" and heavy and p.get("files") and not done_files:
            add("setup", f"rooks to the {p['files'][0]}-file", "file")
            steps[-1]["file"] = p["files"][0]
            break
    prem = [x for x in cl if x["type"] == "plan_premature" and x["kind"] == "break" and not x.get("threat_unmet")]
    for p in named + [p for p in plans if p["source"] in ("generic:chain-base", "generic:majority")]:
        if p["kind"] in ("break", "majority") and p.get("to"):
            pr = next((x for x in prem if x["san"].replace("x", "").endswith(p["to"])), None)
            add("break", f"then the break {p['text'].split(':')[0]}"
                + (f" (not yet: now it fails to {pr['refutation']}, {pr['words']})" if pr else ""), "break")
            steps[-1]["to"] = p["to"]
            break
    for t_ in [x for x in cl if x["type"] == "trade" and x["side"] == d["turn"]][:1]:
        if any(s["step"] == "attack" for s in steps) and t_["what"] == "queens" and t_["wants"]:
            continue
        add("follow-up", f"{'aim to trade' if t_['wants'] else 'avoid trading'} {t_['what']}")
    _ = bad_routes
    return steps[:5]


# ------------------------------------------------------------------------------------------------ text
def _pv_own_moves(d: dict, lines: int = 3, plies: int = 10) -> list[tuple[str, str]]:
    out = []
    for ln in _root(d, "base")[:lines]:
        b = chess.Board(d["fen"])
        for i, u in enumerate(ln["pv"][:plies]):
            if i % 2 == 0:
                out.append((b.fen(), u))
            try:
                b.push(chess.Move.from_uci(u))
            except Exception:    # noqa: BLE001
                break
    return out


def _setup_engine(d, cl, c, sb, us, steps, add, plans, heavy):
    """Setup steps ranked by support in the engine's own top lines (2) or a playable plan move now (1)."""
    pvm = _pv_own_moves(d)
    root = _root(d, "base")
    playable = {x["move"] for x in cl if x["type"] == "plan_ready"}
    for p in d.get("plans") or []:
        for u in p["moves"]:
            v = _mv(d, d["fen"], u, "base")
            if v and root and root[0]["wp"] - v["value"] <= c["premature_loss"]:
                playable.add(u)

    def support(test):
        if any(test(chess.Board(f), chess.Move.from_uci(u)) for f, u in pvm):
            return 2
        b0 = chess.Board(d["fen"])
        if any(test(b0, chess.Move.from_uci(u)) for u in playable):
            return 1
        return 0
    cands = []
    failed_sq = {chess.square_name(chess.Move.from_uci(x["move"]).to_square) for x in cl if x["type"] == "plan_premature"}
    for p in plans:
        if p["kind"] in ("outpost", "blockade") and p.get("squares"):
            for sq in [s for s in p["squares"] if s not in failed_sq][:3]:
                s = support(lambda b, m, sq=sq: chess.square_name(m.to_square) == sq
                            and b.piece_type_at(m.from_square) not in (chess.PAWN, chess.KING))
                txt = ("a strong square no pawn can attack" if p["source"] == "generic:outpost" else "a strong square") \
                    if p["kind"] == "outpost" else "the blockade square"
                cands.append((s, "setup", f"put a piece on {sq} ({txt})", "outpost", dict(square=sq)))
        if p["kind"] == "file" and heavy and p.get("files"):
            for fl in p["files"][:3]:
                s = support(lambda b, m, fl=fl: b.piece_type_at(m.from_square) == chess.ROOK
                            and chess.FILE_NAMES[chess.square_file(m.to_square)] == fl)
                cands.append((s, "setup", f"rooks to the {fl}-file", "file", dict(file=fl)))
        if p["kind"] in ("break", "majority") and p.get("to"):
            to = p["to"]
            s = support(lambda b, m, to=to: b.piece_type_at(m.from_square) == chess.PAWN
                        and chess.square_name(m.to_square) == to)
            head = p["text"].split(":")[0]
            if head.startswith("pawn lever "):
                mv_, _, tgt_ = head[len("pawn lever "):].partition(" against ")
                head = f"{mv_} (against {tgt_})"
            cands.append((s, "break", f"then the break {head}", "break", dict(to=to)))
    now_kinds = {s.get("kind") for s in steps if s["step"] == "now"}
    for kind in ("outpost", "file", "break"):
        if kind in now_kinds:
            continue                                  # the plan for now already is this kind
        best = sorted([x for x in cands if x[3] == kind], key=lambda x: -x[0])
        if best and best[0][0] >= c["setup_min"]:
            s, step, text, k, tgt = best[0]
            if tgt.get("file") and any(chess.FILE_NAMES[chess.square_file(r)] == tgt["file"] for r in sb.pieces(chess.ROOK, us)):
                continue                                  # a rook is already on that file
            if tgt.get("square"):
                occ = sb.piece_at(chess.parse_square(tgt["square"]))
                if occ and occ.color == us:
                    text = f"keep the {chess.piece_name(occ.piece_type)} on {tgt['square']} (a strong square)"
            n0 = len(steps)
            add(step, text, k)
            if len(steps) > n0:
                steps[-1].update(tgt)
    attacking = any(s["step"] == "attack" for s in steps)
    for t_ in [x for x in cl if x["type"] == "trade" and x["side"] == d["turn"]][:1]:
        if attacking and t_["what"] == "queens" and t_["wants"]:
            continue
        add("follow-up", f"{'aim to trade' if t_['wants'] else 'avoid trading'} {t_['what']}")
    return steps[:5]


def _clean(s: str) -> str:
    s = re.sub(r"\bhalf-open file ([a-h])\b(?!-)", r"the half-open \1-file", s)
    s = re.sub(r"\bopen file ([a-h])\b(?!-)", r"the open \1-file", s)
    s = s.replace("the break the ", "the ").replace("the break pawn lever ", "the break ")
    s = s.replace("the opponent's the ", "the opponent's ").replace("opponent's the ", "opponent's ")
    s = re.sub(r"(open|half-open) file\(s\) ([a-h])(?![,a-h])", r"\1 \2-file", s)
    s = re.sub(r"(open|half-open) file\(s\) ", r"\1 files ", s)
    s = re.sub(r"outpost\(s\) ([a-h][1-8])(?!,)", r"outpost \1", s)
    return s.replace("outpost(s)", "outposts").replace("file(s)", "files")


VERDICT = ["as good as the best move", "good", "an inaccuracy", "a mistake", "a blunder"]


def render(d: dict, cl: list[dict], cfg: dict | None = None) -> str:
    lines = []
    b = chess.Board(d["fen"])
    side = d["turn"].capitalize()
    root = _root(d, "base")

    def sec(title, text):
        lines.append(f"{len(lines) + 1}. {title}: {_clean(text)}")
    # 1 the evaluation, then forcing moves, threats, tactics
    tac = next(x for x in cl if x["type"] == "tactic")
    th = next((x for x in cl if x["type"] == "threat"), None)
    ff = forcing_facts(b)
    parts = []
    if root:
        w = root[0]["wp"]
        stand = ("winning" if w >= 85 else "clearly better" if w >= 65 else "slightly better" if w >= 55 else
                 "about equal" if w >= 45 else "slightly worse" if w >= 35 else "clearly worse" if w >= 15 else "losing")
        mat = sum(VAL[p.piece_type] * (1 if p.color == b.turn else -1) for p in b.piece_map().values())
        mtxt = "material is level" if mat == 0 else (f"{side} is {abs(mat)} point{'s' if abs(mat) > 1 else ''} "
                                                     f"{'up' if mat > 0 else 'down'} in material")
        parts.append(f"{side} is {stand} ({w:.0f}% winning chances; {mtxt})")
    if th:
        nb = chess.Board(d["null"]["fen"])
        tl = nb.variation_san([chess.Move.from_uci(u) for u in th["line"][:3]])
        parts.append(f"the opponent threatens {th['san']} ({tl}; {th['words']})")
        tgt = chess.Move.from_uci(th["line"][0]).to_square
        ff = [f for f in ff if chess.square_name(tgt) not in f]
    if ff:
        parts.append("; ".join(ff))
    if tac["value"] is None:
        parts.append(f"the position is sharp: check the forcing moves such as {tac['san']} before any plan")
    elif root:
        m = chess.Move.from_uci(root[0]["move"])
        line = root[0]["pv"]
        if tac["value"] or b.is_capture(m) or b.gives_check(m):
            delta, mated = material_after(d["fen"], line, b.turn)
            ew = exchange_words(d["fen"], line, not b.turn)
            short = b.variation_san([chess.Move.from_uci(u) for u in line[:3]])
            if mated:
                res = "leads to mate"
            elif ew and ew != "mate":
                res = f"wins {ew}"
            elif b.move_stack and b.move_stack[-1].to_square == m.to_square:
                res = "is the recapture"
            elif b.is_capture(m):
                res = "is an exchange that keeps the balance"
            else:
                res = "is a forcing move"
            parts.append(f"{root[0]['san']} {res} ({short})" + ("; it comes before any plan" if tac["value"] else ""))
        else:
            gave = exchange_words(d["fen"], line, b.turn, plies=8)
            if gave and gave != "mate":
                parts.append(f"the engine's line {b.variation_san([chess.Move.from_uci(u) for u in line[:4]])} gives up "
                             f"{gave} for activity")
            elif not th and not ff:
                parts.append("no forcing moves, so the plan decides")
    sec("First look", "; ".join(parts) + ".")
    if d["phase"] != "middlegame":
        sec("Phase", "not a middlegame position; the opening book or the endgame tools take over.")
        return "\n".join(lines)
    # 2 structure (from the settled position)
    sb = settled(d["fen"], root[0]["pv"]) if root else b
    st = ST.analyse(sb)
    bal = ST.pawn_balance(sb)
    sparts = [f"{n['name']}" for n in st["named"]]
    for sd in ("white", "black"):
        p = bal["profile"][sd]
        bits = []
        if p["passed"]:
            bits.append("passed pawn " + ", ".join(x["square"] for x in p["passed"]))
        for k, lab in (("doubled_isolated", "doubled isolated pawns on the"), ("hanging", "hanging pawns"),
                       ("backward", "backward pawn"), ("isolated", "isolated pawn")):
            items = p[k] if k != "isolated" else [s for s in p[k] if s[0] in "cdef"]
            if items:
                bits.append(f"{lab} {', '.join(items)}" + ("-file" if k == "doubled_isolated" else ""))
        if bits:
            sparts.append(f"{sd.capitalize()}: {', '.join(bits[:3])}")
    if sparts:
        forced = ""
        if sb.fen() != b.fen():
            forced = " after the exchanges " + chess.Board(d["fen"]).variation_san([m for m in sb.move_stack])
        sec("Structure" + forced, "; ".join(sparts) + ".")
    # the opponent's main break in this structure
    them = not b.turn
    obr = [p for p in st["plans"][them] if p["kind"] == "break" and p.get("to") and not p["source"].startswith("generic")]
    if obr:
        sec("The opponent's idea", f"{_clean(obr[0]['text'].split(':')[0])}; keep it in mind when choosing a plan.")
    # 3 plans now (merge plans failing to the same reply; unmet threat first)
    ready = [x for x in cl if x["type"] == "plan_ready"]
    prem = [x for x in cl if x["type"] == "plan_premature" and not x.get("threat_unmet")]
    parts = [f"{x['text'].split(':')[0]}: playable now with {x['san']}" for x in ready[:2]]
    byref = {}
    for x in prem:
        byref.setdefault((x["refutation"], x["words"]), []).append(x)
    for (ref, words), xs in list(byref.items())[:2]:
        names = " and ".join(x["san"] for x in xs[:3])
        if xs[0]["by_tactic"] or xs[0]["loss"] >= 15:
            parts.append(f"{names} {'fail' if len(xs) > 1 else 'fails'} to {ref} ({words})")
        else:
            parts.append(f"{names} {'are' if len(xs) > 1 else 'is'} premature ({words})")
    if any(x.get("threat_unmet") for x in cl if x["type"] == "plan_premature"):
        parts.append("the other plans all fail to the threat, so it has to be met first")
    if parts:
        sec("Plans now", "; ".join(parts) + ".")
    # 4 long-term plan
    sp = setup_plan(d, cl, cfg)
    if sp:
        sec("Long-term plan", " -> ".join(f"({i + 1}) {x['text'][5:] if i == 0 and x['text'].startswith('then ') else x['text']}"
                                         for i, x in enumerate(sp)) + ".")
    # 5 trades (one sentence)
    tr = sorted([x for x in cl if x["type"] == "trade"], key=lambda x: x["side"] != d["turn"])
    if tr:
        x = tr[0]
        reason = ("the pawn structure" if "structure" in x["why"] or "pawn" in x["why"] else
                  "king safety" if "king" in x["why"] else "the position")
        if x["wants"] != x["rule_want"]:
            reason = "piece activity and king safety, not the pawns"
        size = "clearly" if abs(x["gain"]) >= 2.0 else "slightly"
        sec("Trades", f"{x['side'].capitalize()} {size} {'benefits from' if x['wants'] else 'loses by'} trading {x['what']}; "
                      f"the reason is {reason}.")
    # 6 the move played
    mc = next((x for x in cl if x["type"] == "move_class"), None)
    if mc:
        mv = chess.Move.from_uci(mc["move"])
        san = b.san(mv)
        txt = f"{san} is " + ("the engine's choice" if root and root[0]["move"] == mc["move"] else VERDICT[mc["cls"]])
        if root and root[0]["move"] != mc["move"]:
            txt += f" ({root[0]['wp'] - mc['loss']:.0f}% against {root[0]['wp']:.0f}% for {root[0]['san']})"
        ho = next((x for x in cl if x["type"] == "hands_over"), None)
        if ho and ho["value"]:
            txt += f"; it hands the opponent a tactic ({ho['reply']})"
        elif mc["cls"] >= 2 and root:
            txt += f"; {root[0]['san']} was better"
        ks = sorted(kinds_of(d["fen"], mc["move"]) - {"prophylaxis"})
        names = {"break": "a pawn break", "passed": "play with the passed pawn", "outpost": "a piece to a strong square",
                 "file": "a rook to a file", "target": "pressure on a weak pawn", "attack": "an attack on a wing",
                 "trade": "a useful trade"}
        if ks:
            txt += "; it is " + " and ".join(names[k] for k in ks)
        sec("The move played", txt + ".")
    return "\n".join(lines)


def verify_setup(d: dict, cl: list[dict], cfg: dict | None = None, horizon: int = 10) -> list[dict]:
    """Long-term setup steps checked against the next `horizon` own moves of the game (independent of the engine):
    a piece lands on the named square, a rook reaches the named file, the named pawn break is played, or (for the
    plan 'now') the plan kind comes back."""
    steps = [s for s in setup_plan(d, cl, cfg) if s.get("kind")]
    cont = d.get("game_cont") or []
    if not steps or len(cont) < 2:
        return []
    us = chess.Board(d["fen"]).turn
    own = [(f, u) for f, u in cont if chess.Board(f).turn == us][:horizon]
    out = []
    for s in steps:
        ok = False
        for f, u in own:
            b = chess.Board(f)
            m = chess.Move.from_uci(u)
            pt = b.piece_type_at(m.from_square)
            if s.get("square") and chess.square_name(m.to_square) == s["square"] and pt not in (chess.PAWN, chess.KING):
                ok = True
            elif s.get("file") and pt == chess.ROOK and chess.FILE_NAMES[chess.square_file(m.to_square)] == s["file"]:
                ok = True
            elif s.get("to") and pt == chess.PAWN and chess.square_name(m.to_square) == s["to"]:
                ok = True
            elif not (s.get("square") or s.get("file") or s.get("to")) and s["kind"] in kinds_of(f, u):
                ok = True
            if ok:
                break
        out.append(dict(type="setup_step:" + s["step"], verdict="right" if ok else "wrong", kind=s["kind"]))
    return out
