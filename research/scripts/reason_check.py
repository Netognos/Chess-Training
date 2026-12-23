"""How often does a review really explain something? Counted per review, no engine, no imports from cu/.

  python3 scripts/reason_check.py [--show N] review.json ...
"""
import collections
import json
import re
import sys

EVAL = re.compile(r"after it (White|Black) is|would stay|stays|is then|more precise|was clearly better$|is a little")


def kind(q):
    """none / circular / eval-only / reason, for a marked move's one-liner."""
    t = q.get("short") or ""
    body = t.split(": ", 1)[1] if ": " in t else ""
    if not body:
        return "none"
    concrete = [p for p in re.split(r"; |, and |: ", body) if not EVAL.search(p) and not re.search(r"\ballows \S+$|^it allows \S+$|was (clearly |much )?better", p.rstrip("."))]
    concrete = [p for p in concrete if len(p.split()) > 2]
    if concrete or "does not take back" in body:
        return "reason"
    return "circular" if "allows" in body else "eval only"


if __name__ == "__main__":
    av, show = sys.argv[1:], 0
    if av[0] == "--show":
        show, av = int(av[1]), av[2:]
    c, blank, tot, ex, dup, sent = collections.Counter(), 0, 0, [], 0, 0
    per = collections.Counter()
    for f in av:
        g = json.load(open(f))
        if not isinstance(g, dict) or not g.get("plies"):
            continue
        for q in g["plies"]:
            tot += 1
            body = (q.get("short") or "").split(": ", 1)
            blank += len(body) < 2
            if q.get("cls") in ("inaccuracy", "mistake", "blunder"):
                k = kind(q)
                c[k] += 1
                per[(q["cls"], k)] += 1
                if k != "reason":
                    ex.append((q["cls"], q["num"] + q["san"], q["short"]))
        cv = g.get("coach_view") or {}
        key = " ".join(m["text"] for m in cv.get("moments", []))
        for s in re.split(r"(?<=\.) ", " ".join(cv.get("story", []))):
            if len(s) > 60:
                sent += 1
                dup += s.split(": ", 1)[-1].rstrip(".")[:60].lower() in key.lower()
    n = sum(c.values())
    print(f"{n} marked moves: " + ", ".join(f"{k} {v} ({100 * v / n:.0f}%)" for k, v in c.most_common()))
    print("  " + ", ".join(f"{a} {b} {v}" for (a, b), v in sorted(per.items())))
    print(f"{tot} moves, {blank} without a word ({100 * blank / tot:.0f}%); story sentences copied from the key moments: {dup} of {sent}")
    for e in ex[:show]:
        print("  ", *e, sep=" | ")
