"""How often is the 'usual result' of an endgame type true? Random legal positions per type, judged by Stockfish.

  STOCKFISH=... python3 scripts/endgame_types_check.py [--n 12] [--nodes 300000]
The positions are drawn at random (not hand-picked), both colours, and only count when the classifier gives that type.
"""
import argparse
import collections
import os
import random
import sys

import chess
import chess.engine

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cu import endgame_types as E    # noqa: E402

# material to place: strong side / weak side (letters), pawns included
MATERIAL = ["KP/K", "KPP/K", "KP/KP", "KR/KR", "KRP/KR", "KRPP/KR", "KR/KP", "KR/KPP", "KRP/K", "KRR/KR", "KB/KP", "KN/KP", "KBP/KB", "KBPP/KB",
            "KBP/KN", "KNP/KB", "KNP/KN", "KNN/KP", "KBB/KN", "KBB/KB", "KQ/KP", "KQP/KQ", "KQ/KRP", "KPPP/KPPP", "KPPP/KPP", "KRPPP/KRPP", "KRPPPP/KRPPP",
            "KRPPP/KRP", "KRPP/KRP", "KRBPPP/KRBPPP", "KBPPPP/KBPPPP", "KQ/KPP", "KQPP/KRPP", "KQPP/KNBP", "KQPP/KQP", "KNPPP/KNPP", "KBPPP/KNPPP", "KRRPP/KRNPP",
            "KBNPP/KBPP", "KPPPP/KPPPP", "KPP/KP", "KRNPP/KRNPP", "KRBPP/KRNPP", "KBNPP/KBNPP", "KQNPP/KQNPP", "KBPPPP/KBPPPP", "KBBNPP/KQPP"]


def place(rng, m):
    b = chess.Board(None)
    flip = rng.random() < 0.5
    for part, col in zip(m.split("/"), (not flip, flip)):
        for ch in part:
            sqs = [s for s in chess.SQUARES if b.piece_at(s) is None and (ch != "P" or 1 <= chess.square_rank(s) <= 6)]
            b.set_piece_at(rng.choice(sqs), chess.Piece.from_symbol(ch if col else ch.lower()))
    b.turn = rng.random() < 0.5
    return b if b.is_valid() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--nodes", type=int, default=300_000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tries", type=int, default=12_000)
    a = ap.parse_args()
    rng, got = random.Random(a.seed), collections.defaultdict(list)
    for m in MATERIAL:
        for _ in range(a.tries):
            b = place(rng, m)
            if b is None or b.is_check() or any(b.is_capture(x) for x in b.legal_moves):     # quiet positions only
                continue
            t = E.classify(b)
            if t and len(got[t["id"]]) < a.n:
                got[t["id"]].append((b, t))
    e = chess.engine.SimpleEngine.popen_uci(os.environ["STOCKFISH"])
    e.configure({"Threads": 1, "Hash": 64})
    new = {t["id"] for t in E.TYPES if "vtest" in t}
    for t in E.TYPES:
        if t["id"] not in new:
            continue
        k = got.get(t["id"], [])
        c = collections.Counter()
        for b, x in k:
            strong = chess.WHITE if x["stronger"] != "Black" else chess.BLACK
            s = e.analyse(b, chess.engine.Limit(nodes=a.nodes))["score"].pov(strong).score(mate_score=10000)
            c["win" if s >= 250 else "loss" if s <= -250 else "draw" if abs(s) <= 60 else "unclear"] += 1
        print(f"{t['id']:24} n={len(k):2}  {dict(c)}  | {k[0][1]['result'] if k else '-'}" + (f"  e.g. {k[0][0].fen()}" if k else ""))
    e.quit()


if __name__ == "__main__":
    main()
