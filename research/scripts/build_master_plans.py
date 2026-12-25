"""What masters actually went on to do from a position: both sides, from the games themselves.

usage: python research/scripts/build_master_plans.py OUT.json.gz PGN [PGN ...]

Games with both players rated MIN_ELO or more. Every position after ANCHORS half-moves is remembered twice: exactly, and by its
pawn skeleton with the wings of the two kings (so that a position nobody has had still finds its family). For the positions that
occur often enough, the next WINDOW half-moves of all those games are added up, per side:
    p:e5        a pawn got to e5
    m:Nb1>g3    the knight that stood on b1 ended on g3 (the journey, not the single steps)
    c:O-O-O     castled
    x:B         a bishop of this side left the board
    t:h7        at the end two or more of this side's pieces aimed at the enemy pawn on h7
    f:c         at the end both rooks, or rook and queen, stood on the c-file
    d:b1h7      at the end queen and bishop stood on one diagonal towards the enemy
    s:iso-d     at the end the ENEMY had an isolated (s:dbl-c doubled) pawn there
    z:q z:k z:c moves and pawn advances went mostly to the queenside / kingside / centre
Each feature: in how many games (%) and how the side scored in those games (%).
"""
from __future__ import annotations

import gzip
import json
import multiprocessing as mp
import os
import re
import sys
from collections import Counter, defaultdict

import chess

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cu.plan_keys import exact_key, skeleton_key, features  # noqa: E402

MIN_ELO = 2300
ANCHORS = (10, 12, 14, 16, 18, 20, 22, 24, 28)
WINDOW = 20
MIN_EXACT, MIN_SKEL = 60, 150
TOK = re.compile(r"\{[^}]*\}|\([^()]*\)|\$\d+|\d+\.(?:\.\.)?|1-0|0-1|1/2-1/2|\*")
RES = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}
FREQ = None


def games(path):
    head, body = {}, []
    with open(path, encoding="latin-1") as f:
        for line in f:
            if line.startswith("["):
                if body:
                    yield head, " ".join(body)
                    head, body = {}, []
                k, _, v = line[1:].partition(" ")
                head[k] = v.split('"')[1] if '"' in v else ""
            elif line.strip():
                body.append(line.strip())
    if body:
        yield head, " ".join(body)


def strong(path):
    for h, text in games(path):
        try:
            if min(int(h.get("WhiteElo", 0)), int(h.get("BlackElo", 0))) < MIN_ELO:
                continue
        except ValueError:
            continue
        r = RES.get(h.get("Result"))
        if r is not None and "FEN" not in h:
            yield TOK.sub(" ", text).split()[:ANCHORS[-1] + WINDOW], r


def play(sans, n):
    """The first n half-moves as (boards, moves); stops at anything unreadable."""
    b = chess.Board()
    boards, moves = [b.copy(stack=False)], []
    for s in sans[:n]:
        try:
            m = b.parse_san(s.rstrip("!?"))
        except ValueError:
            break
        b.push(m)
        moves.append(m)
        boards.append(b.copy(stack=False))
    return boards, moves


def count(path):
    exact, skel = Counter(), Counter()
    for sans, _ in strong(path):
        boards, _m = play(sans, ANCHORS[-1])
        for a in ANCHORS:
            if a < len(boards):
                exact[exact_key(boards[a])] += 1
                skel[skeleton_key(boards[a])] += 1
    # a position seen only once in a file cannot matter much: keeps the memory small
    return {k: v for k, v in exact.items() if v > 1}, {k: v for k, v in skel.items() if v > 1}


def add_up(path):
    exact_ok, skel_ok = FREQ
    acc = {}
    for sans, result in strong(path):
        boards, moves = play(sans, ANCHORS[-1] + WINDOW)
        seen = set()
        for a in ANCHORS:
            if a + 8 >= len(boards):
                break
            keys = [k for k, ok in ((exact_key(boards[a]), exact_ok), (skeleton_key(boards[a]), skel_ok)) if k in ok and k not in seen]
            if not keys:
                continue
            seen.update(keys)
            got = features(boards[a:a + WINDOW + 1], moves[a:a + WINDOW])
            for k in keys:
                z = acc.get(k)
                if z is None:
                    z = acc[k] = [0, 0.0, {True: defaultdict(lambda: [0, 0.0]), False: defaultdict(lambda: [0, 0.0])}]
                z[0] += 1
                z[1] += result
                for side, fs in got.items():
                    mine = result if side else 1 - result
                    for f in fs:
                        c = z[2][side][f]
                        c[0] += 1
                        c[1] += mine
    return {k: [z[0], z[1], {s: {f: c for f, c in z[2][s].items() if c[0] >= 3} for s in z[2]}] for k, z in acc.items()}


def main():
    global FREQ
    out, paths = sys.argv[1], sys.argv[2:]
    exact, skel = Counter(), Counter()
    with mp.Pool() as pool:
        for i, (e, s) in enumerate(pool.imap_unordered(count, paths)):
            exact.update(e)
            skel.update(s)
            print("counted", i + 1, "of", len(paths), flush=True)
    FREQ = ({k for k, v in exact.items() if v >= MIN_EXACT}, {k for k, v in skel.items() if v >= MIN_SKEL})
    print("positions kept:", len(FREQ[0]), "exact,", len(FREQ[1]), "skeletons", flush=True)
    del exact, skel
    total = {}
    with mp.Pool() as pool:                    # forked after FREQ is set
        for i, part in enumerate(pool.imap_unordered(add_up, paths)):
            for k, (n, w, sides) in part.items():
                z = total.get(k)
                if z is None:
                    total[k] = [n, w, sides]
                    continue
                z[0] += n
                z[1] += w
                for s, fs in sides.items():
                    for f, c in fs.items():
                        d = z[2][s].setdefault(f, [0, 0.0])
                        d[0] += c[0]
                        d[1] += c[1]
            print("added", i + 1, "of", len(paths), flush=True)
    data = {}
    for k, (n, w, sides) in total.items():
        row = [n, round(100 * w / n)]
        for side in (True, False):
            top = sorted(((f, c) for f, c in sides[side].items() if c[0] >= 0.12 * n), key=lambda x: -x[1][0])[:14]
            row.append([[f, round(100 * c[0] / n), round(100 * c[1] / c[0])] for f, c in top])
        data[k] = row
    with gzip.GzipFile(out, "wb", mtime=0) as fh:
        fh.write(json.dumps(data, separators=(",", ":")).encode())
    print("written", out, len(data), "positions", os.path.getsize(out) // 1000, "kB")


if __name__ == "__main__":
    main()
