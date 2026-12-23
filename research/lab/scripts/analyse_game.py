"""Analyse every middlegame move of a game with the tuned coach (decide.py + coach_config.json).

usage: python lab/scripts/analyse_game.py GAME.pgn OUT.md [--nodes 150000]
Opening moves are left to the opening book and endgame moves to the endgame tools; the report says where each
phase starts.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402
import chess.pgn  # noqa: E402

from lab import decide  # noqa: E402
from lab.dossier import collect  # noqa: E402
from cu.engine import EnginePool  # noqa: E402
from lab.plan_play import phase  # noqa: E402

CFG = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "lab", "coach_config.json")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pgn")
    ap.add_argument("out")
    ap.add_argument("--nodes", type=int, default=150_000)
    a = ap.parse_args()
    g = chess.pgn.read_game(open(a.pgn))
    moves = list(g.mainline_moves())
    b = g.board()
    h = g.headers
    lines = [f"# {h.get('White')} - {h.get('Black')}, {h.get('Date')}", ""]
    last = None
    with EnginePool(workers=2, cache_path="/tmp/analyse_game.sqlite") as pool:
        for i, mv in enumerate(moves):
            ph = phase(b)
            num = f"{i // 2 + 1}{'.' if b.turn else '...'}"
            if ph != last:
                lines += [f"*From {num} {b.san(mv)}: {ph}" + (" (opening book)" if ph == "opening" else
                                                               " (endgame tools)" if ph == "endgame" else "") + "*", ""]
                last = ph
            if ph == "middlegame":
                d = collect(pool, b, mv.uci(), [m.uci() for m in moves[i + 1:i + 7]], base=a.nodes, deep=None)
                cl = decide.claims(d, CFG)
                lines += [f"## {num} {b.san(mv)}", "", decide.render(d, cl, CFG), ""]
                print(i, num + b.san(mv), flush=True)
                open(a.out, "w").write("\n".join(lines))
            b.push(mv)
    open(a.out, "w").write("\n".join(lines))


if __name__ == "__main__":
    main()
