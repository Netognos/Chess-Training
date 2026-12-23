"""Component B: evaluate solver outputs against the solution and the ground-truth themes.

usage: python lab/scripts/run_evaluator.py --set test --solver ../benchmarks/puzzles/solver_test.jsonl --out ../benchmarks/puzzles/eval_test.json
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from cu.engine import EnginePool  # noqa: E402
from lab.evaluator import evaluate, summarise, theme_map  # noqa: E402
from lab.knowledge import KnowledgeBase  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default=os.path.join(os.path.dirname(__file__), "..", "..", "..", "benchmarks", "puzzles"))
    ap.add_argument("--set", default="test")
    ap.add_argument("--solver", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--nodes", type=int, default=2_000_000)
    a = ap.parse_args()
    P = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(a.puzzles, f"{a.set}.jsonl"))}
    S = [json.loads(l) for l in open(a.solver)]
    kb = KnowledgeBase.load()
    tm = theme_map(kb)
    rows = []
    with EnginePool() as pool:
        for s in S:
            rows.append(evaluate(pool, kb, P[s["id"]], s, tm, nodes=a.nodes))
    summ = summarise(rows)
    summ["solver_seconds_mean"] = round(sum(s.get("seconds", 0) for s in S) / len(S), 2)
    json.dump(dict(summary=summ, rows=rows), open(a.out, "w"), indent=1)
    print(json.dumps(summ["overall"], indent=1))
    for b, v in summ["by_band"].items():
        print(b, v)


if __name__ == "__main__":
    main()
