"""Removal vs wall value per piece (Fairy-Stockfish), plus agreement with SF17 removal values."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402

from nnue_explain.engines import ModernEngine  # noqa: E402
from nnue_explain.piece_value import dynamic_values  # noqa: E402
from nnue_explain.wall import FSF, piece_values_fsf  # noqa: E402

POS = {"P1": "6r1/4bk2/r3ppp1/1p2B2p/1P3P1P/p1PB2P1/P4K2/4R3 w - - 2 42",
       "P2": "4k2N/4b1p1/1pn1pn1p/2pp1q2/2P2P2/P2PB2P/1P4P1/R2Q1RK1 w - - 3 20",
       "P3": "2kr1b1r/1p3pp1/p1n5/5p1p/P1Nq4/6P1/1PPBQ2P/R3K2R w KQ - 0 18"}
fsf = FSF(sys.argv[1])
sf = ModernEngine(sys.argv[2])
rows = []
for name, fen in POS.items():
    fv = piece_values_fsf(fsf, fen, nodes=400_000)
    sv = {d["square"]: d["value_cp"] for d in dynamic_values(sf, fen, nodes=400_000)[1:]}
    for r in fv:
        rows.append(dict(pos=name, **r, sf17_removal=sv.get(r["square"])))
    print(name, "done", flush=True)
D = pd.DataFrame(rows)
D.to_csv(sys.argv[3], index=False)
ok = D.dropna()
print("agreement SF17 vs FSF removal values: spearman %.2f (n=%d)" % (spearmanr(ok.sf17_removal, ok.removal).statistic, len(ok)))
fsf.close()
sf.close()
