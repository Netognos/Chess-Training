"""Stress test of why_not: on many realistic mistakes, how often does it give a concrete reason,
and are the concrete claims true (checked independently with the engine)?"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import pandas as pd  # noqa: E402

from nnue_explain.coach import why_not  # noqa: E402
from nnue_explain.engines import ModernEngine  # noqa: E402

data, sf_path, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
cls = pd.read_csv(os.path.join(data, "out", "classification_150000.csv"))
pool = cls[(cls.kind != "simple:in_check") & (cls.score.abs() < 300)].sample(frac=1, random_state=77)
if len(sys.argv) > 4:   # re-run on the same mistakes
    prev = pd.read_csv(sys.argv[4])
e = ModernEngine(sf_path)
VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
rows = []
items = ([(r.fen, r.move) for r in prev.itertuples()] if len(sys.argv) > 4 else None)
for r in (pool.itertuples() if items is None else [type("R", (), {"fen": f, "move": mv}) for f, mv in items]):
    b = chess.Board(r.fen)
    if items is None:
        ls = e.search(r.fen, nodes=500_000, multipv=6)
        m = [l for l in ls[1:] if ls[0].score_cp_stm - l.score_cp_stm >= 100]
        if not m:
            continue
        san = b.san(chess.Move.from_uci(m[0].move))
    else:
        san = r.move
    txt = why_not(e, r.fen, san, nodes=800_000)
    cost = int(re.search(r"\((-?\d+) cp worse\)", txt).group(1))
    cats = {
        "hanging": "Mistake: after" in txt, "missed_chance": "Missed chance" in txt,
        "threat_named": "opponent's threat (if we pass)" in txt,
        "threat_share": "Threat check" in txt, "plan_still_works": "plan still works" in txt,
        "liquidation": "liquidates" in txt, "king_centre": "king stays in the centre" in txt,
        "net_material": "Net material" in txt,
    }
    # independent verification of the 'hanging' claim: deeper search after the mistake, does the
    # opponent really end up ahead in material within 6 plies?
    verified = None
    if cats["hanging"]:
        bb = b.copy()
        bb.push_san(san)
        pv = e.search(bb.fen(), nodes=2_000_000)[0].pv
        m0 = sum(VAL[p.piece_type] * (1 if p.color == b.turn else -1) for p in bb.piece_map().values())
        for u in pv[:6]:
            mv = chess.Move.from_uci(u)
            if mv not in bb.legal_moves:
                break
            bb.push(mv)
        m1 = sum(VAL[p.piece_type] * (1 if p.color == b.turn else -1) for p in bb.piece_map().values())
        verified = m1 < m0
    mc_verified = None
    if cats["missed_chance"]:
        best = e.search(r.fen, nodes=2_000_000)[0]
        bb = b.copy()
        m0 = sum(VAL[p.piece_type] * (1 if p.color == b.turn else -1) for p in bb.piece_map().values())
        for u in best.pv[:8]:
            mv = chess.Move.from_uci(u)
            if mv not in bb.legal_moves:
                break
            bb.push(mv)
        m1 = sum(VAL[p.piece_type] * (1 if p.color == b.turn else -1) for p in bb.piece_map().values())
        mc_verified = m1 > m0
    rows.append(dict(fen=r.fen, move=san, cost=cost, concrete=any(cats[k] for k in
                     ("hanging", "missed_chance", "liquidation", "king_centre")) or "plan_still_works" in txt and cats["plan_still_works"],
                     hanging_verified=verified, missed_verified=mc_verified, **cats, text=txt))
    print(len(rows), flush=True)
    if len(rows) >= n:
        break
D = pd.DataFrame(rows)
D.to_csv(os.path.join(data, "out", "why_not_stress%s.csv" % ("_v3" if len(sys.argv) > 4 else "")), index=False)
print("n", len(D), "median cost", D.cost.median())
for c in ["hanging", "missed_chance", "threat_named", "threat_share", "plan_still_works", "liquidation",
          "king_centre", "net_material", "concrete"]:
    print(f"{c:18s} {D[c].mean():.2f}")
h = D[D.hanging]
print("hanging claims verified by deeper search:", round(h.hanging_verified.mean(), 2) if len(h) else None, "n", len(h))
mc = D[D.missed_chance]
print("missed-chance claims verified by deeper search:", round(mc.missed_verified.mean(), 2) if len(mc) else None, "n", len(mc))
e.close()
