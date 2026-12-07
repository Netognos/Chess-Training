"""Render annotated moves (annot.jsonl + walls.jsonl) into markdown sections per game phase.

usage: python scripts/render_game.py ANNOT WALLS OUTDIR
Writes one markdown file per phase (phase_1.md ...) so a document can be filled section by section.
"""
import json
import os
import re
import sys

annot = [json.loads(l) for l in open(sys.argv[1])]
walls = {json.loads(l)["ply"]: json.loads(l)["walls"] for l in open(sys.argv[2])}
outdir = sys.argv[3]
os.makedirs(outdir, exist_ok=True)
TYPICAL = {"B": 608, "N": 542, "P": 153, "Q": 1284, "R": 732}     # FSF medians, 657 pieces
NAMES = {"p": "pawn", "n": "knight", "b": "bishop", "r": "rook", "q": "queen"}
PHASES = [("Opening (moves 1–13)", 0, 26), ("Middlegame (moves 14–27)", 26, 54),
          ("The turning point (moves 28–32)", 54, 64), ("Endgame and mating net (moves 33–48)", 64, 999)]
MARK = {"blunder": "??", "mistake": "?", "inaccuracy": "?!", "only move (found it)": "!"}


def piece_line(ply, side):
    W = walls.get(ply) or []
    mover = [w for w in W if w["side"] == "theirs"]          # after the move, the mover is 'theirs'
    if not mover:
        return None
    nonp = [w for w in mover if w["piece"].upper() != "P"]
    parts = []
    if nonp:
        rel = lambda w: w["wall"] / TYPICAL[w["piece"].upper()]
        weak, strong = min(nonp, key=rel), max(nonp, key=rel)
        parts.append(f"strongest {NAMES[strong['piece'].lower()]} {strong['square']} ({rel(strong):.1f}× typical), "
                     f"weakest {NAMES[weak['piece'].lower()]} {weak['square']} ({rel(weak):.1f}×)")
    sh = [w for w in mover if w["empty_square_worth"] <= -120]
    bl = [w for w in mover if w["empty_square_worth"] >= 120]
    if sh:
        parts.append("cover: " + ", ".join(f"{NAMES[w['piece'].lower()]} {w['square']}" for w in sh))
    if bl:
        parts.append("in its own way: " + ", ".join(f"{NAMES[w['piece'].lower()]} {w['square']}" for w in bl))
    return f"{side}'s pieces: " + "; ".join(parts) + "."


def tidy(n):
    n = n.replace(" | ", " ").replace("  ", " ")
    n = re.sub(r"\(-?\d+% of what", lambda m: m.group(0), n)
    return n


for title, lo, hi in PHASES:
    out = []
    for r in annot:
        if not (lo <= r["ply"] < hi):
            continue
        num = f"{r['num']}." if r["side"] == "White" else f"{r['num']}..."
        notes = r["notes"]
        evl = re.search(r"eval before ([+-][\d.]+).*?: ([+-][\d.]+)\. Verdict: (.*)$", notes[0])
        head = f"**{num} {r['move']}{MARK.get(r['verdict'], '')}** ({r['verdict']}"
        if evl:
            head += f"; {evl.group(1)} → {evl.group(2)}"
        head += ")"
        body = []
        for n in notes[1:]:
            if n.startswith("White's pieces") or n.startswith("Black's pieces") or n.startswith("(piece readings"):
                continue
            if n.startswith("Why it is a mistake: "):
                n = n.replace("Why it is a mistake: ", "Why: ")
                # drop the repeated cost header (already in the verdict)
                n = re.sub(r"^Why: \S+: [+-]?\d+ vs \S+ [+-]?\d+ \(-?\d+ cp worse\)\. ", "Why: ", n)
            body.append(tidy(n))
        pl = piece_line(r["ply"], r["side"])
        if pl:
            body.append(pl)
        out.append(head + "\n\n" + "\n".join(f"- {b}" for b in body))
    with open(os.path.join(outdir, f"phase_{PHASES.index((title, lo, hi)) + 1}.md"), "w") as fh:
        fh.write(f"## {title}\n\n" + "\n\n".join(out) + "\n")
print("ok")
