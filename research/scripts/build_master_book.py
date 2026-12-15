"""Build the master opening book used by the coach review to recognise theory.

usage: python research/scripts/build_master_book.py OUT.bin PGN [PGN ...]

Reads master games (e.g. KingBase 2017, players rated 2000+; only games with both players >= --min-elo count) and
writes a Polyglot book (the standard 16-byte format, readable with chess.polyglot): one entry per (position, move)
within the first --plies plies played at least --min-games times. weight = number of games (capped at 65535);
learn = (wins of the side to move << 16) | draws, both capped at 65535.
"""
import argparse
import collections
import multiprocessing as mp
import re
import struct

import chess
import chess.polyglot

TOK = re.compile(r"\{[^}]*\}|\([^()]*\)|\$\d+|\d+\.(?:\.\.)?|1-0|0-1|1/2-1/2|\*")
ARGS = None


def games(path):
    head, moves = {}, []
    with open(path, encoding="latin-1") as f:
        for line in f:
            line = line.strip()
            if line.startswith("["):
                if moves:
                    yield head, " ".join(moves)
                    head, moves = {}, []
                m = re.match(r'\[(\w+) "(.*)"\]', line)
                if m:
                    head[m.group(1)] = m.group(2)
            elif line:
                moves.append(line)
    if moves:
        yield head, " ".join(moves)


def count(path):
    c = collections.Counter()
    res = {"1-0": 0, "0-1": 1, "1/2-1/2": 2}
    for h, mt in games(path):
        r = res.get(h.get("Result"))
        if r is None or h.get("SetUp") == "1":
            continue
        try:
            if min(int(h.get("WhiteElo") or 0), int(h.get("BlackElo") or 0)) < ARGS.min_elo:
                continue
        except ValueError:
            continue
        b = chess.Board()
        for i, tok in enumerate(TOK.sub(" ", mt).split()):
            if i >= ARGS.plies:
                break
            try:
                m = b.parse_san(tok)
            except ValueError:
                break
            key = chess.polyglot.zobrist_hash(b)
            # outcome from the side to move: 0 win, 1 loss, 2 draw
            o = 2 if r == 2 else (0 if (r == 0) == (b.turn == chess.WHITE) else 1)
            c[(key, m.from_square, m.to_square, m.promotion or 0, o)] += 1
            b.push(m)
    # keep what this file has at least twice (KingBase files are split by ECO, so a line rarely spreads over files)
    agg = collections.defaultdict(lambda: [0, 0, 0])
    for (key, fr, to, pr, o), n in c.items():
        agg[(key, fr, to, pr)][o] += n
    return {k: v for k, v in agg.items() if sum(v) >= 2}


def init(a):
    global ARGS
    ARGS = a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("pgn", nargs="+")
    ap.add_argument("--plies", type=int, default=30)
    ap.add_argument("--min-games", type=int, default=3)
    ap.add_argument("--min-elo", type=int, default=2200)
    ap.add_argument("--workers", type=int, default=None)
    a = ap.parse_args()
    tot = collections.defaultdict(lambda: [0, 0, 0])
    with mp.Pool(a.workers, initializer=init, initargs=(a,)) as pool:
        for k, c in enumerate(pool.imap_unordered(count, a.pgn)):
            for k_, v in c.items():
                t = tot[k_]
                t[0] += v[0]
                t[1] += v[1]
                t[2] += v[2]
            print(f"{k + 1}/{len(a.pgn)} files, {len(tot)} entries", flush=True)
    rows = []
    for (key, fr, to, pr), (w, l, d) in tot.items():
        n = w + l + d
        if n < a.min_games:
            continue
        # polyglot move: to(6) from(6) promo(3); castling as king-takes-rook
        if pr:
            pr = {chess.KNIGHT: 1, chess.BISHOP: 2, chess.ROOK: 3, chess.QUEEN: 4}[pr]
        if n > 65535:                                 # scale down so the score stays right
            w, d, n = round(w * 65535 / n), round(d * 65535 / n), 65535
        rows.append((key, (pr << 12) | (fr << 6) | to, n, (w << 16) | d))
    rows.sort()
    with open(a.out, "wb") as f:
        for key, mv, wt, learn in rows:
            f.write(struct.pack(">QHHI", key, mv, wt, learn))
    print(f"wrote {len(rows)} entries to {a.out}")


if __name__ == "__main__":
    main()
