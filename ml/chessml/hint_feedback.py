"""Feedback round for the idea-without-moves experiment: for each puzzle the solver missed, the structure rewrites
its description by adding WHY the solver's move fails (engine refutation, in idea terms, no move notation).
usage: python -m chessml.hint_feedback --grades G.json --run answers_relational --hints hints_relational.json --out X.json --packet DIR
"""
from __future__ import annotations

import argparse
import json
import os

import chess

from .hint import check_hint_l2, contrast_sentence, informative_rewrite

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "benchmarks", "ml", "hint_test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grades", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--hints", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--packet", required=True)
    ap.add_argument("--informative", action="store_true", help="use why_not() conditions instead of the plain contrast")
    a = ap.parse_args()
    from cu.engine import EnginePool
    key = json.load(open("/tmp/hint_key.json"))
    g = json.load(open(os.path.join(D, a.grades)))
    H = json.load(open(os.path.join(D, a.hints)))
    fails = [r for r in g[a.run]["rows"] if not r["ok"] and r["given"]]
    out = {}
    with EnginePool(workers=2) as pool:
        for r in fails:
            q = r["q"]
            k = key[q]
            b = chess.Board(k["fen_before"])
            b.push_uci(k["moves"][0])
            first = chess.Move.from_uci(k["moves"][1])
            if a.informative:
                h = informative_rewrite(pool, b, H[q]["hint"], r["given"], k["moves"][1:])
                c = h[len(H[q]["hint"]):]
            else:
                c = contrast_sentence(pool, b, r["given"], {first.from_square, first.to_square})
                h = H[q]["hint"] + " " + c
            v = check_hint_l2(h, b, first)
            if v:
                h = H[q]["hint"] + " Careful: the most natural try here does not work; the right idea hits a different point."
                v = check_hint_l2(h, b, first)
            out[q] = dict(hint=h, violations=v, previous_wrong=r["given"])
            print(q, v, "|", c, flush=True)
    json.dump(out, open(os.path.join(D, a.out), "w"), indent=1)
    pz = {p["q"]: p for p in json.load(open(os.path.join(D, "puzzles.json")))}
    os.makedirs(a.packet, exist_ok=True)
    json.dump([dict(q=q, fen=pz[q]["fen"], to_move=pz[q]["to_move"], opponent_last_move=pz[q]["last_move"],
                    idea_description=out[q]["hint"]) for q in out], open(os.path.join(a.packet, "packet.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
