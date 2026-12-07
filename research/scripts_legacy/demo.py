"""End-to-end smoke test of the whole pipeline.

usage: python scripts/demo.py --modern PATH --classical PATH [--pgn FILE] [--games 120]
Without --pgn it generates self-play games (for testing only; use Lichess/TWIC PGNs for research).
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402

from nnue_explain import analysis as A  # noqa: E402
from nnue_explain.dataset import extract_all, ingest_pgn, selfplay_pgn  # noqa: E402
from nnue_explain.db import Store  # noqa: E402
from nnue_explain.engines import ClassicalEngine, ModernEngine  # noqa: E402
from nnue_explain.explain import evidence_packet, llm_messages, template_explanation  # noqa: E402
from nnue_explain.features import compute_features  # noqa: E402
from nnue_explain.variation import VariationAnalyzer  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--modern", required=True)
ap.add_argument("--classical", required=True)
ap.add_argument("--pgn")
ap.add_argument("--games", type=int, default=120)
ap.add_argument("--data", default="data")
ap.add_argument("--fen", default="r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N2N2/PP2BPPP/R2QKB1R w KQ - 0 8")
a = ap.parse_args()

t0 = time.time()
store = Store(a.data)
modern, classical = ModernEngine(a.modern), ClassicalEngine(a.classical)
mrun = store.register_run("modern", modern.version, a.modern,
                          "nn-1c0000000000.nnue+nn-37f18f62d772.nnue", modern.opts)
crun = store.register_run("classical", classical.version, a.classical, "none (Use NNUE=false)",
                          {"Use NNUE": False})

# 1. data -------------------------------------------------------------------
if a.pgn:
    n = ingest_pgn(store, open(a.pgn, encoding="utf-8", errors="replace"), source=os.path.basename(a.pgn))
else:
    n = ingest_pgn(store, selfplay_pgn(modern, a.games), source="selfplay", per_game=8)
print(f"[data] {n} positions ingested  ({time.time()-t0:.0f}s)", flush=True)
n = extract_all(store, modern, classical, mrun, crun)
print(f"[extract] {n} positions extracted ({time.time()-t0:.0f}s)", flush=True)

# 2. analysis ---------------------------------------------------------------
df = A.load_table(store, mrun, crun)
print("[data] splits:", df.split.value_counts().to_dict(),
      " buckets:", df.nnue_bucket.value_counts().sort_index().to_dict())
d, X = A.activations_for(store, mrun, "l1", df)
res = A.pca_with_stability(X, d["game_id"].to_numpy(), n=10)
print("[pca] explained var:", np.round(res.explained, 3).tolist())
print("[pca] split-half stability:", np.round(res.stability, 2).tolist())
concepts = ["material_diff", "mobility_total_diff", "king_zone_attack_weight_diff", "space_diff",
            "passed_pawns_diff", "isolated_pawns_diff", "cls_king_safety", "cls_mobility", "cls_pawns",
            "cls_threats"]
concepts = [c for c in concepts if c in d.columns]
tab = A.component_concept_table(res.pca.transform(X), d, concepts)
print("[pca] strongest component-concept links (partial r controls material/piece count):")
print(tab.head(10).round(3).to_string(index=False))

registry, probes = {}, []
for c in concepts:
    p = A.train_probe(X, d, c, "l1")
    cid = A.register_concept(store, p, "classical" if c.startswith("cls_") else "feature")
    st = store.con.execute("SELECT status FROM concepts WHERE concept_id=?", (cid,)).fetchone()[0]
    m = p.metrics
    print(f"[probe] {c:30s} R2_test={m['r2_test']:+.2f} CI=[{m['ci95'][0]:+.2f},{m['ci95'][1]:+.2f}] "
          f"controls={m['r2_controls']:+.2f} incr={m['r2_increment']:+.2f} "
          f"shuffled={m['r2_shuffled']:+.2f} -> {st}", flush=True)
    registry[c] = st
    if st in ("verified", "probable"):
        probes.append(p)

mob = next((p for p in probes if p.concept == "mobility_total_diff"), None)
if mob:
    fens = [store.con.execute("SELECT fen FROM positions WHERE pos_id=?", (int(i),)).fetchone()[0]
            for i in d[d.split == "test"].index[:15]]
    agr = A.counterfactual_agreement(mob, modern, fens,
                                     lambda b: compute_features(b)["mobility_total_diff"], "l1")
    print(f"[counterfactual] mobility probe sign agreement on piece removals: {agr:.2f}")

cc = A.cca_classical_vs_neural(X, d, n_pcs=30, n_comp=4)
print("[cca] test canonical correlations:", np.round(cc["test_canonical_corr"], 2).tolist())

# 3. variation analysis -----------------------------------------------------
scale = {("feat:" + k[:-5]): float(d[k].std()) for k in d.columns if k.endswith("_diff")}
scale.update({("cls:" + k[4:]): float(d[k].std()) for k in d.columns if k.startswith("cls_")})
scale.update({("nn:" + p.concept): float(d[p.concept].std()) for p in probes})
va = VariationAnalyzer(modern, classical, probes=probes, nodes=300_000, concept_scale=scale)
r = va.analyse(a.fen, multipv=3)
pk = evidence_packet(r, registry)
os.makedirs(os.path.join(a.data, "out"), exist_ok=True)
with open(os.path.join(a.data, "out", "evidence_packet.json"), "w") as fh:
    json.dump(pk, fh, indent=1)
with open(os.path.join(a.data, "out", "llm_messages.json"), "w") as fh:
    json.dump(llm_messages(pk), fh, indent=1)
print("[variation] verdicts:", [(v["san"], v["score_cp"], v["tags"]) for v in r["verdicts"]])
print("[explain]", template_explanation(pk))
print(f"done in {time.time()-t0:.0f}s")
modern.close()
classical.close()
