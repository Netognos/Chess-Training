"""Strict puzzle metrics (audit correction): no credit without a named motif; objective compared with a trivial baseline.
usage: python lab/scripts/strict_metrics.py --set test --eval ../benchmarks/puzzles/eval_test.json --solver ../benchmarks/puzzles/solver_test.jsonl"""
import argparse
import json
import os

BANDS = ["400-800", "800-1200", "1200-1600", "1600-2000", "2000-2400", "2400-3200"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", default=os.path.join(os.path.dirname(__file__), "..", "..", "..", "benchmarks", "puzzles"))
    ap.add_argument("--set", required=True)
    ap.add_argument("--eval", required=True)
    ap.add_argument("--solver", required=True)
    a = ap.parse_args()
    P = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(a.puzzles, f"{a.set}.jsonl"))}
    S = {json.loads(l)["id"]: json.loads(l) for l in open(a.solver)}
    R = json.load(open(a.eval))["rows"]
    # trivial objective baseline from the engine eval only
    def base(s):
        v = s["eval_cp"]
        return "mate" if v >= 9000 else "advantage" if v >= 200 else "equality"
    base_ok = sum(1 for r in R if base(S[r["id"]]) == r["gt_objective"]) / len(R)
    nm = [r for r in R if r["gt_objective"] != "mate" and r["has_gt_motif"]]
    strict = lambda rs: round(sum(1 for r in rs if r["valid"] and r["motif_hit"]) / len(rs), 3) if rs else None  # noqa: E731
    prec = [r["motif_precision"] for r in nm if r["motif_precision"] is not None]
    out = dict(set=a.set, n=len(R), mate=sum(1 for r in R if r["gt_objective"] == "mate"),
               no_motif_non_mate=sum(1 for r in R if r["gt_objective"] != "mate" and not r["has_gt_motif"]),
               non_mate_with_motif=len(nm),
               objective_solver=round(sum(r["objective_ok"] for r in R) / len(R), 3), objective_eval_baseline=round(base_ok, 3),
               strict_understood_non_mate_motif=strict(nm),
               motif_precision_non_mate=round(sum(prec) / len(prec), 3) if prec else None,
               by_band={b: dict(n=len([r for r in nm if r["band"] == b]), strict=strict([r for r in nm if r["band"] == b])) for b in BANDS})
    print(json.dumps(out, indent=1))
    json.dump(out, open(a.eval.replace(".json", "_strict.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
