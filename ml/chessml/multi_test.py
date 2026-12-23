"""Idea-without-moves on positions with SEVERAL good moves: the old review positions P1-P6 and the user's own game
(positions before each move the user annotated). Grading: the solver's move is good if it is within GOOD_WP win%
of the engine's best (deep MultiPV); also the win% it gives away.
build:  python -m chessml.multi_test build
grade:  python -m chessml.multi_test grade A.json B.json ...
"""
from __future__ import annotations

import json
import os
import sys

import chess
import chess.pgn

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "research"))
OUT = os.path.join(ROOT, "benchmarks", "ml", "multi_test")
KEYP = "/tmp/multi_key.json"


def positions():
    P = json.load(open(os.path.join(ROOT, "benchmarks", "llm_bridge", "positions.json")))
    out = [dict(q=k, fen=v, source="review sheet", human_idea=None) for k, v in P.items()]
    notes = json.load(open(os.path.join(ROOT, "benchmarks", "games", "netognos_2026-12-06_notes.json")))["points"]
    g = chess.pgn.read_game(open(os.path.join(ROOT, "research", "review_archive", "game_2026-12-06.pgn")))
    mvs = list(g.mainline_moves())
    for n in notes:
        if n["ply"] >= 90:
            continue
        b = chess.Board()
        for m in mvs[:n["ply"]]:   # notes count plies from 0: this is the position before the move
            b.push(m)
        out.append(dict(q=f"G{n['ply']:02d}", fen=b.fen(), source=f"user's game, before {n['move']}",
                        human_idea=n["idea"], played=n["move"]))
    return out


def build():
    from cu.engine import EnginePool
    from lab.idea_system import describe
    from chessml.hint import load_model
    net = load_model()
    pos = positions()
    os.makedirs(OUT, exist_ok=True)
    key, pz, hints = {}, [], {}
    with EnginePool(workers=2) as pool:
        for p in pos:
            b = chess.Board(p["fen"])
            deep = pool.analyse([p["fen"]], nodes=3_000_000, multipv=8)[0].lines
            from lab.idea_system import _wp
            w0 = _wp(deep[0])
            scores = {b.san(chess.Move.from_uci(ln.pv[0])): round(_wp(ln), 1) for ln in deep}
            good = [m for m, w in scores.items() if w0 - w <= 5.0]
            d = describe(pool, p["fen"], net=net)
            key[p["q"]] = dict(**p, best_wp=w0, scores=scores, good=good, structure_facts=str(d["facts"])[:3000])
            pz.append(dict(q=p["q"], fen=p["fen"], to_move="White" if b.turn else "Black", source=p["source"]))
            hints[p["q"]] = dict(hint=d["text"], violations=d["violations"], good_targets=d["good_targets"])
            print(p["q"], len(good), "good |", d["text"][:200], flush=True)
    json.dump(pz, open(os.path.join(OUT, "positions.json"), "w"), indent=1)
    json.dump(hints, open(os.path.join(OUT, "hints_structure.json"), "w"), indent=1)
    json.dump(key, open(KEYP, "w"), indent=1)


def grade(paths):
    from cu.engine import EnginePool
    from lab.idea_system import _wp
    key = json.load(open(KEYP))
    rep = {}
    with EnginePool(workers=2) as pool:
        for path in paths:
            ans = json.load(open(path))
            rows = []
            for q, k in key.items():
                b = chess.Board(k["fen"])
                given = (ans.get(q) or {}).get("move", "")
                try:
                    mv = b.parse_san(given)
                    san = b.san(mv)
                except Exception:  # noqa: BLE001
                    rows.append(dict(q=q, given=given, good=False, loss=None))
                    continue
                if san in k["scores"]:
                    w = k["scores"][san]
                else:
                    a = b.copy()
                    a.push(mv)
                    r = pool.analyse([a.fen()], nodes=3_000_000)[0].best
                    w = 100 - _wp(r) if not a.is_checkmate() else 100.0
                loss = round(max(0.0, k["best_wp"] - w), 1)
                rows.append(dict(q=q, given=san, good=loss <= 5.0, loss=loss, n_good=len(k["good"]), best=k["good"][0]))
            ls = [r["loss"] for r in rows if r["loss"] is not None]
            name = os.path.basename(path).replace(".json", "")
            rep[name] = dict(good=sum(r["good"] for r in rows), n=len(rows), mean_loss=round(sum(ls) / len(ls), 1),
                             big_mistakes=sum(1 for x in ls if x >= 15), rows=rows)
            print(name, rep[name]["good"], "/", len(rows), "mean win% lost", rep[name]["mean_loss"], "blunders", rep[name]["big_mistakes"])
    json.dump(rep, open(os.path.join(OUT, "grades.json"), "w"), indent=1)


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build()
    else:
        grade(sys.argv[2:])
