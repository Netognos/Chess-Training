"""The first page (cu/teacher.py): every moment in three steps, nothing twice, short enough, and every move that is named can be
played where it is named. usage: python3 scripts/teacher_check.py review.json ..."""
import json
import os
import re
import sys

import chess

MV = re.compile(r"(\d+)(\.\.\.|\.)((?:O-O(?:-O)?|[NBRQK]?[a-h]?[1-8]?x?[a-h][1-8](?:=[NBRQ])?)[+#]?)((?: (?:\d+\.)?(?:O-O(?:-O)?|[NBRQK]?[a-h]?[1-8]?x?[a-h][1-8](?:=[NBRQ])?)[+#]?)*)")


def positions(g, i):
    """The positions reached in the game and in the stored lines around move i."""
    out = {}
    ps = g["plies"]
    for q in ps[max(0, i - 8):i + 12]:
        for fen, ucis in [(q["fen"], [q["uci"]])] + [(x["start"], [m["uci"] for m in x["moves"]]) for x in q.get("lines", [])] + [(q["fen"], [m["uci"] for m in a.get("moves") or [dict(uci=a["uci"])]]) for a in q.get("alternatives") or []]:
            b = chess.Board(fen)
            for u in ucis:
                m = chess.Move.from_uci(u)
                if m not in b.legal_moves:
                    break
                out.setdefault((b.fullmove_number, b.turn), set()).add(b.san(m).rstrip("+#"))
                b.push(m)
    return out


bad = moments = steps = long_ = moves = 0
for f in sys.argv[1:]:
    g = json.load(open(f))
    t = (g.get("coach_view") or {}).get("teach")
    for k in ("coach_errors", "briefing_error", "plan_tests_error"):
        if g.get(k):
            bad += 1
            print(os.path.basename(f), k, g[k])
    if not t:
        if len(g["plies"]) >= 12:
            bad += 1
            print(os.path.basename(f), "has no first page")
        continue
    name = os.path.basename(f)[-14:-5]
    words = len(" ".join(t["story"] + [x for m in t["moments"] for x in (m["what"], m["used"], m["better"])] + [x["text"] for x in t["aims"].values()] + [x["rule"] + x["here"] for x in t["habits"].values()]).split())
    if words > 420:
        long_ += 1
        print(name, "first page has", words, "words")
    for m in t["moments"]:
        moments += 1
        ok = [k for k in ("what", "used", "better") if m[k]]
        steps += len(ok) == 3
        if len(ok) < 3:
            print(name, m["title"], "misses", set(("what", "used", "better")) - set(ok))
        pos = positions(g, m["idx"])
        for k in ok:
            for z in MV.finditer(m[k]):
                n, turn = int(z[1]), z[2] == "."
                for s in [z[3]] + re.sub(r"\d+\.", "", z[4]).split():
                    moves += 1
                    if s.rstrip("+#") not in pos.get((n, turn), ()):
                        bad += 1
                        print(name, m["title"], k, "names", n, s)
                    n, turn = (n, False) if turn else (n + 1, True)
    for s in t["story"] + [x for m in t["moments"] for x in (m["what"], m["used"], m["better"])]:
        if re.search(r"\b([a-z]{2,}) \1\b|: \.|(?<!\.)\.\.(?!\.)|  |\(\)|; ;|: it (?:\W|$)|None", s):
            bad += 1
            print(name, "text:", s[:160])
print(f"{moments} moments, {steps} with all three steps, {moves} moves named; {bad} errors, {long_} pages too long")
