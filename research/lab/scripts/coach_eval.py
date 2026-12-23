"""Integrated coach on the annotated World Championship moments and over a full game.

usage: python lab/scripts/coach_eval.py moments OUT.json
       python lab/scripts/coach_eval.py game GAME.pgn OUT.json OUT.md
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402
import chess.pgn  # noqa: E402

from lab import coach  # noqa: E402
from cu.engine import EnginePool  # noqa: E402

KM = {"break": "break", "attack": "attack", "outpost": "outpost", "file": "file", "trade": "trade", "wedge": "outpost"}
NODES = 250_000


def moments(out):
    ms = json.load(open(os.path.join(os.path.dirname(__file__), "..", "..", "..", "benchmarks", "ml", "plannet", "wc_moments.json")))
    res = []
    with EnginePool(workers=2, cache_path="/tmp/coach.sqlite") as pool:
        for m in ms:
            b = chess.Board(m["fen"])
            r = coach.explain_move(pool, b, chess.Move.from_uci(m["uci"]), NODES)
            kinds = sorted({x["kind"] for x in r.get("serves") or []})
            kinds = [{"majority": "passed", "against-majority": "break", "blockade": "outpost"}.get(k, k) for k in kinds]
            model_top = r["model"]["plan_kinds"][0][0] if r.get("model") else None
            named = kinds if kinds else ([model_top] if model_top else [])
            row = dict(id=m["id"], san=m["san"], type=m["type"], kind=m["kind"], loss=r.get("loss"),
                       position_type=r["position"]["tactics"]["type"], took_tactic=r.get("took_tactic"),
                       missed_tactic=r.get("missed_tactic"), hands_over_tactic=r.get("hands_over_tactic"),
                       plan_kinds=named, plan_from="rules" if kinds else "model",
                       text=coach.render_move(r))
            if m["type"] == "plan":
                row["hit"] = KM.get(m["kind"]) in named
                row["false_alarm"] = bool(r.get("hands_over_tactic"))
            else:
                # the system must see the tactic: taken, missed, or handed over (or the move loses >= 10)
                row["hit"] = bool(r.get("took_tactic") or r.get("missed_tactic") or r.get("hands_over_tactic")
                                  or (r.get("loss") or 0) >= 10 or r["position"]["tactics"]["type"] == "tactic")
            res.append(row)
            print(row["id"], row["type"], row["kind"], "HIT" if row["hit"] else "miss", row["plan_kinds"],
                  row["loss"], row["position_type"], flush=True)
            json.dump(res, open(out, "w"), indent=1)
    p = [r for r in res if r["type"] == "plan"]
    t = [r for r in res if r["type"] == "tactic"]
    print("plan hits", sum(r["hit"] for r in p), "/", len(p), "false alarms", sum(r["false_alarm"] for r in p),
          "| tactic hits", sum(r["hit"] for r in t), "/", len(t))


def game(pgn, out, md):
    g = chess.pgn.read_game(open(pgn))
    b = g.board()
    res, lines = [], [f"# {g.headers.get('White')} - {g.headers.get('Black')}, {g.headers.get('Date')}", ""]
    with EnginePool(workers=2, cache_path="/tmp/coach.sqlite") as pool:
        for i, mv in enumerate(g.mainline_moves()):
            if coach.PP.phase(b) == "middlegame":
                r = coach.explain_move(pool, b, mv, NODES)
                num = f"{i // 2 + 1}{'.' if b.turn else '...'}"
                text = coach.render_move(r)
                res.append(dict(ply=i, move=num + r["san"], loss=r.get("loss"), text=text,
                                flags={k: r.get(k) for k in ("took_tactic", "missed_tactic", "hands_over_tactic",
                                                             "punishes_planless")}))
                lines += [f"## {num} {r['san']}", "", text, ""]
                print(i, num + r["san"], r.get("loss"), flush=True)
                json.dump(res, open(out, "w"), indent=1)
                open(md, "w").write("\n".join(lines))
            b.push(mv)


if __name__ == "__main__":
    if sys.argv[1] == "moments":
        moments(sys.argv[2])
    else:
        game(sys.argv[2], sys.argv[3], sys.argv[4])
