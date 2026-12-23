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

from lab import structures as ST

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
    setup_min=0,             # engine ranking: minimum support to state a step (0 none, 1 playable move, 2 in one top
                             # line, 3 in two top lines, ...)
    setup_lines=3,           # engine ranking: how many of the base engine's top lines count as support ...
    setup_plies=10,          # ... and how many plies of each
    setup_tol=3.0,           # ... only lines within this many win% of the best ("the engine's best lines")
    setup_source="templates",  # templates | both: also offer squares/files the engine's lines aim for (consensus)
    setup_consensus=2,       # engine-sourced squares/files/levers must appear in this many top lines
    setup_min_break=None,    # minimum support for a pawn break (None: setup_min)
    plan_tol=None,           # the_plan: lines within this many win% of the best vote (None: ready_loss + 1)
    setup_break_idea=False,  # a break below the support threshold is offered as a labelled idea for later (scored apart)
    setup_fallback=False,    # with no other plan step, offer the best structural idea, labelled "a typical plan"
    setup_fallback_min=0,    # ... if its support is at least this
    plan_skip_forced=False,  # the_plan: read the plan after the forced part of each line (captures, checks)
    tactic_abstain_ml=1.01,  # abstain ("sharp, check deeper") when the learned model's tactic probability >= this
    tactic_grey=None,        # abstain when the base gap is between this and tactic_gap with a concrete line
)
REFEREE = dict(ready=4.0, premature=8.0, tactic_gap=8.0, tactic_no=5.0, hands_over=8.0, hands_over_no=4.0,
               threat=8.0, threat_no=4.0, trade=0.3, move_class_tol=1)
KMAP = {"break": "break", "majority": "passed", "against-majority": "break", "passed": "passed", "outpost": "outpost",
        "blockade": "outpost", "file": "file", "target": "target", "attack": "attack", "trade": "trade"}
KIND_TEXT = {"break": "a pawn break", "passed": "play with the passed pawn", "outpost": "a piece to a strong square",
             "file": "a rook to an open or half-open file", "target": "pressure on a weak pawn", "attack": "an attack on the king's wing",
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
    for k_, u in enumerate(pv[:plies + 4]):
        m = chess.Move.from_uci(u)
        if k_ >= plies and not (b.is_capture(m) or b.is_check()):
            break                          # past the window: only finish an exchange that is under way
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
    from cu.review import material_words      # name it by the pieces on both sides, net of swaps
    w = material_words(lost, won)
    if w:
        return w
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
            from cu.tactic_words import see_square
            # en prise means the opponent wins material by taking it (static exchange), not merely "attacked";
            # the capture must be possible: the capturing side to move (or after a pass), not in check, legal
            x_ = b.copy(stack=False)
            if x_.turn == side:
                if x_.is_check():
                    continue
                x_.push(chess.Move.null())
            if x_.is_check() or not any(mm.to_square == sq and x_.is_capture(mm) for mm in x_.legal_moves):
                continue
            if see_square(b, sq, not side) > 0:
                out.append(f"{nm[side]} {chess.piece_name(p.piece_type)} on {chess.square_name(sq)} is en prise")
    for sq in b.pieces(chess.PAWN, us):
        if b.is_attacked_by(not us, sq) and not b.is_attacked_by(us, sq):
            out.append(f"{nm[us]} pawn on {chess.square_name(sq)} is attacked and undefended")
    for sq, p in b.piece_map().items():
        if p.color == us and p.piece_type not in (chess.KING, chess.PAWN) and b.is_pinned(us, sq):
            out.append(f"{nm[us]} {chess.piece_name(p.piece_type)} on {chess.square_name(sq)} is pinned")
    return out[:3]


def _forced_len(fen: str, pv: list[str], max_plies: int = 6) -> int:
    """Number of plies at the start of a line that are forced (as in settled)."""
    return len(settled(fen, pv, max_plies).move_stack)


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


def _wing_text(b: chess.Board, m: chess.Move) -> str:
    """'an attack on the king' when the move is on the wing of the enemy king, else 'space on the queenside/kingside'."""
    f = chess.square_file(m.to_square)
    wing = "queenside" if f <= 3 else "kingside"
    k = b.king(not b.turn)
    if k is not None and chess.square_file(k) not in (3, 4) and (chess.square_file(k) <= 3) == (f <= 3) \
            and abs(chess.square_file(k) - f) <= 2 and b.pieces(chess.QUEEN, b.turn):   # no king attack without queens
        return f"an attack on the {wing}, where the enemy king is"
    return f"play on the {wing}"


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
            b_ = chess.Board(d["fen"])
            best_cap = b_.is_capture(chess.Move.from_uci(best["move"]))
            # a threat must win material or mate; when the best move is itself a capture (often taking back in the
            # middle of an exchange), "what if you passed" is not a threat but the exchange not being finished
            if not (mate or ew) or (best_cap and not mate):
                pass
            else:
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
        # the move shown for a plan must work toward it: it goes to, or attacks, a square the plan names
        import re as _re_p
        sqs_ = {chess.parse_square(q) for q in _re_p.findall(r"\b[a-h][1-8]\b", p["text"])}
        if sqs_ and p["kind"] not in ("break", "lever", "file"):
            def _toward(u_):
                m_ = chess.Move.from_uci(u_)
                a_ = chess.Board(d["fen"])
                a_.push(m_)
                return m_.to_square in sqs_ or bool(set(a_.attacks(m_.to_square)) & sqs_)
            vals = [(u_, v_) for u_, v_ in vals if _toward(u_)]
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
        tol = c["plan_tol"] if c.get("plan_tol") is not None else c["ready_loss"] + 1
        us0 = chess.Board(d["fen"]).turn
        for ln in root[:c["plan_pv_lines"]]:
            if best["wp"] - ln["wp"] > tol:
                continue
            b = chess.Board(d["fen"])
            seen = set()
            st = _forced_len(d["fen"], ln["pv"]) if c.get("plan_skip_forced") else 0
            for i, u in enumerate(ln["pv"][:st + 2 * c["plan_pv_moves"]]):
                if i >= st and b.turn == us0:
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
                st = _forced_len(d["fen"], root[0]["pv"]) if c.get("plan_skip_forced") else 0
                for i, u in enumerate(root[0]["pv"][:st + 2 * c["plan_pv_moves"]]):
                    mm = chess.Move.from_uci(u)
                    if bb.turn == us0 and k in kinds_of(bb.fen(), u):
                        carrier = (bb.san(mm), u)
                        break
                    if bb.turn == us0 and not bb.is_capture(mm):
                        prep.append(bb.san(mm))
                    bb.push(mm)
                if carrier:
                    head = KIND_TEXT[k]
                    if k == "passed" and not ST.pawn_balance(chess.Board(d["fen"]))["profile"][
                            "white" if us0 == chess.WHITE else "black"]["passed"]:
                        head = "advance the pawn majority"
                    if k == "attack":
                        head = _wing_text(chess.Board(d["fen"]), chess.Move.from_uci(carrier[1]))
                    txt = head + (f": prepare it with {', '.join(prep)}, then {carrier[0]}" if prep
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
            if d.get("refs"):
                kr = set(kg)
                for ln in d["refs"]:
                    kr |= seq_kinds(ln["pv"])
                out.append(dict(x, type="the_plan_fair", verdict="right" if x["kind"] in kr else "wrong"))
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
        text = text.replace("the break the opponent's", "the break against the opponent's")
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
    if root and root[0]["wp"] < 15 and root[0]["mate"] is None:
        add("critical", "the position is critical: concrete defensive moves come first; a long-term plan only after that")
        return steps
    me = bal["profile"]["white" if us else "black"]
    for p in me["passed"]:
        if p["rank"] >= 4:
            n0 = len(steps)
            add("passer", f"push the passed pawn on {p['square']} when it is safe, with a rook behind it", "passed")
            if len(steps) > n0:
                steps[-1]["pawn"] = p["square"]
            break
    for p in op["passed"]:
        if p["rank"] >= 4 and p["stop"]:
            stop = chess.parse_square(p["stop"])
            occ, occ0 = sb.piece_at(stop), b0.piece_at(stop)
            held = occ is not None and occ.color == us and occ0 is not None and occ0.color == us
            if not held and b0.is_attacked_by(not us, stop) and not b0.is_attacked_by(us, stop):
                continue                              # the blockade square cannot be held now
            n0 = len(steps)
            add("blockade", f"stop the enemy passed pawn on {p['square']}: "
                + (f"keep the blockader on {p['stop']}" if held else f"blockade it on {p['stop']} and keep the blockader"),
                None if held else "outpost")
            if len(steps) > n0 and not held:
                steps[-1]["square"] = p["stop"]
    if not (sb.pieces(chess.QUEEN, chess.WHITE) or sb.pieces(chess.QUEEN, chess.BLACK)):
        k = sb.king(us)
        heavy_left = sum(len(sb.pieces(pt, c_)) * v for pt, v in ((chess.ROOK, 5), (chess.KNIGHT, 3), (chess.BISHOP, 3))
                         for c_ in (chess.WHITE, chess.BLACK))
        king_in_line = any(chess.Board(f).piece_type_at(chess.Move.from_uci(u).from_square) == chess.KING
                           for f, u in _pv_own_moves(d, 3, 10))
        if k is not None and chess.square_file(k) in (0, 1, 6, 7) and (heavy_left <= 16 or king_in_line):
            add("king", "bring the king towards the centre: without queens it is a strong piece")
    opp_in_line = set(root[0]["pv"][1:8:2]) if root else set()
    threat_moves = {x.get("move") for x in th} | {x.get("san") for x in th}
    for x in [x for x in cl if x["type"] == "opp_ready" and x["move"] not in opp_in_line
              and x["move"] not in threat_moves and x["san"] not in threat_moves][:1]:
        dest = chess.square_name(chess.Move.from_uci(x["move"]).to_square)
        goal = x["text"].split(":")[0]
        for pre in ("opponent's ", "the opponent's "):
            if goal.startswith(pre):
                goal = goal[len(pre):]
        n0 = len(steps)
        add("prevent", f"prevent {x['san']} (the opponent's plan: {goal}"
            + (f", heading for {goal.split()[-1]}" if x["kind"] == "outpost" and dest not in goal else "") + ")")
        if len(steps) > n0:
            steps[-1]["opp_move"] = x["move"]
    tp = [x for x in cl if x["type"] == "the_plan"]
    if tp and steps and steps[0]["step"] == "defend" and root and tp[0]["move"] == root[0]["move"]:
        tp = []                                       # the plan move is the answer to the threat: said once
    if tp:
        x = tp[0]
        if x.get("from_line") and steps and steps[0]["step"] == "defend" and x.get("prep") and root \
                and x["prep"][0] == root[0]["san"]:
            rest = x["prep"][1:]
            head = _clean(x["text"]).split(":")[0]
            add("now", f"{head}: after that, " + (f"{', '.join(rest)}, then {x['san']}" if rest else x["san"]), x["kind"])
        elif x.get("from_line"):
            add("now", _clean(x["text"]), x["kind"])
        else:
            pr = next((y for y in cl if y["type"] == "plan_premature" and y["move"] == x["move"]), None)
            mm = chess.Move.from_uci(x["move"])
            cap = b0.piece_type_at(mm.to_square)
            if cap and cap != chess.PAWN:
                add("now", f"first win material with {x['san']} (it takes the {chess.piece_name(cap)}); after that, "
                    f"{_clean(x['text'].split(':')[0])}", x["kind"])
            else:
              add("now", f"{_clean(x['text'].split(':')[0])}, starting with {x['san']}"
                  + (f" (not yet: {pr['refutation']} refutes it now)" if pr else ""), x["kind"])
    if tp and steps and steps[-1]["step"] == "now":
        steps[-1]["move"] = tp[0]["move"]
    plans = ST.analyse(sb)["plans"][us]
    named = [p for p in plans if not p["source"].startswith("generic")]
    heavy = bool(sb.pieces(chess.ROOK, us))
    bad_routes = {x["move"] for x in cl if x["type"] == "plan_premature"}
    c = dict(DEFAULT, **(cfg or {}))
    if c["setup_rank"] == "engine":
        return _order(d, _setup_engine(d, cl, c, sb, us, steps, add, named + plans, heavy))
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
        bal_ = _material(chess.Board(d["fen"]), us)
        if (t_["wants"] and bal_ <= -2) or (not t_["wants"] and bal_ >= 2):
            continue                              # material first: no trades when behind, keep pieces only when ahead
        add("follow-up", f"{'aim to trade' if t_['wants'] else 'avoid trading'} {t_['what']}")
    _ = bad_routes
    return _order(d, steps)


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


def _pv_lines_own(d: dict, lines: int, plies: int, c: dict) -> list[list[tuple[str, str]]]:
    out = []
    root = _root(d, "base")
    best = root[0]["wp"] if root else 50.0
    for ln in root[:lines]:
        if best - ln["wp"] > c.get("setup_tol", 100.0):
            continue                                  # only lines the engine considers close to best
        b, s_ = chess.Board(d["fen"]), []
        for i, u in enumerate(ln["pv"][:plies]):
            if i % 2 == 0:
                s_.append((b.fen(), u))
            try:
                b.push(chess.Move.from_uci(u))
            except Exception:    # noqa: BLE001
                break
        out.append(s_)
    return out


def _replay(d: dict, steps: list[dict]) -> chess.Board:
    """The board after the moves that earlier steps name (the plan's own moves, opponent passing)."""
    b = chess.Board(d["fen"])
    for s_ in steps:
        if s_.get("move"):
            try:
                m = chess.Move.from_uci(s_["move"])
                if m in b.legal_moves:
                    b.push(m)
                    b.push(chess.Move.null())
            except Exception:    # noqa: BLE001
                pass
    return b


def _pawn_can_reach(b: chess.Board, to: str, us: chess.Color) -> bool:
    """An own pawn stands behind the square on its file with a free path (or the square is reachable by a capture)."""
    t = chess.parse_square(to)
    if b.piece_at(t) and b.color_at(t) == us:
        return False
    f, r = chess.square_file(t), chess.square_rank(t)
    step = -1 if us == chess.WHITE else 1
    rr = r + step
    while 0 <= rr <= 7:
        sq = chess.square(f, rr)
        p = b.piece_at(sq)
        if p:
            return p.piece_type == chess.PAWN and p.color == us and b.piece_at(t) is None
        rr += step
    return any(b.piece_type_at(x) == chess.PAWN and b.color_at(x) == us for x in b.attackers(us, t)) and \
        b.piece_at(t) is not None


def _material(b: chess.Board, us: chess.Color) -> int:
    v = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
    return sum(n * (len(b.pieces(pt, us)) - len(b.pieces(pt, not us))) for pt, n in v.items())


def _order(d: dict, steps: list[dict]) -> list[dict]:
    """The step the engine's best move carries out comes first (after a threat, a king attack or defence); one rook is
    'the rook' and gets one job."""
    b0 = chess.Board(d["fen"])
    if len(b0.pieces(chess.ROOK, b0.turn)) == 1:
        out, job = [], any("with a rook behind it" in s_["text"] for s_ in steps)
        for s_ in steps:
            if s_.get("file") or s_["text"].startswith("rooks to the"):
                if job:
                    continue
                job = True
                s_ = dict(s_, text=s_["text"].replace("rooks to the", "the rook to the"))
            out.append(s_)
        steps = out
    root = _root(d, "base")
    if not root:
        return steps[:5]
    seq = [(d["fen"], root[0]["move"])]
    urgent = [s_ for s_ in steps if s_["step"] in ("defend", "attack", "defend-king", "critical")]
    rest = [s_ for s_ in steps if s_ not in urgent]
    first = [s_ for s_ in rest if (s_.get("move") == root[0]["move"]) or
             (s_.get("kind") and (s_.get("square") or s_.get("file") or s_.get("to")) and step_hit(s_, seq))]
    if urgent and urgent[0]["step"] == "defend":
        first = []                                # the best move is the answer to the threat, already step (1)
    return (urgent + first + [s_ for s_ in rest if s_ not in first])[:5]


def _pawn_safe(b: chess.Board, sq: int, us: chess.Color) -> bool:
    """No enemy pawn attacks the square now or can ever attack it by advancing (no enemy pawn on an adjacent file
    in front of it, seen from our side)."""
    f, r = chess.square_file(sq), chess.square_rank(sq)
    for p in b.pieces(chess.PAWN, not us):
        pf, pr = chess.square_file(p), chess.square_rank(p)
        if abs(pf - f) == 1 and ((us == chess.WHITE and pr > r) or (us == chess.BLACK and pr < r)):
            return False
    return True


def _square_reason(b: chess.Board, sq: int, us: chess.Color, name: str) -> str:
    """Why the engine's lines bring a piece to this square, from the board (after the forced part of the line)."""
    if name == "knight" and _pawn_safe(b, sq, us):
        return "no enemy pawn can drive it away"
    a = b.copy(stack=False)
    a.remove_piece_at(sq)
    a.set_piece_at(sq, chess.Piece(chess.KNIGHT if name == "knight" else chess.BISHOP, us))
    hit = [t for t in a.attacks(sq) if a.color_at(t) == (not us) and a.piece_type_at(t) not in (None, chess.PAWN)]
    for t in hit:
        if a.piece_type_at(t) == (chess.KNIGHT if name == "knight" else chess.BISHOP):
            return f"to challenge the {chess.piece_name(a.piece_type_at(t))} on {chess.square_name(t)}"
    k = b.king(not us)
    if k is not None and chess.square_distance(sq, k) <= 2:
        return "close to the enemy king"
    if hit:
        t = max(hit, key=lambda t: a.piece_type_at(t))
        return f"aiming at the {chess.piece_name(a.piece_type_at(t))} on {chess.square_name(t)}"
    weak = [t for t in a.attacks(sq) if a.color_at(t) == (not us) and a.piece_type_at(t) == chess.PAWN]
    if weak:
        return f"pressing the pawn on {chess.square_name(weak[0])}"
    return "the engine's best lines aim for it"


def _setup_engine(d, cl, c, sb, us, steps, add, plans, heavy):
    """Setup steps ranked by support: 1 + the number of the engine's close top lines that carry them out, 1 for a
    playable plan move now, 0 otherwise."""
    by_line = _pv_lines_own(d, c["setup_lines"], c["setup_plies"], c)
    pvm = [x for ln in by_line for x in ln]
    root = _root(d, "base")
    playable = {x["move"] for x in cl if x["type"] == "plan_ready"}
    for p in d.get("plans") or []:
        for u in p["moves"]:
            v = _mv(d, d["fen"], u, "base")
            if v and root and root[0]["wp"] - v["value"] <= c["premature_loss"]:
                playable.add(u)

    def support(test):
        n = sum(any(test(chess.Board(f), chess.Move.from_uci(u)) for f, u in ln) for ln in by_line)
        if n:
            return 1 + n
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
            if p["kind"] == "majority" and "majority" in head:
                cands.append((s, "break", f"then advance the {head}, starting with the pawn to {to}", "break", dict(to=to)))
                continue
            if head.startswith("pawn lever "):
                mv_, _, tgt_ = head[len("pawn lever "):].partition(" against ")
                head = f"{mv_} (against {tgt_})"
            cands.append((s, "break", f"then the break {head}", "break", dict(to=to)))
    if c["setup_source"] == "both":
        have = {(x[3], x[4].get("square") or x[4].get("file")) for x in cands}
        have |= {("break", x[4].get("to")) for x in cands if x[3] == "break"}
        said = set()
        if steps and steps[0]["step"] == "defend" and root:
            m0 = chess.Move.from_uci(root[0]["move"])
            said.add((chess.square_name(m0.from_square), chess.square_name(m0.to_square)))
        sq_n, fl_n, who, br_n, br_txt = {}, {}, {}, {}, {}
        for ln in by_line:
            sqs, fls, brs = set(), set(), set()
            for f, u in ln:
                b = chess.Board(f)
                m = chess.Move.from_uci(u)
                pt = b.piece_type_at(m.from_square)
                if pt == chess.PAWN and not b.is_capture(m) and m.promotion is None:
                    a = b.copy(stack=False)
                    a.push(m)
                    hit = [t for t in a.attacks(m.to_square) if a.piece_type_at(t) == chess.PAWN
                           and a.color_at(t) != us]
                    if hit:                           # a pawn lever: the pawn now attacks an enemy pawn
                        to = chess.square_name(m.to_square)
                        brs.add(to)
                        br_txt[to] = (f"...{b.san(m)}" if us == chess.BLACK else b.san(m)) + \
                            f" (against the pawn on {chess.square_name(hit[0])})"
                if b.is_capture(m) or pt is None:
                    continue
                if pt in (chess.KNIGHT, chess.BISHOP):
                    sq = chess.square_name(m.to_square)
                    sqs.add(sq)
                    who.setdefault(sq, (chess.piece_name(pt), chess.square_name(m.from_square)))
                elif pt == chess.ROOK and heavy:
                    fls.add(chess.FILE_NAMES[chess.square_file(m.to_square)])
            for x in sqs:
                sq_n[x] = sq_n.get(x, 0) + 1
            for x in fls:
                fl_n[x] = fl_n.get(x, 0) + 1
            for x in brs:
                br_n[x] = br_n.get(x, 0) + 1
        for to, n in br_n.items():
            if n >= c["setup_consensus"] and ("break", to) not in have:
                cands.append((1 + n, "break", f"then the break {br_txt[to]}", "break", dict(to=to, engine=True)))
        for sq, n in sq_n.items():
            if n >= c["setup_consensus"] and ("outpost", sq) not in have and sq not in failed_sq:
                name, frm = who[sq]
                if (frm, sq) in said:
                    continue                              # the same move is already the answer to the threat
                bnow = chess.Board(d["fen"])
                if bnow.piece_type_at(chess.parse_square(frm)) != chess.PIECE_NAMES.index(name) or bnow.color_at(chess.parse_square(frm)) != us:
                    continue                              # the piece is not on that square now: no "from" we can name
                why = _square_reason(sb, chess.parse_square(sq), us, name)
                cands.append((1 + n, "setup", f"bring the {name} from {frm} to {sq} ({why})",
                              "outpost", dict(square=sq, engine=True)))
        for fl, n in fl_n.items():
            if n >= c["setup_consensus"] and ("file", fl) not in have:
                cands.append((1 + n, "setup", f"rooks to the {fl}-file", "file", dict(file=fl, engine=True)))
    now_kinds = {s.get("kind") for s in steps if s["step"] == "now"}
    for kind in ("outpost", "file", "break"):
        if kind in now_kinds:
            continue                                  # the plan for now already is this kind
        best = sorted([x for x in cands if x[3] == kind], key=lambda x: -x[0])   # stable: templates first on ties
        need = c["setup_min"] if kind != "break" or c.get("setup_min_break") is None else c["setup_min_break"]
        if best and best[0][0] >= need:
            s, step, text, k, tgt = best[0]
            if tgt.get("to") and not _pawn_can_reach(_replay(d, steps), tgt["to"], us):
                continue
            if tgt.get("file") and any(chess.FILE_NAMES[chess.square_file(r)] == tgt["file"] for r in sb.pieces(chess.ROOK, us)):
                continue                                  # a rook is already on that file
            if tgt.get("square"):
                occ = sb.piece_at(chess.parse_square(tgt["square"]))
                if occ and occ.piece_type in (chess.PAWN, chess.KING):
                    continue                              # a pawn or the king stands there after the forced line
                if occ and occ.color == us:
                    text = f"keep the {chess.piece_name(occ.piece_type)} on {tgt['square']} (a strong square)"
            n0 = len(steps)
            add(step, text, k)
            if len(steps) > n0:
                steps[-1].update(tgt)
        elif kind == "break" and best and c.get("setup_break_idea") and best[0][0] >= 1:
            _, _, text, k, tgt = best[0]
            if not _pawn_can_reach(_replay(d, steps), tgt["to"], us):
                continue
            in_line = any(chess.square_name(chess.Move.from_uci(u).to_square) == tgt["to"]
                          and chess.Board(f).piece_type_at(chess.Move.from_uci(u).from_square) == chess.PAWN
                          for f, u in _pv_own_moves(d, 5, 24))
            if in_line:
                n0 = len(steps)
                t2 = text.replace("then the break ", "later, the break ").replace("then advance the ", "later, advance the ")
                t2 = re.sub(r" \(against (?:the pawns? on )?([^)]*)\)", r" against \1", t2)
                t2 = t2.replace("the break the opponent's", "the break against the opponent's")
                add("break", t2 + " (it comes further along the engine's line)", k)
                if len(steps) > n0:
                    steps[-1].update(tgt)
                continue
            idea = text.replace("then the break ", "").replace("then advance the ", "advancing the ")
            n0 = len(steps)
            add("idea", f"an idea for later, not yet in the engine's plans: the break {idea}"
                if not idea.startswith("advancing") else f"an idea for later, not yet in the engine's plans: {idea}", k)
            if len(steps) > n0:
                steps[-1].update(tgt)
    if c.get("setup_fallback") and not any(s_["step"] in ("now", "setup", "break", "passer", "blockade") for s_ in steps):
        pool = [x for x in cands if x[0] >= c.get("setup_fallback_min", 0) and not x[4].get("engine")]
        if pool:
            s_, step, text, k, tgt = sorted(pool, key=lambda x: -x[0])[0]
            occ = sb.piece_at(chess.parse_square(tgt["square"])) if tgt.get("square") else None
            if not (occ and occ.piece_type in (chess.PAWN, chess.KING)):
                n0 = len(steps)
                add("typical", "a typical plan in this structure: " + text.replace("then the break", "the break"), k)
                if len(steps) > n0:
                    steps[-1].update(tgt)
    attacking = any(s["step"] == "attack" for s in steps)
    for t_ in [x for x in cl if x["type"] == "trade" and x["side"] == d["turn"]][:1]:
        if attacking and t_["what"] == "queens" and t_["wants"]:
            continue
        bal_ = _material(chess.Board(d["fen"]), us)
        if (t_["wants"] and bal_ <= -2) or (not t_["wants"] and bal_ >= 2):
            continue                              # material first: no trades when behind, keep pieces only when ahead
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
    s = re.sub(r"^enemy pawn weaknesses", "pressure on the enemy pawn weaknesses", s)
    return s.replace("outpost(s)", "outposts").replace("file(s)", "files")


VERDICT = ["as good as the best move", "good", "an inaccuracy", "a mistake", "a blunder"]


def render(d: dict, cl: list[dict], cfg: dict | None = None, sections: bool = False):
    """The coach's text. sections=True returns [(title, text), ...] instead of one numbered string."""
    lines, secs = [], []
    b = chess.Board(d["fen"])
    side = d["turn"].capitalize()
    root = _root(d, "base")

    def sec(title, text):
        lines.append(f"{len(lines) + 1}. {title}: {_clean(text)}")
        secs.append((title, _clean(text)))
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
            mat_now = sum(VAL[p.piece_type] * (1 if p.color == b.turn else -1) for p in b.piece_map().values())
            if mated:
                res = "leads to mate"
            elif ew and ew != "mate" and ((mat_now < 0 and delta is not None and delta <= -mat_now)
                                          or d.get("prev_capture") == chess.square_name(m.to_square)) \
                    and b.is_capture(m):
                res = "takes the material back (it completes the exchange)"
            elif ew and ew != "mate":
                res = f"wins {ew}"
            elif b.move_stack and b.move_stack[-1].to_square == m.to_square:
                res = "is the recapture"
            elif b.is_capture(m):
                res = "is an exchange that keeps the balance"
            elif b.gives_check(m):
                res = "is a check that has to be answered"
            else:
                res = "is the move to look at first"
            parts.append(f"{root[0]['san']} {res} ({short})" + ("; it comes before any plan" if tac["value"] else ""))
        else:
            gave = exchange_words(d["fen"], line, b.turn, plies=8)
            if gave and not any(chess.Board(d["fen"]).is_capture(chess.Move.from_uci(u)) for u in line[:1]) and \
                    not _concrete(d["fen"], line, 8):
                gave = None                               # no captures in the line: nothing is given up
            if gave and gave != "mate":
                from cu.line_effect import _quiet_end
                qb, _ = _quiet_end(d["fen"], line, 12)
                net = sum(VAL[p.piece_type] * (1 if p.color == b.turn else -1) for p in qb.piece_map().values()) - \
                    sum(VAL[p.piece_type] * (1 if p.color == b.turn else -1) for p in b.piece_map().values())
                if net >= 0:
                    gave = None                           # material comes back: an exchange, not a sacrifice
            if gave and gave != "mate":
                parts.append(f"the engine's line {b.variation_san([chess.Move.from_uci(u) for u in line[:4]])} gives up "
                             f"{gave} for activity")
            elif not th and not ff:
                pass                     # nothing forcing to report: the plan sections speak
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
        sparts = [x for x in sparts if x and x != "None" and not x.endswith(" None")]
        if sparts:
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
        uniq = list(dict.fromkeys(x["san"] for x in xs[:3]))
        names = " and ".join(uniq)
        if xs[0]["by_tactic"] or xs[0]["loss"] >= 15:
            parts.append(f"{names} {'fail' if len(uniq) > 1 else 'fails'} to {ref} ({words})")
        else:
            parts.append(f"{names} {'are' if len(uniq) > 1 else 'is'} premature ({words})")
    if any(x.get("threat_unmet") for x in cl if x["type"] == "plan_premature"):
        parts.append("the other plans all fail to the threat, so it has to be met first")
    if parts:
        sec("Plans now", "; ".join(parts) + ".")
    # 4 long-term plan
    sp = setup_plan(d, cl, cfg)
    if sp:
        aft = settled(d["fen"], root[0]["pv"]).move_stack if root else []
        pre = (f"after {chess.Board(d['fen']).variation_san(aft)}: " if aft else "")
        sec("Long-term plan", pre + " -> ".join(f"({i + 1}) {x['text'][5:] if i == 0 and x['text'].startswith('then ') else x['text']}"
                                         for i, x in enumerate(sp)) + ".")
    elif d.get("phase", "middlegame") == "middlegame" and root:
        sec("Long-term plan", "none stands out: the engine's top lines do not agree on one, and no structural plan is "
            "backed by them; play the best move and look again after the reply.")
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
    return secs if sections else "\n".join(lines)


def ref_sequences(d: dict, us: chess.Color, horizon: int = 10) -> tuple[list, list]:
    """Own moves (fen, uci) of the side to move: the game continuation, and each near-equal deep engine line
    (d['refs'], extended to about 20 plies). Used by the fair referee for long-term claims."""
    cont = d.get("game_cont") or []
    game = [(f, u) for f, u in cont if chess.Board(f).turn == us][:horizon]
    eng = []
    for ln in d.get("refs") or []:
        b, s = chess.Board(d["fen"]), []
        for u in ln["pv"]:
            if b.turn == us:
                s.append((b.fen(), u))
            try:
                b.push_uci(u)
            except Exception:    # noqa: BLE001
                break
        eng.append(s[:horizon])
    return game, eng


def step_hit(s: dict, seq: list) -> bool:
    """Does a sequence of own moves carry out a long-term step: a piece lands on the named square, a rook reaches the
    named file, the named pawn break is played, or (no target) a move of the step's plan kind is played."""
    for f, u in seq:
        b = chess.Board(f)
        m = chess.Move.from_uci(u)
        pt = b.piece_type_at(m.from_square)
        if s.get("square"):
            if chess.square_name(m.to_square) == s["square"] and pt not in (chess.PAWN, chess.KING):
                return True
        elif s.get("file"):
            if pt == chess.ROOK and chess.FILE_NAMES[chess.square_file(m.to_square)] == s["file"]:
                return True
        elif s.get("to"):
            if pt == chess.PAWN and chess.square_name(m.to_square) == s["to"]:
                return True
        elif s["kind"] in kinds_of(f, u):
            return True
    return False


def verify_setup(d: dict, cl: list[dict], cfg: dict | None = None, horizon: int = 10, steps: list | None = None) -> list[dict]:
    """Long-term setup steps checked against the next `horizon` own moves:
    setup_step:*  strict, the game only (what the champion did; independent of the engine);
    setup_fair:*  right if the champion or any near-equal deep engine line carries the step out (needs d['refs'])."""
    steps = [s for s in (steps if steps is not None else setup_plan(d, cl, cfg)) if s.get("kind")]
    if not steps or len(d.get("game_cont") or []) < 2:
        return []
    us = chess.Board(d["fen"]).turn
    game, eng = ref_sequences(d, us, horizon)
    out = []
    for s in steps:
        g = step_hit(s, game)
        out.append(dict(type="setup_step:" + s["step"], verdict="right" if g else "wrong", kind=s["kind"]))
        if d.get("refs"):
            e = any(step_hit(s, q) for q in eng)
            out.append(dict(type="setup_fair:" + s["step"], verdict="right" if (g or e) else "wrong", kind=s["kind"],
                            by_game=g, by_engine=e))
    return out
