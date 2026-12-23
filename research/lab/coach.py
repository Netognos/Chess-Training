"""One middlegame analysis: the knowledge, the steps and the engine together.

    rep = analyse_position(pool, board)        # the ordered steps below, as data
    mv  = explain_move(pool, board, move)      # the same steps, then the move played judged against them
    render_position(rep), render_move(mv)      # coach text in step order

Steps (always in this order, because each one can make the later ones irrelevant):
  0 phase       opening -> book, endgame -> tablebases / endgame knowledge; the steps below are for the middlegame
  1 tactics     is there a forcing move that stands out for the side to move?  what would the opponent do if we
                passed (threat)?  A tactic beats every plan, so it is reported first.
  2 structure   named pawn structure(s) and both sides' pawn balance (islands, weak pawns, passed pawns, majorities)
  3 static      bad bishops, outposts, files, king shelter, bishop pair
  4 plans       every structural plan for both sides, checked by the engine: ready / playable / premature (with the
                refuting line, usually a tactic) / not yet (with the reason). For a premature break: the prerequisite,
                a move after which the break works. The opponent's ready plans (null move) -> prophylaxis.
  5 trades      the trade wishes that follow from the pawns and the king positions, each checked by the engine
  6 model       the learned network's view (plan kinds, tactic probability), marked as an estimate
  7 verdict     the engine's best move, and which plan it carries out (or what it threatens / prevents)
"""
from __future__ import annotations

import os

import chess

from lab import plan_play as PP
from lab import structures as ST
from cu.engine import EnginePool
from cu.scoring import win_pct
from lab.understand import problem_before, san_line

FORCING_GAP = 10.0       # win% by which a forcing best move must stand out to count as a tactic
HANDS_OVER = 10.0        # win% the opponent gains from a forcing reply = the move handed over a tactic


def _wp(line) -> float:
    if line.mate is not None:
        return 100.0 if line.mate > 0 else 0.0
    return win_pct(line.cp)


def _forcing(b: chess.Board, m: chess.Move) -> bool:
    return b.is_capture(m) or b.gives_check(m) or m.promotion is not None


def _concrete(b: chess.Board, pv: list[str], plies: int = 4) -> bool:
    """Does the line contain a capture, check or promotion by the side to move within the first plies?
    A tactic can start with a quiet move (a pawn thrust, a retreat) as long as the sequence is concrete."""
    x = b.copy(stack=False)
    for k, u in enumerate(pv[:plies]):
        m = chess.Move.from_uci(u)
        if k % 2 == 0 and _forcing(x, m):
            return True
        x.push(m)
    return False


# ------------------------------------------------------------------------------------------------ step 1
def tactics(pool: EnginePool, b: chess.Board, nodes: int) -> dict:
    r = pool.analyse([b.fen()], nodes=nodes, multipv=3)[0]
    if not r.best:
        return dict(type="none")
    ls = r.lines
    w = [_wp(x) for x in ls]
    first = [chess.Move.from_uci(x.pv[0]) for x in ls]
    gap = w[0] - w[1] if len(w) > 1 else 50.0
    forcing = [_forcing(b, m) for m in first]
    mate = ls[0].mate is not None and ls[0].mate > 0
    if mate or (gap >= FORCING_GAP and _concrete(b, ls[0].pv)):
        kind = "tactic"
    elif len(w) >= 3 and w[0] - w[2] <= 3 and not any(forcing[:3]):
        kind = "quiet"
    else:
        kind = "mixed"
    out = dict(type=kind, best=b.san(first[0]), best_uci=first[0].uci(), wp=round(w[0], 1), gap=round(gap, 1),
               line=san_line(b, ls[0].pv[:6]), equal_moves=[b.san(m) for m, x in zip(first, w) if w[0] - x <= 3],
               mate=ls[0].mate)
    try:
        out["threat"] = problem_before(pool, b, nodes)
    except Exception:            # noqa: BLE001
        out["threat"] = None
    return out


# ------------------------------------------------------------------------------------------------ step 4 extras
def prerequisite(pool: EnginePool, b: chess.Board, break_san: str, nodes: int, tries: int = 4) -> dict | None:
    """A move after which a premature break becomes ready (opponent's best reply in between)."""
    try:
        brk = b.parse_san(break_san)
    except ValueError:
        return None
    top = pool.analyse([b.fen()], nodes=nodes, multipv=tries)[0]
    for ln in top.lines:
        m = chess.Move.from_uci(ln.pv[0])
        if m == brk or m.from_square == brk.from_square:
            continue
        a = b.copy(stack=False)
        a.push(m)
        rep = pool.analyse([a.fen()], nodes=nodes)[0]
        if not rep.best or not rep.best.pv:
            continue
        a.push(chess.Move.from_uci(rep.best.pv[0]))
        if brk not in a.legal_moves:
            continue
        best = pool.analyse([a.fen()], nodes=nodes)[0]
        x = a.copy(stack=False)
        x.push(brk)
        after = pool.analyse([x.fen()], nodes=nodes)[0]
        if not best.best or not after.best:
            continue
        loss = _wp(best.best) - (100 - _wp(after.best))
        if loss <= PP.READY:
            return dict(first=b.san(m), line=chess.Board(b.fen()).variation_san([m, chess.Move.from_uci(rep.best.pv[0])]),
                        then=break_san, loss_after=round(max(0.0, loss), 1))
    return None


# ------------------------------------------------------------------------------------------------ model
_NET = None


def _net():
    global _NET
    if _NET is None:
        p = os.path.join(os.path.dirname(__file__), "..", "..", "ml", "models", "plannet_v1.pt")
        if not os.path.exists(p):
            _NET = False
            return None
        import sys
        import torch
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "ml"))
        from chessml.plannet import PlanNet
        ck = torch.load(p, weights_only=False)
        m = PlanNet(len(ck["fkeys"]), ck["n_mf"])
        m.load_state_dict(ck["state"])
        m.eval()
        _NET = (m, ck)
    return _NET or None


def model_view(b: chess.Board, move: chess.Move | None = None) -> dict | None:
    n = _net()
    if not n:
        return None
    from chessml.planset import KINDS, features
    from chessml.plannet import move_feats, predict
    m, ck = n
    f = features(b)
    row = dict(fen=b.fen(), move=None, f=[f[k] for k in ck["fkeys"]], y=0.0)
    pk = predict(m, [row], ck["mu"], ck["sd"], "kinds")[0]
    pt = float(predict(m, [row], ck["mu"], ck["sd"], "tactic")[0, 0])
    out = dict(p_tactic=round(pt, 2), plan_kinds=[(KINDS[j], round(float(pk[j]), 2)) for j in pk.argsort()[::-1][:3]],
               all_kinds=[(KINDS[j], round(float(pk[j]), 3)) for j in range(len(KINDS))])
    if move is not None:
        r2 = dict(fen=b.fen(), move=move.uci(), f=row["f"] + move_feats(b.fen(), move.uci()), y=0.0)
        out["p_move_allows_tactic"] = round(float(predict(m, [r2], ck["mu"], ck["sd"], "allows")[0, 0]), 2)
    return out


# ------------------------------------------------------------------------------------------------ position
def analyse_position(pool: EnginePool, b: chess.Board, nodes: int = 300_000, trades: bool = True,
                     prerequisites: bool = True, model: bool = True) -> dict:
    rep = dict(fen=b.fen(), side="White" if b.turn else "Black", phase=PP.phase(b))
    rep["tactics"] = tactics(pool, b, nodes)
    if rep["phase"] != "middlegame":
        rep["note"] = ("opening: the book and its plans apply" if rep["phase"] == "opening"
                       else "endgame: tablebases and the endgame knowledge base apply")
        return rep
    st = ST.analyse(b)
    rep["structure"] = [dict(id=n["id"], name=n["name"], owner=n["owner"], summary=n["summary"]) for n in st["named"]]
    rep["balance"] = ST.pawn_balance(b)
    rep["static"] = PP.static_profile(b)
    rep["plans"] = PP.check_plans(pool, b, nodes)
    if prerequisites and rep["plans"].get("to_move"):
        for row in rep["plans"]["to_move"]["rows"]:
            if row["kind"] == "break" and row["status"] == "premature" and row.get("move"):
                row["prerequisite"] = prerequisite(pool, b, row["move"], nodes)
                break
    if trades and rep["tactics"]["type"] != "tactic":
        rep["trades"] = PP.check_trade_ideas(pool, b, nodes=(nodes, nodes * 3))
    if model:
        rep["model"] = model_view(b)
    best = chess.Move.from_uci(rep["tactics"]["best_uci"]) if rep["tactics"].get("best_uci") else None
    if best:
        sv = ST.move_vs_plans(b, best)
        rep["verdict"] = dict(best=rep["tactics"]["best"], serves=sv["serves"][:2], prevents=sv["prevents_levers"][:2],
                              changes=sv["changes"][:2])
        if not sv["serves"]:
            try:
                from lab.idea_system import purpose
                rep["verdict"]["purpose"] = purpose(pool, b, best, nodes // 2)
            except Exception:      # noqa: BLE001
                pass
    return rep


def render_position(rep: dict) -> str:
    s = []
    side = rep["side"]
    t = rep["tactics"]
    s.append(f"1. Tactics first. ")
    if t["type"] == "tactic":
        s[-1] += (f"{side} has a tactic: {t['best']} stands out ({t['line']}). It comes before any plan.")
    else:
        s[-1] += f"No tactic for {side} stands out" + (f"; {', '.join(t['equal_moves'])} are about equal" if len(t.get('equal_moves') or []) > 1 else "") + "."
    th = t.get("threat")
    if th and th.get("kind") in ("threat", "pressure") and th.get("line"):
        s[-1] += f" If {side} did nothing, the opponent would play {th['line']}: that must be met first."
    if rep.get("note"):
        s.append(rep["note"].capitalize() + ".")
        return " ".join(s)
    st = rep["structure"]
    s.append("2. Structure. " + ("; ".join(f"{n['name']} ({n['owner']}): {n['summary']}" for n in st) if st
                                 else "No named structure."))
    bal = rep["balance"]
    for sd in ("white", "black"):
        p = bal["profile"][sd]
        bits = [f"{len(p['islands'])} islands"]
        for k, lab in (("doubled_isolated", "doubled isolated"), ("doubled", "doubled"), ("isolated", "isolated"),
                       ("backward", "backward"), ("hanging", "hanging")):
            if p[k]:
                bits.append(f"{lab} {', '.join(p[k])}")
        if p["passed"]:
            bits.append("passed " + ", ".join(x["square"] for x in p["passed"]))
        s.append(f"{sd.capitalize()} pawns: {', '.join(bits)}.")
    sp = rep["static"]
    for sd in ("white", "black"):
        p = sp[sd]
        bits = []
        if p["bishop_pair"]:
            bits.append("the bishop pair")
        if p["bad_bishops"]:
            bits.append("a bad bishop on " + ", ".join(p["bad_bishops"]))
        if p["knights_on_outposts"]:
            bits.append("a knight on an outpost (" + ", ".join(p["knights_on_outposts"]) + ")")
        if p["shelter"]:
            bits.append("holes around the king")
        if bits:
            s.append(f"3. {sd.capitalize()} has " + ", ".join(bits) + ".")
    pl = rep["plans"]
    d = pl.get("to_move")
    if d:
        parts = []
        for r in d["rows"]:
            if r["status"] in ("ready", "preparation ready"):
                parts.append(f"{r['short']}: ready with {r['move']}")
            elif r["status"] == "premature":
                txt = f"{r['short']}: premature, {r['move']} fails to {r.get('refutation')}"
                pre = r.get("prerequisite")
                if pre:
                    txt += f"; first {pre['first']}, then {pre['then']} works"
                parts.append(txt)
        if parts:
            s.append(f"4. {side}'s plans: " + "; ".join(parts[:4]) + ".")
    o = pl.get("opponent")
    if o:
        ready = [r for r in o["rows"] if r["status"] == "ready" and r["kind"] in ("break", "outpost")]
        if ready:
            s.append(f"The opponent's plan: with a free move they would play {ready[0]['move']} ({ready[0]['short']}); "
                     f"prophylaxis against it belongs to the plan.")
    if rep.get("trades"):
        tc = PP.render_trade_checks(rep["trades"])
        if tc:
            s.append("5. Trades. " + tc)
    md = rep.get("model")
    if md:
        txt = (f"6. The learned model (an estimate): tactic probability {md['p_tactic']:.0%}; likely plan kinds "
               + ", ".join(k for k, _ in md["plan_kinds"]) + ".")
        if md["p_tactic"] >= 0.7 and t["type"] != "tactic":
            txt += " The model expects a tactic here but the engine finds none that stands out; the engine decides."
        elif md["p_tactic"] <= 0.2 and t["type"] == "tactic":
            txt += " The model does not see the tactic the engine finds."
        s.append(txt)
    v = rep.get("verdict")
    if v:
        txt = f"7. The engine's move is {v['best']}"
        if v["serves"]:
            txt += f": it {v['serves'][0]['why']} ({v['serves'][0]['plan'].split(':')[0]})"
        elif v["prevents"]:
            txt += f": it stops the lever {v['prevents'][0]}"
        elif v.get("purpose"):
            pu = v["purpose"]
            if pu.get("threat") == "mate":
                txt += ": it threatens mate"
            elif pu.get("threat"):
                txt += ": it threatens to win material" + (f" ({pu['threat'][1]})" if pu["threat"][1] else "")
            elif pu.get("prevents"):
                txt += f": it takes away {pu['prevents']}"
        s.append(txt + ".")
    return " ".join(s)


# ------------------------------------------------------------------------------------------------ move
def explain_move(pool: EnginePool, b: chess.Board, mv: chess.Move, nodes: int = 300_000, **kw) -> dict:
    """The position's steps, then the move played judged against them."""
    rep = analyse_position(pool, b, nodes, **kw)
    t = rep["tactics"]
    a = b.copy(stack=True)
    a.push(mv)
    out = dict(position=rep, san=b.san(mv), uci=mv.uci())
    if a.is_checkmate():
        out.update(loss=0.0, verdict="mates")
        return out
    r = pool.analyse([a.fen()], nodes=nodes, multipv=2)[0]
    wp_after = 100 - _wp(r.best) if r.best else 50.0
    out["loss"] = round(max(0.0, t.get("wp", 50.0) - wp_after), 1)
    # did the move hand over a tactic? (the opponent's best reply is forcing and stands out)
    if r.best:
        opp = chess.Move.from_uci(r.best.pv[0])
        gap = (_wp(r.lines[0]) - _wp(r.lines[1])) if len(r.lines) > 1 else 50.0
        out["hands_over_tactic"] = bool(_concrete(a, r.best.pv) and out["loss"] >= HANDS_OVER and
                                        (gap >= 5 or (r.best.mate is not None and r.best.mate > 0)))
        out["refutation"] = san_line(a, r.best.pv[:5])
    sv = ST.move_vs_plans(b, mv)
    out["serves"] = sv["serves"][:2]
    out["prevents"] = sv["prevents_levers"][:2]
    out["changes"] = sv["changes"][:2]
    out["is_best"] = t.get("best_uci") == mv.uci() or out["loss"] <= 1.0
    out["took_tactic"] = t["type"] == "tactic" and out["is_best"] and _forcing(b, mv)
    out["missed_tactic"] = t["type"] == "tactic" and not out["is_best"]
    # punishing: the opponent's previous move followed no plan and handed over a tactic, which this move takes
    if b.move_stack:
        prev = b.copy(stack=True)
        pm = prev.pop()
        prev_kinds = ST.move_vs_plans(prev, pm)
        out["punishes_planless"] = out["took_tactic"] and not prev_kinds["serves"] and not prev_kinds["prevents_levers"]
    if kw.get("model", True):
        out["model"] = model_view(b, mv)
    return out


def render_move(m: dict) -> str:
    s = [render_position(m["position"])]
    san = m["san"]
    if m.get("verdict") == "mates":
        return " ".join(s + [f"{san} is mate."])
    if m.get("took_tactic"):
        s.append(f"In the game: {san} takes the tactic." + (" It punishes the opponent's planless last move."
                                                             if m.get("punishes_planless") else ""))
    elif m.get("missed_tactic"):
        s.append(f"In the game: {san} misses the tactic {m['position']['tactics']['best']} "
                 f"(costs {m['loss']:.0f} points of winning chance).")
    elif m.get("hands_over_tactic"):
        why = f" It does follow a plan ({m['serves'][0]['why']}), but" if m.get("serves") else ""
        s.append(f"In the game: {san} hands the opponent a tactic.{why} the reply {m['refutation']} punishes it "
                 f"(costs {m['loss']:.0f} points of winning chance).")
    elif m["loss"] >= 5:
        s.append(f"In the game: {san} costs {m['loss']:.0f} points of winning chance; "
                 f"{m['position']['tactics']['best']} was better.")
    elif m.get("serves"):
        s.append(f"In the game: {san} {m['serves'][0]['why']} ({m['serves'][0]['plan'].split(':')[0]}).")
    elif m.get("prevents"):
        s.append(f"In the game: {san} is prophylaxis; it stops {', '.join(m['prevents'])}.")
    else:
        s.append(f"In the game: {san} keeps the balance.")
    for c in m.get("changes") or []:
        s.append(f"Structurally it {c}.")
    return " ".join(s)
