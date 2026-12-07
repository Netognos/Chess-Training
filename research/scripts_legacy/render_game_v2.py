"""Render v2 annotations into markdown per game phase (opening moves compact)."""
import json
import os
import re
import sys

rows = [json.loads(l) for l in open(sys.argv[1])]
outdir = sys.argv[2]
os.makedirs(outdir, exist_ok=True)
PHASES = [("Opening (moves 1–13)", 0, 26), ("Middlegame (moves 14–27)", 26, 54),
          ("The turning point (moves 28–32)", 54, 64), ("Endgame and mating net (moves 33–48)", 64, 999)]
MARK = {"blunder": "??", "mistake": "?", "inaccuracy": "?!", "only move (found it)": "!"}
for i, (title, lo, hi) in enumerate(PHASES, 1):
    out = []
    for r in rows:
        if not (lo <= r["ply"] < hi):
            continue
        num = f"{r['num']}." if r["side"] == "White" else f"{r['num']}..."
        notes = []
        for n in r["notes"]:
            if not r["opening"]:
                n = re.sub(r"moves the same piece again: loses a tempo in development \(unless forced\)[;.]? ?", "", n)
                n = n.replace("The move: .", "").replace("The move: ;", "The move:")
            if r["move"].startswith("K"):
                n = re.sub(r"now blocks the rook[^;.]*[;.] ?", "", n)
            n = re.sub(r";\s*\.$", ".", n)
            n = re.sub(r":\s*\.$", ".", n)
            if n.strip() in ("", "The move:", "The move: ."):
                continue
            notes.append(n.strip())
        head = f"**{num} {r['move']}{MARK.get(r['verdict'], '')}** ({r['verdict']}; {r['head']})"
        if r["opening"] and r["loss"] < 80 and len(" ".join(notes)) < 260:
            out.append(head + " " + " ".join(notes))
        else:
            out.append(head + "\n\n" + "\n".join(f"- {n}" for n in notes))
    with open(os.path.join(outdir, f"{os.environ.get('PREFIX', 'v2')}_phase_{i}.md"), "w") as fh:
        fh.write(f"## {title}\n\n" + "\n\n".join(out) + "\n")
print("ok")
