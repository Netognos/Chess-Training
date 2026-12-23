"""Are the numbers of cu/worth.py steady and right?  STOCKFISH=... python3 scripts/worth_check.py [--typical] [--nodes N] review.json ...

steady   how much the worth of a man that stood still changes in one half-move while the evaluation stayed the same (0.3 pawns)
both     positions where both sides have a number for every man
moves    moves called safe (cost under 0.5) or bad (cost over 1.5): does a search 50 times longer agree?"""
import argparse
import collections
import json
import os
import random
import statistics as st
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cu import worth as W    # noqa: E402
from cu.engine import EnginePool    # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reviews", nargs="+")
    ap.add_argument("--typical", action="store_true")
    ap.add_argument("--nodes", type=int, default=2000)
    a = ap.parse_args()
    G = [json.load(open(f)) for f in a.reviews]
    with EnginePool() as pool:
        if a.typical:
            d = collections.defaultdict(list)
            for g in G:
                bs = [chess.Board(q["fen"]) for q in g["plies"]][::3]
                for b, row in zip(bs, W.raw(pool, bs, a.nodes)):
                    for s, r in row.items():
                        d[b.piece_type_at(s)].append(r * W.TYPICAL[b.piece_type_at(s)])
            print({chess.piece_name(k): [round(x, 1) for x in st.quantiles(v, n=10)] for k, v in sorted(d.items())})
            return
        jump, n_all, miss, jobs = [], 0, 0, []
        for f, g in zip(a.reviews, G):
            P = g["plies"]
            for k in ("briefing_error", "coach_errors", "plan_tests_error"):
                if g.get(k):
                    print("ERROR in", f, k, g[k])
            for i, q in enumerate(P):
                b, m = chess.Board(q["fen"]), q.get("map") or {}
                n_all += 1
                miss += any(chess.square_name(s) not in m.get("v", {}) for s, p in b.piece_map().items() if p.piece_type != chess.KING)
                for s, l in (m.get("mv") or {}).items():
                    if b.color_at(chess.parse_square(s)) == b.turn:
                        jobs += [(b.fen(), s + z[0], z[1]) for z in l]
                if i and abs((q["eval"]["cp"] or 0) - (P[i - 1]["eval"]["cp"] or 0)) <= 30 and "x" not in P[i - 1]["san"]:
                    for s, v in m.get("v", {}).items():
                        w = ((P[i - 1].get("map") or {}).get("v") or {}).get(s)
                        if w is not None and s != P[i - 1]["uci"][2:4]:
                            jump.append(abs(v - w) / W.NOMINAL[b.piece_type_at(chess.parse_square(s))])
        q = st.quantiles(jump, n=20)
        print(f"steady: middle {q[9]:.2f}, 9 of 10 under {q[17]:.2f} of the piece's usual worth ({len(jump)} pairs)")
        print(f"both sides complete in {n_all - miss} of {n_all} positions")
        random.seed(3)
        safe, bad = [j for j in jobs if j[2] <= 5], [j for j in jobs if j[2] >= 15]
        for name, js in (("safe", random.sample(safe, min(120, len(safe)))), ("bad", random.sample(bad, min(120, len(bad))))):
            fs = []
            for f, u, _ in js:
                b = chess.Board(f)
                fs.append(f)
                m = next(m for m in b.legal_moves if m.uci()[:4] == u)
                b.push(m)
                fs.append(b.fen())
            e = [W._cp(r) if r and r.best else 0 for r in pool.analyse(fs, nodes=100_000)]
            c = [(e[2 * k] + e[2 * k + 1]) / 10 for k in range(len(js))]
            ok = sum(x <= 10 if name == "safe" else x >= 8 for x in c)
            print(f"{name}: {ok} of {len(js)} agree with a long search")


if __name__ == "__main__":
    main()
