"""Context-dependent 'nominal' values: the typical dynamic value of each piece type
as a function of the material left on the board (a curve over the game).

usage: python scripts/piece_value_curves.py --data DIR --modern PATH [--n 200] [--nodes 60000]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import pandas as pd  # noqa: E402

from nnue_explain.engines import ModernEngine  # noqa: E402
from nnue_explain.piece_value import dynamic_values  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--n", type=int, default=200)
ap.add_argument("--nodes", type=int, default=60_000)
a = ap.parse_args()
eng = ModernEngine(a.modern)
cls = pd.read_csv(os.path.join(a.data, "out", "classification_150000.csv"))
pool = cls[cls.kind != "simple:in_check"].sample(min(a.n, len(cls)), random_state=4)
NPM = {chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
rows = []
for i, r in enumerate(pool.itertuples(), 1):
    b = chess.Board(r.fen)
    npm = sum(NPM.get(p.piece_type, 0) for p in b.piece_map().values())
    vals = dynamic_values(eng, r.fen, nodes=a.nodes)
    root = vals[0]
    for v in vals[1:]:
        rows.append(dict(pos=i, npm=npm, pawns=len(b.pieces(chess.PAWN, True)) + len(b.pieces(chess.PAWN, False)),
                         piece=v["piece"].upper(), side=v["side"], value_cp=v["value_cp"], value_es=v["value_es"],
                         root_cp=root["root_cp"], root_es=root["root_es"]))
    if i % 20 == 0:
        print(f"{i}/{len(pool)}", flush=True)
D = pd.DataFrame(rows)
D.to_csv(os.path.join(a.data, "out", "piece_values_dataset.csv"), index=False)
D["material_left"] = pd.cut(D.npm, [-1, 10, 20, 30, 40, 70], labels=["<=10", "11-20", "21-30", "31-40", "41+"])
und = D[(D.root_cp.abs() < 300)]          # undecided positions: values not squashed by a won game
curve = und.groupby(["piece", "material_left"], observed=True).agg(
    median_cp=("value_cp", "median"), median_es=("value_es", "median"), n=("value_cp", "size")).reset_index()
print(curve.to_string(index=False))
curve.to_csv(os.path.join(a.data, "out", "piece_value_curve.csv"), index=False)
eng.close()
