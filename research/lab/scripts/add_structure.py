"""Add pawn-structure facts to an existing game-facts JSON (no engine needed).

usage: python research/lab/scripts/add_structure.py GAME.pgn FACTS.json OUT.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess.pgn  # noqa: E402

from lab.scripts.game_facts import structure_record  # noqa: E402


def main():
    pgn, facts, out = sys.argv[1:4]
    g = chess.pgn.read_game(open(pgn))
    recs = json.load(open(facts))
    b = g.board()
    for rec, mv in zip(recs, g.mainline_moves()):
        assert rec["san"] == b.san(mv), (rec["ply"], rec["san"], b.san(mv))
        rec["structure"] = structure_record(b, mv)
        b.push(mv)
    json.dump(recs, open(out, "w"), indent=1)
    print(len(recs), "records ->", out)


if __name__ == "__main__":
    main()
