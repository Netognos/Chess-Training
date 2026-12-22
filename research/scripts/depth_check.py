"""What does the fast review lose against the deep one? Same games, both reviews: marks, evaluations, key moments.

  python3 scripts/depth_check.py DEEP_DIR FAST_DIR
"""
import glob
import json
import os
import sys

BAD = ("mistake", "blunder")
n = same = both = only_d = only_f = 0
err, best, km, kf, secs, big = [], 0, 0, 0, [], 0
for f in sorted(glob.glob(os.path.join(sys.argv[1], "*.json"))):
    g = os.path.join(sys.argv[2], os.path.basename(f))
    if "index" in f or not os.path.exists(g):
        continue
    a, b = json.load(open(f)), json.load(open(g))
    secs.append(b["seconds"])
    for p, q in zip(a["plies"], b["plies"]):
        n += 1
        err.append(abs(p["eval"]["wp"] - q["eval"]["wp"]))
        x, y = p["cls"] in BAD, q["cls"] in BAD
        both += x and y
        only_d += x and not y
        only_f += y and not x
        big += p["cls"] == "blunder" and q["cls"] not in BAD + ("inaccuracy",)
        same += p["cls"] == q["cls"]
        l1, l2 = p.get("alternatives") or [{}], q.get("alternatives") or [{}]
        best += l1[0].get("uci") == l2[0].get("uci")
    m = {x["idx"] for x in a["coach_view"]["moments"] if x["kind"] != "plan"}
    k = {x["idx"] for x in b["coach_view"]["moments"] if x["kind"] != "plan"}
    km += len(m)
    kf += len(m & k)
err.sort()
print(f"{len(secs)} games, {sum(secs) / len(secs):.1f} s per game (longest {max(secs):.1f}); {n} moves")
print(f"win-chance difference: mean {sum(err) / n:.1f}, 90% within {err[int(.9 * n)]:.1f} points; same first choice {100 * best / n:.0f}%")
print(f"mistakes and blunders: {both} found by both, {only_d} missed by fast, {only_f} extra in fast; blunders called fine: {big}")
print(f"same mark on {100 * same / n:.0f}% of moves; key moments kept {kf} of {km}")
