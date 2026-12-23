"""Draw a FRESH test sample (audit correction): puzzles never used in test/dev/research, 50 per band, new seed.
usage: python lab/scripts/make_fresh_test.py --csv data/puzzles.csv --out ../benchmarks/puzzles --name test2"""
import argparse
import json
import os
import random
import sys
import csv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402

from cu.engine import EnginePool  # noqa: E402
from lab.groundtruth import MATE_CP, themes  # noqa: E402
from lab.scripts.prepare_puzzles import BANDS, band_of  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="test2")
    ap.add_argument("--seed", type=int, default=20261208)
    ap.add_argument("--nodes", type=int, default=300_000)
    a = ap.parse_args()
    used = set()
    for s in ("test", "dev", "research"):
        used |= {json.loads(l)["id"] for l in open(os.path.join(a.out, f"{s}.jsonl"))}
    rows = [r for r in csv.reader(open(a.csv)) if len(r) >= 4 and r[0] not in used]
    rng = random.Random(a.seed)
    rng.shuffle(rows)
    items, per = [], {}
    for pid, fen, moves, rating in rows:
        b = band_of(int(rating))
        if not b or per.get(b, 0) >= 50:
            continue
        per[b] = per.get(b, 0) + 1
        mv = moves.split()
        bd = chess.Board(fen)
        bd.push(chess.Move.from_uci(mv[0]))
        items.append(dict(set=a.name, id=pid, fen_before=fen, opponent_move=mv[0], fen=bd.fen(), solution=mv[1:],
                          rating=int(rating), band=b))
    for it in items:
        bd = chess.Board(it["fen"])
        for u in it["solution"]:
            bd.push(chess.Move.from_uci(u))
        it["mate"] = bd.is_checkmate()
    need = [it for it in items if not it["mate"]]
    with EnginePool() as pool:
        res = pool.analyse([it["fen"] for it in need], nodes=a.nodes)
    for it, r in zip(need, res):
        it["cp"] = r.best.value if r.best else 0
    for it in items:
        if it["mate"]:
            it["cp"] = MATE_CP
        it["gt_themes"] = themes(it["id"], it["fen_before"], [it["opponent_move"]] + it["solution"], it["cp"])
    with open(os.path.join(a.out, f"{a.name}.jsonl"), "w") as fh:
        for it in items:
            fh.write(json.dumps(it) + "\n")
    print(len(items), per)


if __name__ == "__main__":
    main()
