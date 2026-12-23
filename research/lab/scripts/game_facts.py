"""Per-move facts for a full game with the combined system (engine + pass test + purpose + why-not + relations).

usage: python lab/scripts/game_facts.py GAME.pgn OUT.json [--nodes 1500000]
One record per ply: SAN, mover, win% before/after (mover's view), loss, the engine's top 3 moves with lines (SAN),
the threat if the mover passed, the purpose of the played move, why-not conditions when the move is not good,
defensive and attacking relations, material balance. The prose is written from these facts.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402
import chess.pgn  # noqa: E402

from lab import concepts as C  # noqa: E402
from cu.engine import EnginePool  # noqa: E402
from lab.idea_system import _wp, defensive_relations, purpose  # noqa: E402
from lab.solver import settle  # noqa: E402
from lab.understand import problem_before, san_line  # noqa: E402
from lab import structures as ST  # noqa: E402


def structure_record(b, mv):
    """Pawn-structure facts for one ply: named structures, each side's top plans, how the move relates to them."""
    from lab.plan_play import phase
    ph = phase(b)
    if ph != "middlegame":
        return dict(phase=ph, note="structure plans are for the middlegame; opening book / endgame tables cover this")
    st = ST.analyse(b)
    sv = ST.move_vs_plans(b, mv)
    cited = {x["plan"] for x in sv["serves"]}
    def top(c):
        ps = st["plans"][c]
        ps = [p for p in ps if not p["source"].startswith("generic")] + [p for p in ps if p["source"].startswith("generic")]
        keep = ps[:4] + [p for p in ps[4:] if p["text"] in cited]      # every plan a move is said to serve is listed
        return [dict(kind=p["kind"], source=p["source"], text=p["text"]) for p in keep]
    bal = ST.pawn_balance(b)
    return dict(phase=ph, balance=dict(profile=bal["profile"], ideas=bal["ideas"], trades=bal["trades"]),
                named=[dict(id=n["id"], name=n["name"], owner=n["owner"], summary=n["summary"]) for n in st["named"]],
                plans_white=top(chess.WHITE), plans_black=top(chess.BLACK),
                serves=sv["serves"][:3], prevents_levers=sv["prevents_levers"][:3], changes=sv["changes"][:3])

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "ml"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pgn")
    ap.add_argument("out")
    ap.add_argument("--nodes", type=int, default=1_500_000)
    a = ap.parse_args()
    from chessml.hint import relations, why_not
    g = chess.pgn.read_game(open(a.pgn))
    moves = list(g.mainline_moves())
    out = json.load(open(a.out)) if os.path.exists(a.out) else []
    out = [r for r in out if "err" not in str(r.get("purpose"))]       # resume; redo plies that hit an engine error
    out = out[:next((k for k, r in enumerate(out) if r["ply"] != k), len(out))]
    b = chess.Board()
    for mv in moves[:len(out)]:
        b.push(mv)
    with EnginePool(workers=2, cache_path="/tmp/game_facts.sqlite") as pool:
        for i, mv in enumerate(moves):
            if i < len(out):
                continue
            n = a.nodes
            top = pool.analyse([b.fen()], nodes=n, multipv=3)[0].lines
            san = b.san(mv)
            w_before = _wp(top[0])
            aft = b.copy()
            aft.push(mv)
            if aft.is_checkmate():
                w_after = 100.0
                reply = None
            else:
                r = pool.analyse([aft.fen()], nodes=n)[0].best
                w_after = 100 - _wp(r)
                reply = san_line(aft, r.pv[:6]) if r and r.pv else None
            best_lines = []
            for ln in top:
                bl = settle(pool, b, ln.pv[:8], n // 3)
                best_lines.append(dict(move=b.san(chess.Move.from_uci(ln.pv[0])), wp=round(_wp(ln), 1),
                                       cp=ln.cp, mate=ln.mate, line=san_line(b, bl[:8])))
            loss = round(max(0.0, w_before - w_after), 1)
            rec = dict(ply=i, move_no=i // 2 + 1, mover="White" if b.turn else "Black", san=san,
                       wp_before=round(w_before, 1), wp_after=round(w_after, 1), loss=loss,
                       best=best_lines, line_after_played=reply, material=C.balance(b, chess.WHITE))
            try:
                p = problem_before(pool, b, n // 2)
                rec["threat_if_pass"] = {k: v for k, v in (p or {}).items() if k != "target_sq"} or None
            except Exception as e:  # noqa: BLE001
                rec["threat_if_pass"] = f"err {e}"
            try:
                pu = purpose(pool, b, mv, n // 2)
                rec["purpose"] = dict(threat=pu["threat"], prevents=pu["prevents"])
            except Exception as e:  # noqa: BLE001
                rec["purpose"] = f"err {e}"
            if loss >= 4 and best_lines and best_lines[0]["move"] != san:
                try:
                    bestline = settle(pool, b, top[0].pv[:8], n // 3)
                    rec["why_not_played"] = why_not(pool, b, san, bestline)
                except Exception as e:  # noqa: BLE001
                    rec["why_not_played"] = f"err {e}"
            rec["structure"] = structure_record(b, mv)
            rec["defensive"] = defensive_relations(b)
            try:
                rec["attacking"] = relations(b, settle(pool, b, top[0].pv[:8], n // 3), set())
            except Exception:  # noqa: BLE001
                rec["attacking"] = []
            out.append(rec)
            print(i, san, rec["wp_before"], rec["loss"], best_lines[0]["move"], flush=True)
            b.push(mv)
            json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
