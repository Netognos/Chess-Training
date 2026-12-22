"""Review a game (or every game in a PGN file) for the Chess Coach app.

usage: python research/scripts/review_game.py GAME.pgn [--out reviews/] [--nodes 150000] [--coach middlegame|all|none]
                                              [--side white|black] [--workers N] [--html]

Writes one JSON per game into the output folder (default: reviews/ at the repo root), updates reviews/index.json
(the list the app shows under Analyse -> Coach review), and with --html also a single self-contained .html file per
game that opens in any browser, offline.
"""
import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))

from cu.review import DEFAULT_CACHE, review_pgn  # noqa: E402


def slug(h: dict) -> str:
    s = f"{h.get('Date', '')}_{h.get('White', 'white')}_vs_{h.get('Black', 'black')}"
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s.replace("?", "")).strip("_.")
    return "game" if s in ("", "vs") else s


def standalone(data: dict) -> str:
    bundle = os.path.join(REPO, "review.bundle.js")
    if not os.path.exists(bundle):
        raise SystemExit("review.bundle.js is missing: run `sh tools/build_review.sh` once (needs Node)")
    css = open(os.path.join(REPO, "review.css")).read()
    js = open(bundle).read()
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    title = f"{data['headers'].get('White', '?')} - {data['headers'].get('Black', '?')}"
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} · Coach review</title>
<style>{css}</style></head><body class="review-standalone"><div id="review"></div>
<script id="review-data" type="application/json">{payload}</script>
<script>{js}</script>
<script>ChessCoachReview.mount(document.getElementById("review"), JSON.parse(document.getElementById("review-data").textContent));</script>
</body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pgn")
    ap.add_argument("--out", default=os.path.join(REPO, "reviews"))
    ap.add_argument("--nodes", type=int, default=150_000, help="engine nodes per position (150k ≈ depth 16-18)")
    ap.add_argument("--coach", default="none", choices=["middlegame", "all", "none"],
                    help="where the full coach runs (the engine part runs on every move)")
    ap.add_argument("--side", default=None, help="run the full coach only for this side's moves (faster)")
    ap.add_argument("--workers", type=int, default=None, help="Stockfish processes (default: one per core)")
    ap.add_argument("--cache", default=DEFAULT_CACHE)
    ap.add_argument("--html", action="store_true", help="also write a self-contained .html per game")
    ap.add_argument("--me", default=None, help="your name(s) in the PGN, comma-separated: the board is shown from your side")
    ap.add_argument("--endgame-min-cp", type=int, default=10,
                    help="in the endgame, show a better move only if it is at least this many centipawns better")
    ap.add_argument("--depth", default="deep", choices=["max", "deep", "fast", "instant"], help="deep: one to two minutes per game; fast: about 10 s; instant: about 5 s (2 cores)")
    ap.add_argument("--skip-existing", action="store_true", help="skip games that already have a review")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    t = time.time()
    if a.skip_existing:
        import io
        import chess.pgn
        text, keep = open(a.pgn, encoding="utf-8", errors="replace").read(), []
        f = io.StringIO(text)
        while True:
            g = chess.pgn.read_game(f)
            if g is None:
                break
            if not os.path.exists(os.path.join(a.out, slug(dict(g.headers)) + ".json")):
                keep.append(str(g))
        if not keep:
            print("nothing new to review")
            return
        src = "\n\n".join(keep)
    else:
        src = open(a.pgn, encoding="utf-8", errors="replace").read()
    data = review_pgn(src, nodes=a.nodes, workers=a.workers,
                      cache_path=a.cache, coach=a.coach, side=a.side, depth=a.depth, endgame_min_cp=a.endgame_min_cp, progress=lambda m: print(m, flush=True))
    idx_path = os.path.join(a.out, "index.json")
    idx = json.load(open(idx_path)) if os.path.exists(idx_path) else []
    me = [x.strip().lower() for x in (a.me or "").split(",") if x.strip()]
    for g in data:
        name = slug(g["headers"])
        if me and (g["headers"].get("Black") or "").lower() in me:
            g["orientation"] = "b"
        elif me:
            g["orientation"] = "w"
        path = os.path.join(a.out, name + ".json")
        json.dump(g, open(path, "w"), separators=(",", ":"))
        h = g["headers"]
        entry = dict(file=name + ".json", white=h.get("White"), black=h.get("Black"), date=h.get("Date"),
                     result=h.get("Result"), event=h.get("Event"), moves=len(g["plies"]),
                     accuracy={k: v["accuracy"] for k, v in g["summary"].items()})
        idx = [x for x in idx if x["file"] != entry["file"]] + [entry]
        print(f"wrote {path}  ({g['seconds']} s)")
        if a.html:
            hp = os.path.join(a.out, name + ".html")
            open(hp, "w").write(standalone(g))
            print(f"wrote {hp}")
    idx.sort(key=lambda x: (x.get("date") or ""), reverse=True)
    json.dump(idx, open(idx_path, "w"), indent=1)
    print(f"{len(data)} game(s) in {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
