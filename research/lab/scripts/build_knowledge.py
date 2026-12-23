"""Validate the knowledge base and build knowledge/build/*.json (Phase 2).

Checks (the build fails on any error):
  * JSON schema and references between concepts
  * every example position is legal (FEN or move sequence)
  * endgame claims (win/draw/loss for the side to move): Syzygy tablebase when all pieces are covered by the
    local tables (3-4 pieces here), otherwise Stockfish (claim win: eval >= +250, draw: |eval| <= 120,
    loss: eval <= -250 at --nodes) -> marked "engine_checked"
  * opening examples: the structure detector confirms named structures where one exists
Also attaches up to 3 Lichess puzzles (CC0) as examples to each tactical concept, chosen from the RESEARCH split
whose ground-truth themes contain the concept's lichess_themes (never from the benchmark test split).

usage: python lab/scripts/build_knowledge.py [--nodes 2000000] [--syzygy data/syzygy] [--puzzles ../benchmarks/puzzles]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402
import chess.syzygy  # noqa: E402

from lab.concepts import structure  # noqa: E402
from lab.knowledge import ROOT, KnowledgeBase, moves_to_board  # noqa: E402


def tb_result(tb, b):
    try:
        wdl = tb.probe_wdl(b)
    except (KeyError, chess.syzygy.MissingTableError, IndexError):
        return None
    return "win" if wdl > 0 else "loss" if wdl < 0 else "draw"


def main():
    ap = argparse.ArgumentParser()
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--nodes", type=int, default=2_000_000)
    ap.add_argument("--syzygy", default=os.path.join(here, "data", "syzygy"))
    ap.add_argument("--puzzles", default=os.path.join(here, "..", "benchmarks", "puzzles"))
    ap.add_argument("--no-engine", action="store_true")
    a = ap.parse_args()
    kb = KnowledgeBase.load()
    errors = kb.validate()
    tb = chess.syzygy.open_tablebase(a.syzygy) if os.path.isdir(a.syzygy) else None
    pool = None
    if not a.no_engine:
        from cu.engine import EnginePool
        pool = EnginePool(workers=2)
    checks = []
    for cid, c in kb.concepts.items():
        for ex in c.get("examples") or []:
            b = chess.Board(ex["fen"]) if "fen" in ex else moves_to_board(ex["moves"])
            ex["fen_resolved"] = b.fen()
            rec = dict(concept=cid, fen=b.fen(), claim=ex.get("claim"), method=None, ok=None)
            if ex.get("claim"):
                r = tb_result(tb, b) if tb and len(b.piece_map()) <= 5 else None
                if r is not None:
                    rec.update(method="syzygy", result=r, ok=(r == ex["claim"]))
                elif pool is not None:
                    res = pool.analyse([b.fen()], nodes=a.nodes)[0]
                    v = res.best.value if res.best else 0
                    ok = (v >= 250) if ex["claim"] == "win" else (v <= -250) if ex["claim"] == "loss" else (abs(v) <= 120)
                    rec.update(method="engine_checked", eval_cp=v, ok=ok)
                else:
                    rec.update(method="unchecked")
                if rec["ok"] is False:
                    errors.append(f"{cid}: claim {ex['claim']} not confirmed ({rec})")
            if c["category"] == "opening" and (c.get("detector") or "").startswith("structure_"):
                name = c["detector"].split("_", 1)[1]
                named = structure(b)["named"]
                ok = any(n.startswith(name) for n in named)
                rec.update(method=(rec["method"] or "") + "+structure", structure=named, ok=ok if rec["ok"] is None else rec["ok"] and ok)
                if not ok:
                    errors.append(f"{cid}: structure {name} not found in example")
            ex["verification"] = {k: v for k, v in rec.items() if k not in ("concept", "fen")}
            checks.append(rec)
    if pool:
        pool.close()
    # attach puzzle examples (research split only)
    attached = 0
    rpath = os.path.join(a.puzzles, "research.jsonl")
    if os.path.exists(rpath):
        P = [json.loads(l) for l in open(rpath)]
        for c in kb.concepts.values():
            th = set(c.get("lichess_themes") or [])
            if not th:
                continue
            hits = [p for p in P if th & set(p["gt_themes"])]
            hits.sort(key=lambda p: p["rating"])
            pick = hits[:: max(1, len(hits) // 3)][:3] if hits else []
            c["puzzle_examples"] = [dict(id=p["id"], fen=p["fen"], solution=p["solution"], rating=p["rating"],
                                         themes=p["gt_themes"], source="Lichess puzzle database (CC0), lichess.org/training/" + p["id"])
                                    for p in pick]
            attached += len(pick)
    out = os.path.join(ROOT, "build")
    os.makedirs(out, exist_ok=True)
    concepts = [{k: v for k, v in c.items() if not k.startswith("_")} for c in kb.concepts.values()]
    json.dump(concepts, open(os.path.join(out, "concepts.json"), "w"), indent=1)
    stats = dict(concepts=len(concepts), by_category={}, examples_checked=len(checks),
                 syzygy=sum(1 for r in checks if r["method"] == "syzygy"),
                 engine_checked=sum(1 for r in checks if (r["method"] or "").startswith("engine")),
                 structure_checked=sum(1 for r in checks if "structure" in (r["method"] or "")),
                 puzzle_examples=attached, openings_lines=len(kb.openings_tsv), opening_profiles=len(kb.profiles),
                 relations=sum(len(c.get("related", [])) + len(c.get("leads_to", [])) for c in concepts),
                 errors=errors)
    for c in concepts:
        stats["by_category"][c["category"]] = stats["by_category"].get(c["category"], 0) + 1
    json.dump(stats, open(os.path.join(out, "stats.json"), "w"), indent=1)
    json.dump(checks, open(os.path.join(out, "verification.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in stats.items() if k != "errors"}, indent=1))
    if errors:
        print("ERRORS:\n" + "\n".join(errors))
        sys.exit(1)


if __name__ == "__main__":
    main()
