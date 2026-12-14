"""Recompute plan-kind labels in planset files after a change to the structure matcher (no engine).

usage: python -m chessml.relabel_kinds DATA_DIR
kinds           = union of plan kinds of the side's next three moves (records at ply, ply+2, ply+4 of the same game)
game_move_kinds = plan kinds of the move played (engine.jsonl only)
"""
import json
import os
import sys
from multiprocessing import Pool

import chess

from .planset import plan_kinds


def kinds_of(rec):
    try:
        return sorted(plan_kinds(chess.Board(rec["fen"]), chess.Move.from_uci(rec["move"])))
    except Exception:          # noqa: BLE001
        return []


def relabel(path, workers):
    recs = [json.loads(line) for line in open(path)]
    with Pool(workers) as p:
        own = p.map(kinds_of, recs, chunksize=500)
    idx = {(r["game"], r["ply"]): i for i, r in enumerate(recs)}
    for i, r in enumerate(recs):
        ks = set()
        for d in (0, 2, 4):
            j = idx.get((r["game"], r["ply"] + d))
            if j is not None:
                ks |= set(own[j])
        r["kinds"] = sorted(ks)
        if "game_move_kinds" in r:
            r["game_move_kinds"] = own[i]
    with open(path + ".tmp", "w") as fo:
        for r in recs:
            fo.write(json.dumps(r) + "\n")
    os.replace(path + ".tmp", path)
    print(path, len(recs), flush=True)


if __name__ == "__main__":
    d = sys.argv[1]
    w = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    for f in ("engine.jsonl", "plans.jsonl"):
        relabel(os.path.join(d, f), w)
