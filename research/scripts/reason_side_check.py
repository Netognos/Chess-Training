"""Does the engine agree with 'X was the one good move' and 'Only X punishes it'? A fresh search on three moves, 1.5 million nodes.

  STOCKFISH=... python3 scripts/reason_side_check.py [--nodes N] review.json ...
"""
import argparse
import json
import os
import re
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cu.engine import EnginePool    # noqa: E402
from cu.scoring import win_pct    # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reviews", nargs="+")
    ap.add_argument("--nodes", type=int, default=1_500_000)
    a = ap.parse_args()
    jobs = []
    for f in a.reviews:
        for q in json.load(open(f))["plies"]:
            for x, fen in ((r"(\S+) was the one good move", q["fen"]), (r"Only (\S+) punishes it", q["fen_after"])):
                m = re.search(x, q.get("short") or "")
                if m:
                    jobs.append((os.path.basename(f), q, m[1], fen, "good" in x))
    wp = lambda ln: 100.0 if ln.mate and ln.mate > 0 else 0.0 if ln.mate else win_pct(ln.cp)    # noqa: E731
    bad = 0
    with EnginePool() as pool:
        for (f, q, san, fen, good), r in zip(jobs, pool.analyse([j[3] for j in jobs], a.nodes, 3)):
            b = chess.Board(fen)
            got = [(b.san(chess.Move.from_uci(x.pv[0])), round(wp(x))) for x in r.lines]
            if not got or got[0][0] != san or len(got) > 1 and got[0][1] - got[1][1] < 6:
                bad += 1
                print(f"  {f[:24]} {q['num']}{q['san']}: '{san}' {'was the one good move' if good else 'punishes it'}, engine: {got}")
    print(f"{len(jobs)} sentences about the only move, {bad} the engine does not confirm")


if __name__ == "__main__":
    main()
