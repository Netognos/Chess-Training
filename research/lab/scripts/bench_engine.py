"""Benchmark the fast analysis pipeline (Phase 3).

For each node setting: analyse every game in benchmarks/games/*.pgn with a fresh in-memory cache, and
record time, positions/s, CPU utilisation, peak memory (parent + workers + engines), cache effect
(second run of the same games), and accuracy against a reference run with many more nodes on a
subset of games (mean absolute eval error, best-move agreement, move-classification agreement).

usage: python lab/scripts/bench_engine.py --out ../benchmarks/engine_benchmark.json [--nodes 50000,150000,300000,1000000]
       [--ref-nodes 3000000] [--ref-games 3] [--workers 2]
"""
import argparse
import glob
import io
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess.pgn  # noqa: E402
import psutil  # noqa: E402

from cu.engine import EnginePool  # noqa: E402
from lab.gameanalysis import Settings, analyse_game  # noqa: E402


def load_games(folder):
    out = []
    for f in sorted(glob.glob(os.path.join(folder, "*.pgn"))):
        fh = open(f)
        while True:
            pos = fh.tell()
            g = chess.pgn.read_game(fh)
            if g is None:
                break
            end = fh.tell()
            fh.seek(pos)
            txt = fh.read(end - pos)
            fh.seek(end)
            out.append((os.path.basename(f), txt, len(list(g.mainline_moves()))))
    return out


class Sampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.peak = 0
        self.run_flag = True
        self.me = psutil.Process()

    def run(self):
        while self.run_flag:
            try:
                procs = [self.me] + self.me.children(recursive=True)
                self.peak = max(self.peak, sum(p.memory_info().rss for p in procs if p.is_running()))
            except psutil.Error:
                pass
            time.sleep(0.3)


def run_config(games, nodes, workers, two_pass=True):
    sampler = Sampler()
    sampler.start()
    psutil.cpu_percent(None)
    t0 = time.perf_counter()
    res = []
    with EnginePool(workers=workers) as pool:
        s = Settings(nodes=nodes, critical_nodes=max(nodes, 1_000_000), pass2=two_pass)
        for name, txt, n in games:
            r = analyse_game(pool, txt, s)
            res.append(r)
        t1 = time.perf_counter()
        cpu = psutil.cpu_percent(None)
        # second run: everything should come from the cache
        t2 = time.perf_counter()
        for name, txt, n in games:
            analyse_game(pool, txt, s)
        t3 = time.perf_counter()
        stats = dict(pool.stats)
    sampler.run_flag = False
    positions = sum(r["timing"]["positions"] for r in res)
    return res, dict(nodes=nodes, workers=workers, games=len(games), plies=sum(g[2] for g in games),
                     positions=positions, total_s=round(t1 - t0, 1),
                     pass1_s=round(sum(r["timing"]["pass1_s"] for r in res), 1),
                     pass2_s=round(sum(r["timing"]["pass2_s"] for r in res), 1),
                     s_per_game=round((t1 - t0) / len(games), 1),
                     ms_per_position_pass1=round(1000 * sum(r["timing"]["pass1_s"] for r in res) / positions, 1),
                     positions_per_s_pass1=round(positions / max(1e-9, sum(r["timing"]["pass1_s"] for r in res)), 2),
                     searched_first_run=sum(r["timing"]["searched"] for r in res),
                     cpu_util_pct=cpu, peak_rss_mb=round(sampler.peak / 2 ** 20),
                     rerun_s=round(t3 - t2, 2), cache_hits_total=stats["cached"])


def accuracy(res, ref):
    """Compare pass-1 results with the reference on the same games."""
    abs_err, best_same, cls_same, cls_n, n = 0.0, 0, 0, 0, 0
    for r, rf in zip(res, ref):
        for p, q in zip(r["plies"], rf["plies"]):
            a = max(-1000, min(1000, p["eval_white_before"]))
            b = max(-1000, min(1000, q["eval_white_before"]))
            abs_err += abs(a - b)
            best_same += p["best_uci"] == q["best_uci"]
            n += 1
            if p["cls"] or q["cls"]:
                cls_n += 1
                cls_same += p["cls"] == q["cls"]
    return dict(mean_abs_eval_err_cp=round(abs_err / n, 1), best_move_agreement=round(best_same / n, 3),
                classification_agreement=round(cls_same / max(1, cls_n), 3), flagged_plies=cls_n, plies=n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", default=os.path.join(os.path.dirname(__file__), "../../../benchmarks/games"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--nodes", default="50000,150000,300000,1000000")
    ap.add_argument("--ref-nodes", type=int, default=3_000_000)
    ap.add_argument("--ref-games", type=int, default=3)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    a = ap.parse_args()
    games = load_games(a.games)
    print(f"{len(games)} games, {sum(g[2] for g in games)} plies", flush=True)
    sub = sorted(games, key=lambda g: g[2])[:a.ref_games]
    report = {"machine": dict(cpus=os.cpu_count(), ram_gb=round(psutil.virtual_memory().total / 2 ** 30, 1)),
              "configs": [], "reference": None}
    ref_res, ref_info = run_config(sub, a.ref_nodes, a.workers, two_pass=False)
    report["reference"] = ref_info
    print("reference", ref_info, flush=True)
    for nodes in [int(x) for x in a.nodes.split(",")]:
        res, info = run_config(games, nodes, a.workers)
        names = [g[1] for g in games]
        sub_res = [res[names.index(g[1])] for g in sub]
        info["accuracy_vs_reference"] = accuracy(sub_res, ref_res)
        report["configs"].append(info)
        print(info, flush=True)
        json.dump(report, open(a.out, "w"), indent=1)
    # single worker at 300k (scaling)
    res, info = run_config(games[:3], 300_000, 1)
    report["single_worker_300k_first3"] = info
    res2, info2 = run_config(games[:3], 300_000, a.workers)
    report["all_workers_300k_first3"] = info2
    json.dump(report, open(a.out, "w"), indent=1)
    print("done", flush=True)


if __name__ == "__main__":
    main()
