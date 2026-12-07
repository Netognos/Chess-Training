"""Wall decomposition on dataset positions: how often does the empty square dominate a removal value?"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd  # noqa: E402

from nnue_explain.wall import FSF, piece_values_fsf  # noqa: E402

data, fsf_path, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
cls = pd.read_csv(os.path.join(data, "out", "classification_150000.csv"))
pool = cls[(cls.kind != "simple:in_check") & (cls.score.abs() < 500)].sample(n, random_state=33)
f = FSF(fsf_path)
rows = []
for i, r in enumerate(pool.itertuples(), 1):
    for v in piece_values_fsf(f, r.fen, nodes=150_000):
        rows.append(dict(pos=i, fen=r.fen, **v))
    print(f"{i}/{n}", flush=True)
D = pd.DataFrame(rows)
D.to_csv(os.path.join(data, "out", "wall_dataset.csv"), index=False)
f.close()
