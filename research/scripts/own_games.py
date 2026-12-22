"""Real games for tuning and testing, from Lichess exports (PGN). Replaces the simulated club games.

  python3 scripts/own_games.py --pgn DIR --pool tune|test --seed N --per-band 1 --out f.pgn

The pool of a game follows from its id and never changes: 'tune' (80%) may be looked at while building, 'test' (20%)
only for scoring. Standard rated blitz, rapid and classical games of 20+ moves, drawn evenly over the rating bands.
Player names are kept out of the output: a tester must not know whose game it is. The PGN exports stay out of the repo.
"""
import argparse
import collections
import glob
import hashlib
import io
import os
import random
import re

import chess.pgn

FINAL = {"0aetUjSy"}          # the last Kenon3 rapid game: kept out of both pools, only for the final report
HEAD = re.compile(r'\[(\w+) "([^"]*)"\]')


def pool(gid: str) -> str:
    return "test" if int(hashlib.sha256(gid.encode()).hexdigest(), 16) % 5 == 0 else "tune"


def load(folder: str) -> list:
    out, seen = [], set()
    for f in sorted(glob.glob(os.path.join(folder, "*.pgn"))):
        with open(f, encoding="utf-8") as h:
            for g in re.split(r"\n\n(?=\[Event )", h.read()):
                t = dict(HEAD.findall(g.split("\n\n", 1)[0]))
                if t.get("Variant") != "Standard" or t.get("GameId") in seen | FINAL or not t.get("Event", "").startswith("rated"):
                    continue
                m = re.fullmatch(r"(\d+)\+(\d+)", t.get("TimeControl", ""))
                if not m or int(m[1]) + 40 * int(m[2]) < 180:
                    continue
                if not (t.get("WhiteElo", "").isdigit() and t.get("BlackElo", "").isdigit()) or not re.search(r"(?m)(?:^|\s)20\. ", g):
                    continue
                seen.add(t["GameId"])
                out.append((t["GameId"], min(int(t["WhiteElo"]), int(t["BlackElo"])) // 200 * 200, g))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pgn", required=True)
    ap.add_argument("--pool", choices=["tune", "test"], required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--per-band", type=int, default=1)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    games = load(a.pgn)
    print("usable:", {p: dict(sorted(collections.Counter(b for i, b, _ in games if pool(i) == p).items())) for p in ("tune", "test")})
    rng, bands = random.Random(a.seed), collections.defaultdict(list)
    for i, b, g in games:
        if pool(i) == a.pool:
            bands[min(max(b, 1000), 2000)].append((i, g))
    with open(a.out, "w") as f:
        for b in sorted(bands):
            for i, g in rng.sample(bands[b], min(a.per_band, len(bands[b]))):
                x = chess.pgn.read_game(io.StringIO(g))
                x.headers["White"], x.headers["Black"] = f"R{b}{i[:4]}W", f"R{b}{i[:4]}B"
                x.headers["Site"], x.headers["Source"] = "-", "club"
                x.headers.pop("GameId", None)
                for n in x.mainline():
                    c = n.clock()
                    n.comment = ""
                    if c is not None:
                        n.set_clock(c)
                print(x, file=f, end="\n\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
