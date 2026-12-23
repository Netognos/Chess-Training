"""One command for any game: PGN in, full report out.

  STOCKFISH=/path/to/stockfish python3 scripts/analyse.py game.pgn [--out DIR] [--depth instant|fast|deep|max] [--me NAME]
  cat game.pgn | python3 scripts/analyse.py -

For every game in the file it writes
  NAME.html  the interactive report (opens in any browser, also on a phone, no internet needed)
  NAME.md    the same report as plain text
  NAME.json  the data, for the app and for scripts/rebuild_coach.py
First use: see research/REVIEW_SETUP.md (engine, opening book, human-move model; the last two are optional).
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pgn", help="PGN file, or - to read the game from standard input")
    ap.add_argument("--out", default="reports")
    ap.add_argument("--depth", default="fast", choices=["max", "deep", "fast", "instant"])
    ap.add_argument("--me", default=None, help="your name(s) in the PGN: the board is shown from your side")
    a = ap.parse_args()
    t = time.time()
    src = a.pgn
    if src == "-":
        f = tempfile.NamedTemporaryFile("w", suffix=".pgn", delete=False, encoding="utf-8")
        f.write(sys.stdin.read())
        f.close()
        src = f.name
    if not os.path.exists(src):
        sys.exit(f"no such file: {src}")
    before = {x: os.path.getmtime(os.path.join(a.out, x)) for x in os.listdir(a.out)} if os.path.isdir(a.out) else {}
    cmd = [sys.executable, "-W", "ignore", os.path.join(HERE, "review_game.py"), src, "--out", a.out, "--depth", a.depth, "--html"] + (["--me", a.me] if a.me else [])
    r = subprocess.run(cmd, capture_output=True, text=True)
    new = [x for x in sorted(os.listdir(a.out)) if x.endswith(".json") and x != "index.json"
           and before.get(x) != os.path.getmtime(os.path.join(a.out, x))] if os.path.isdir(a.out) else []
    for x in new:
        j = os.path.join(a.out, x)
        subprocess.run([sys.executable, os.path.join(HERE, "review_text.py"), j, j[:-5] + ".md"], check=True)
        print(j[:-5] + ".html")
    for ln in r.stdout.splitlines():
        if ln.startswith("FAILED"):
            print(ln, file=sys.stderr)
    if any(ln.startswith("FAILED") for ln in r.stdout.splitlines()) and not new:
        sys.exit("the review failed, see above")
    if not new:
        sys.exit((r.stderr.strip().splitlines() or ["no game with moves found in the input"])[-1])
    print(f"{len(new)} game(s) in {time.time() - t:.1f} s")


if __name__ == "__main__":
    main()
