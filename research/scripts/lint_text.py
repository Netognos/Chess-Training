"""Looks for broken sentences in finished reviews: loose punctuation, empty brackets, doubled words, None.

  python3 scripts/lint_text.py review.json ...
"""
import collections
import json
import re
import sys

SKIP = {"fen", "fen_after", "pv", "uci", "line", "start", "map", "end_map", "headers", "after", "end_line"}
RULES = (("double space", r"  "), ("space before", r" [.,;](?!\.)"), ("double punctuation", r"[,;:][.,;]|(?<!\.)\.\.(?!\.)"), ("word twice", r"\b([a-z]+) \1\b"),
         ("empty brackets", r"\(\s*\)"), ("bracket not closed", r"^[^)]*\([^)]*$"), ("None", r"\bNone\b|\bnan\b"), ("ends with a colon", r":\s*$"), ("loose and", r" and[.;,](?:\s|$)"))
bad, n = collections.Counter(), 0


def walk(x, path):
    global n
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in SKIP:
                walk(v, path + "/" + k)
    elif isinstance(x, list):
        for v in x:
            walk(v, path)
    elif isinstance(x, str) and len(x) > 12:
        n += 1
        for name, rx in RULES:
            m = re.search(rx, x)
            if m:
                bad[(name, path, x[max(0, m.start() - 45):m.end() + 35])] += 1


for f in sys.argv[1:]:
    d = json.load(open(f))
    if isinstance(d, dict) and d.get("plies"):
        walk({k: d.get(k) for k in ("coach_view", "briefing", "opening_summary", "plies", "summary")}, "")
print(f"{n} texts, {sum(bad.values())} with a broken sentence")
for k, v in bad.most_common(20):
    print("  ", v, *k, sep=" | ")
