"""Is the recommended move really good? For every marked move the position after the move that the review recommends is searched
again with many more nodes, and compared with what the review says about it.

  python3 scripts/advice_check.py [--nodes 3000000] review.json ...
"""
import argparse
import json
import os
import sys

import chess

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cu.engine import EnginePool  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reviews", nargs="+")
    ap.add_argument("--nodes", type=int, default=3_000_000)
    a = ap.parse_args()
    jobs = []
    for f in a.reviews:
        for q in json.load(open(f))["plies"]:
            al = q.get("alternatives") or []
            if q["cls"] in ("inaccuracy", "mistake", "blunder") and al:
                b = chess.Board(q["fen"])
                b.push_uci(al[0]["uci"])
                if not b.is_game_over():
                    jobs.append((os.path.basename(f)[:28], q, al[0], b.fen()))
    with EnginePool() as pool:
        res = pool.analyse([j[3] for j in jobs], nodes=a.nodes, multipv=1)
    bad = 0
    for (f, q, al, _), r in zip(jobs, res):
        s = 1 if q["color"] == "w" else -1
        ln = r.lines[0]
        now = -ln.cp if ln.mate is None else (-9999 if ln.mate > 0 else 9999)
        said = s * al["eval"]["cp"] if al["eval"].get("cp") is not None else (9999 if s * al["eval"]["mate"] > 0 else -9999)
        now, said = max(-1000, min(1000, now)), max(-1000, min(1000, said))
        if said - now >= 100 and now < 400:
            bad += 1
            print(f"  {f} {q['num']}{q['san']}: {al['san']} was said to be {said / 100:+.1f}, is {now / 100:+.1f}")
    print(f"{len(jobs)} recommended moves, {bad} that are a pawn or more worse than the review says ({100 * bad / max(1, len(jobs)):.0f}%)")


if __name__ == "__main__":
    main()
