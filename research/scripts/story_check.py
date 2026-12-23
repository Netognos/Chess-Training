"""Does the measured story of a piece (cu/piece_story) agree with a real search? For a sample of pieces and men the worth is
measured again with searches of --nodes nodes instead of the quick evaluation.

  python3 scripts/story_check.py review.json ... [--sample 150] [--nodes 20000]
"""
import argparse
import json
import os
import random
import sys

import chess

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cu import piece_story as PS, square_map as SM  # noqa: E402
from cu.engine import EnginePool  # noqa: E402

KINDS = {"a": "man in its way", "p": "pawn takes squares"}


class Slow:
    """The quick interface, answered by real searches."""

    def __init__(self, pool, nodes):
        self.pool, self.nodes = pool, nodes

    def quick(self, fens, **_):
        out = []
        for f, r in zip(fens, self.pool.analyse(fens, nodes=self.nodes, multipv=1)):
            ln = r.lines[0] if r.lines else None
            v = 0 if ln is None else ln.cp if ln.mate is None else 3000 if ln.mate > 0 else -3000
            out.append(v if chess.Board(f).turn else -v)
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reviews", nargs="+")
    ap.add_argument("--sample", type=int, default=40, help="positions")
    ap.add_argument("--nodes", type=int, default=20_000)
    a = ap.parse_args()
    boards = [chess.Board(q["fen"]) for f in a.reviews for q in json.load(open(f))["plies"] if abs(q["eval"].get("cp") or 9999) < 400]
    boards = random.Random(1).sample(boards, min(a.sample, len(boards)))
    with EnginePool() as pool:
        got = []
        for p in (pool, Slow(pool, a.nodes)):
            mp = SM.maps(p, boards, [set()] * len(boards))
            for b, m in zip(boards, mp):
                m["m"] = {n: "" for n in m["v"]}
            PS.factors(p, boards, mp, 3 if p is pool else 0)
            got.append(mp)
    tally = {}
    for q, s in zip(*got):
        for sq, fs in q["f"].items():
            deep = {z[0]: z[1] for z in s["f"].get(sq, [])}
            for t, d, kind in fs:
                if t not in deep:
                    continue
                x = -deep[t]
                size = "0.3-0.4" if abs(d) < 5 else "0.5-0.9" if abs(d) < 10 else "1.0+"
                for key in ("all", KINDS[kind], size):
                    z = tally.setdefault(key, [0, 0, 0])
                    z[0] += 1
                    z[1] += x >= 1
                    z[2] += x <= -1
    print(f"{len(boards)} positions; the search (0.1 point or more) agrees / says the opposite")
    for key, (n, y, o) in sorted(tally.items()):
        print(f"  {key:26} {n:5}  {y / n:4.0%}  {o / n:4.0%}")


if __name__ == "__main__":
    main()
