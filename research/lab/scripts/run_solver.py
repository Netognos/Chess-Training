"""Component A: run the blind solver. Reads ONLY the 'id' and 'fen' fields of the puzzle file.

usage: python lab/scripts/run_solver.py --set test --out ../benchmarks/puzzles/solver_test.jsonl [--nodes 1000000]
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from cu.engine import EnginePool  # noqa: E402
from lab.solver import solve  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default=os.path.join(os.path.dirname(__file__), "..", "..", "..", "benchmarks", "puzzles"))
    ap.add_argument("--set", default="test")
    ap.add_argument("--out", required=True)
    ap.add_argument("--nodes", type=int, default=1_000_000)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    # only id + fen are read: the solver never sees solution, themes or rating
    items = [{k: v for k, v in json.loads(l).items() if k in ("id", "fen")}
             for l in open(os.path.join(a.puzzles, f"{a.set}.jsonl"))]
    if a.limit:
        items = items[: a.limit]
    done = set()
    if os.path.exists(a.out):
        done = {json.loads(l)["id"] for l in open(a.out)}
    t0 = time.perf_counter()
    with EnginePool() as pool, open(a.out, "a") as fh:
        for i, it in enumerate(items):
            if it["id"] in done:
                continue
            t = time.perf_counter()
            s = solve(pool, it["fen"], nodes=a.nodes).as_dict()
            s["id"] = it["id"]
            s["seconds"] = round(time.perf_counter() - t, 2)
            fh.write(json.dumps(s) + "\n")
            fh.flush()
            if i % 20 == 0:
                print(i, it["id"], s["first_san"], s["objective"], s["motifs"], flush=True)
    print("done", round(time.perf_counter() - t0, 1), "s")


if __name__ == "__main__":
    main()
