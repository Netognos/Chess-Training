"""Is the piece-square map right? Measures it against a much deeper search, on positions of finished reviews.

  STOCKFISH=... python3 scripts/map_check.py [--positions 14] [--nodes 60000] review.json ...

1. typical worth of each kind of piece in the engine's units (TYPICAL in cu/square_map.py comes from here);
2. for pieces drawn at random: does the order of the squares agree, are squares called good really good and bad ones bad?
"""
import argparse
import json
import os
import random
import statistics as S
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cu import square_map as SM    # noqa: E402
from cu.engine import EnginePool    # noqa: E402


def ranks(x):
    r = [0] * len(x)
    for k, i in enumerate(sorted(range(len(x)), key=lambda i: x[i])):
        r[i] = k
    return r


def corr(a, b):
    ma, mb = S.mean(a), S.mean(b)
    d = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / d if d else 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reviews", nargs="+")
    ap.add_argument("--positions", type=int, default=14)
    ap.add_argument("--nodes", type=int, default=60_000)
    a = ap.parse_args()
    rng, pos = random.Random(5), []
    for f in sorted(a.reviews):
        g = json.load(open(f))
        if isinstance(g, dict):
            pos += [chess.Board(q["fen"]) for q in g["plies"][12:-4:5] if abs(q["eval"].get("cp") if q["eval"].get("cp") is not None else 999) < 250 and "x" not in q["san"] and "+" not in q["san"]]
    rng.shuffle(pos)
    with EnginePool() as pool:
        raw = {}
        for b in pos[:250]:
            for s, v in SM.raw_values(pool.quick, b)[0].items():
                raw.setdefault(chess.piece_name(b.piece_type_at(s)), []).append(v)
        print(f"typical worth, {len(pos[:250])} positions: " + ", ".join(f"{k} {S.median(v):.1f} (middle half {sorted(v)[len(v) // 4]:.1f} to {sorted(v)[3 * len(v) // 4]:.1f})" for k, v in raw.items()))
        items = [(b, s) for b in pos[:a.positions] for s in SM.pieces(b, king=False) if b.color_at(s) != b.turn]
        rng.shuffle(items)
        items = items[:60]
        quick = SM.maps(pool, [b for b, _ in items], [{s} for _, s in items])
        rows = []
        for (b, s), mp in zip(items, quick):
            g = {t: x for t in chess.SQUARES if t != s and (x := SM.gain(mp, s, t)) is not None}
            if len(g) > 4:
                rows.append((b, s, g))
        deep = SM.verify(pool, [(b, s, list(g)) for b, s, g in rows], a.nodes)
    sp, good, bad, top = [], [0, 0], [0, 0], []
    for (b, s, g), d in zip(rows, deep):
        ks = [t for t in g if t in d]
        sp.append(corr(ranks([g[t] for t in ks]), ranks([d[t] for t in ks])))
        top.append(max(d[t] for t in ks) - d[max(ks, key=lambda t: g[t])])
        for t in ks:
            if g[t] >= 0.2:
                good[1] += 1
                good[0] += d[t] >= 15
            if g[t] <= -0.3:
                bad[1] += 1
                bad[0] += d[t] <= -20
    print(f"{len(rows)} pieces, {sum(len(g) for _, _, g in rows)} squares, against {a.nodes} nodes: rank correlation {S.median(sp):.2f} (worst quarter {sorted(sp)[len(sp) // 4]:.2f}); "
          f"called good and really good {good[0]}/{good[1]}, called bad and really bad {bad[0]}/{bad[1]}; its best square is {S.median(top):.0f} centipawns (mean {S.mean(top):.0f}) below the true best")


if __name__ == "__main__":
    main()
