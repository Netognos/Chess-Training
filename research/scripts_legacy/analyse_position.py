"""Analyse one position with the concepts registered in the database.

usage: python scripts/analyse_position.py --data DIR --modern PATH --classical PATH --fen "<FEN>"
Writes DIR/out/<name>_packet.json and _llm.json; prints the deterministic explanation.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nnue_explain import analysis as A  # noqa: E402
from nnue_explain.db import Store  # noqa: E402
from nnue_explain.engines import ClassicalEngine, ModernEngine  # noqa: E402
from nnue_explain.explain import evidence_packet, llm_messages, template_explanation  # noqa: E402
from nnue_explain.variation import VariationAnalyzer, load_threat_calibration  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
ap.add_argument("--modern", required=True)
ap.add_argument("--classical", required=True)
ap.add_argument("--fen", required=True)
ap.add_argument("--name", default="position")
ap.add_argument("--nodes", type=int, default=400_000)
a = ap.parse_args()
T0 = time.time()

store = Store(a.data)
mrun = store.con.execute("SELECT max(run_id) FROM engine_runs WHERE role='modern'").fetchone()[0]
crun = store.con.execute("SELECT max(run_id) FROM engine_runs WHERE role='classical'").fetchone()[0]

# latest registration per concept; use only probable/verified ones for explanations
registry, probes = {}, []
for name, path, status in store.con.execute(
        "SELECT name, direction, status FROM concepts WHERE concept_id IN "
        "(SELECT max(concept_id) FROM concepts GROUP BY name)"):
    registry[name] = status
    if status in ("verified", "probable"):
        probes.append(A.Probe.load(path))

df = A.load_table(store, mrun, crun)
scale = {("feat:" + k[:-5]): float(df[k].std()) for k in df.columns if k.endswith("_diff")}
scale.update({("cls:" + k[4:]): float(df[k].std()) for k in df.columns if k.startswith("cls_")})
scale.update({("nn:" + p.concept): float(df[p.concept].std()) for p in probes if p.concept in df})

modern, classical = ModernEngine(a.modern), ClassicalEngine(a.classical)
cal_path = os.path.join(a.data, "out", "threat_calibration.json")
cal = load_threat_calibration(cal_path) if os.path.exists(cal_path) else None
va = VariationAnalyzer(modern, classical, probes=probes, nodes=a.nodes, concept_scale=scale,
                       threat_calibration=cal)
r = va.analyse(a.fen, multipv=3)
pk = evidence_packet(r, registry)
os.makedirs(os.path.join(a.data, "out"), exist_ok=True)
with open(os.path.join(a.data, "out", f"{a.name}_packet.json"), "w") as fh:
    json.dump(pk, fh, indent=1)
with open(os.path.join(a.data, "out", f"{a.name}_llm.json"), "w") as fh:
    json.dump(llm_messages(pk), fh, indent=1)
for v in r["verdicts"]:
    print(f"#{v['rank']} {v['san']:6s} {v['score_cp']:+6d}  {v['tags']}  {json.dumps(v['evidence'])[:160]}")
print(template_explanation(pk))
print("time:", round(time.time() - T0, 1), "s")
modern.close()
classical.close()
