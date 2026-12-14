"""Self-improvement loop for the game analysis (coach), without new data and without tuning on the final test.

usage:
  python scripts/selfimprove.py sample                      # positions from games the learned model never saw
  python scripts/selfimprove.py collect SPLIT [N]           # dossiers (base + deep engine facts), resumable
  python scripts/selfimprove.py score SPLIT [CFG.json]      # claims from base numbers checked against deep numbers
  python scripts/selfimprove.py tune                        # grid search on A, accepted only if B agrees
  python scripts/selfimprove.py render SPLIT K OUT.md [CFG] # reports for the reviewer swarm
  python scripts/selfimprove.py round NAME [CFG.json]       # score A and B with a configuration, append to registry
  python scripts/selfimprove.py final CFG0.json CFG1.json   # the holdout, once: starting vs final configuration

Splits (by game, from the planset 'test' games only, so the plan network has seen none of them):
  A  tuning,  B  confirmation,  H  holdout: scored once at the end for the starting and the final configuration.
The referee (decide.REFEREE) is fixed before tuning and never changed.
"""
import hashlib
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402

from cu import decide  # noqa: E402

DIR = "/home/claude/selfimprove"
PLANS = "/home/claude/planset/plans.jsonl"
os.makedirs(DIR, exist_ok=True)


def subset(game: str) -> str:
    h = int(hashlib.md5(("selfimprove|" + game).encode()).hexdigest(), 16) % 100
    return "A" if h < 40 else ("B" if h < 70 else "H")


def sample(per_game=2, seed=7):
    rng = random.Random(seed)
    games = {}
    for line in open(PLANS):
        r = json.loads(line)
        if r["split"] != "test":
            continue
        games.setdefault(r["game"], []).append(r)
    out = {"A": [], "B": [], "H": []}
    for g, recs in sorted(games.items()):
        recs.sort(key=lambda r: r["ply"])
        byply = {r["ply"]: r for r in recs}
        cand = [r for r in recs if r["ply"] + 6 in byply]
        for r in rng.sample(cand, min(per_game, len(cand))):
            nxt = [byply[r["ply"] + k]["move"] for k in range(1, 7) if r["ply"] + k in byply]
            out[subset(g)].append(dict(game=g, ply=r["ply"], fen=r["fen"], move=r["move"], next=nxt))
    for k, v in out.items():
        rng.shuffle(v)
        json.dump(v, open(f"{DIR}/positions_{k}.json", "w"))
        print(k, len(v), "positions from", len({x["game"] for x in v}), "games")


def collect(split, n):
    from cu.dossier import collect as coll
    from cu.engine import EnginePool
    pos = json.load(open(f"{DIR}/positions_{split}.json"))[:n]
    path = f"{DIR}/dossiers_{split}.jsonl"
    done = {json.loads(line)["fen"] for line in open(path)} if os.path.exists(path) else set()
    with EnginePool(workers=2, cache_path=f"/tmp/selfimprove_{split}.sqlite") as pool, open(path, "a") as fo:
        for i, p in enumerate(pos):
            if p["fen"] in done:
                continue
            d = coll(pool, chess.Board(p["fen"]), p["move"], p["next"])
            d.update(game=p["game"], ply=p["ply"])
            fo.write(json.dumps(d) + "\n")
            fo.flush()
            print(split, i, p["game"][:40], p["ply"], flush=True)


def load(split):
    ds = [json.loads(line) for line in open(f"{DIR}/dossiers_{split}.jsonl")]
    cache = f"{DIR}/ml2_{split}.json"
    ml = json.load(open(cache)) if os.path.exists(cache) else {}
    miss = [d for d in ds if d["fen"] not in ml]
    if miss:
        from cu.coach import model_view
        for d in miss:
            mv = model_view(chess.Board(d["fen"]))
            ml[d["fen"]] = [mv["p_tactic"], mv["all_kinds"]] if mv else [None, []]
        json.dump(ml, open(cache, "w"))
    for d in ds:
        d["ml_p_tactic"], d["ml_kinds"] = ml.get(d["fen"], [None, []])
    # the game continuation (next 20 plies) for the long-term checks
    need = {d["game"] for d in ds}
    games = {}
    for line in open(PLANS):
        r = json.loads(line)
        if r["game"] in need:
            games.setdefault(r["game"], {})[r["ply"]] = (r["fen"], r["move"])
    for d in ds:
        g = games.get(d["game"], {})
        d["game_cont"] = [g[p] for p in range(d["ply"], d["ply"] + 20) if p in g]
    return ds


def evaluate(ds, cfg, types=None):
    """types: only these claim types (prefix match) are verified; the expensive long-term checks are skipped
    when no long-term type is asked for."""
    ver = []
    want_setup = types is None or any(t.startswith("setup_step") for t in types)
    want_plan = types is None or any(t.startswith("the_plan") for t in types)
    for d in ds:
        cl = decide.claims(d, cfg)
        if types is not None:
            base = {t.split(":")[0] for t in types}
            cl = [x for x in cl if x["type"] in base or (x["type"] == "the_plan" and want_plan)]
        v = decide.verify(cl, d)
        if want_setup:
            v += decide.verify_setup(d, decide.claims(d, cfg), cfg)
        ver.append(v)
    return decide.score(ver, len(ds))


def objective(sc, ref_cov):
    """Mean error over claim types, with a penalty when coverage falls below 70 % of the starting coverage."""
    errs, pen = [], 0.0
    for k, a in sc.items():
        if a["error"] is None:
            continue
        errs.append(a["error"])
        rc = ref_cov.get(k)
        if rc and a["coverage"] < 0.7 * rc:
            pen += (0.7 * rc - a["coverage"]) / rc
    return (sum(errs) / len(errs) if errs else 1.0) + pen


GROUPS = {   # parameter -> the claim types it affects, and the values tried
    "tactic": (dict(tactic_gap=[6, 8, 10, 12, 15], tactic_plies=[2, 4], tactic_abstain_ml=[1.01, 0.9, 0.7],
                    tactic_grey=[None, 5]), ("tactic:True", "tactic:False")),
    "plans": (dict(ready_loss=[1, 1.5, 2, 3], premature_loss=[6, 8, 10, 12, 15]), ("plan_ready", "plan_premature", "opp_ready")),
    "hands": (dict(hands_over_loss=[8, 10, 12, 15, 20], hands_over_gap=[3, 5, 8, 12]), ("hands_over:True", "hands_over:False")),
    "threat": (dict(threat_gain=[8, 10, 15, 20, 30]), ("threat",)),
    "trade": (dict(trade_noise=[0.3, 0.5, 0.8, 1.2, 2.0]), ("trade",)),
    "plan_pick": ([dict(plan_pick=p) for p in ("first_ready", "best_value", "named_first", "ml_top")]
                  + [dict(plan_pick=p, plan_pv_lines=l, plan_pv_moves=m) for p in ("pv_line", "pv_consensus")
                     for l in (1, 3, 5) for m in (2, 3, 4)]
                  + [dict(plan_pick="hybrid", plan_pv_lines=l, plan_pv_moves=m, plan_ml_weight=w)
                     for l in (3, 5) for m in (3, 4) for w in (0.1, 0.3, 0.6, 1.0)], ("the_plan",)),
    "setup": (dict(setup_rank=["knowledge", "engine"], setup_min=[0, 1, 2]), ("setup_step:setup", "setup_step:break")),   # judged by the game continuation only
}


def grid(space):
    import itertools
    if isinstance(space, list):
        yield from space
        return
    keys = list(space)
    for vals in itertools.product(*[space[k] for k in keys]):
        yield dict(zip(keys, vals))


def tune(base_cfg=None, min_cov=0.7):
    A, B = load("A"), load("B")
    cfg = dict(decide.DEFAULT, **(base_cfg or {}))
    log = []
    for name, (space, types) in GROUPS.items():
        s0A, s0B = evaluate(A, cfg, types), evaluate(B, cfg, types)
        def err(sc):
            e = [sc[k]["error"] for k in types if k in sc and sc[k]["error"] is not None]
            return sum(e) / len(e) if e else None

        def cov(sc):
            return sum(sc[k]["coverage"] for k in types if k in sc)
        best, bestA = None, err(s0A)
        covA0 = cov(s0A)
        for g in grid(space):
            c = dict(cfg, **g)
            sA = evaluate(A, c, types)
            eA = err(sA)
            if eA is None or cov(sA) < min_cov * covA0:
                continue
            if bestA is None or eA < bestA - 0.005:
                best, bestA = g, eA
        if best:
            c = dict(cfg, **best)
            sB = evaluate(B, c, types)
            ok = err(sB) is not None and err(s0B) is not None and err(sB) <= err(s0B) and cov(sB) >= min_cov * cov(s0B)
            log.append(dict(group=name, change=best, A_before=err(s0A), A_after=bestA, B_before=err(s0B),
                            B_after=err(sB), coverage_A=(cov(s0A), cov(evaluate(A, c, types))),
                            coverage_B=(cov(s0B), cov(sB)), accepted=ok))
            print(log[-1], flush=True)
            if ok:
                cfg = c
        else:
            log.append(dict(group=name, change=None, A_before=err(s0A), B_before=err(s0B), accepted=False))
            print(log[-1], flush=True)
    return cfg, log


def render_sample(split, k, out, cfg=None, seed=0):
    ds = load(split)
    rng = random.Random(seed)
    pick = rng.sample(ds, min(k, len(ds)))
    lines = []
    for i, d in enumerate(pick):
        cl = decide.claims(d, cfg)
        b = chess.Board(d["fen"])
        lines += [f"## Report {i + 1}", "", f"FEN: `{d['fen']}`  (move played: {b.san(chess.Move.from_uci(d['game_move']))})",
                  "", decide.render(d, cl, cfg), "", "Facts (engine, base depth): best moves "
                  + ", ".join(f"{x['san']} {x['wp']:.0f}%" for x in sorted(d['root'][str(d['base'])], key=lambda y: -y['wp'])[:3]), ""]
    open(out, "w").write("\n".join(lines))
    json.dump([dict(fen=d["fen"], claims=decide.claims(d, cfg), plans=d["plans"], root=d["root"][str(d["base"])][:3],
                    game_move=d["game_move"]) for d in pick], open(out.replace(".md", "_facts.json"), "w"), indent=1)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "sample":
        sample()
    elif cmd == "collect":
        collect(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 10 ** 6)
    elif cmd == "score":
        cfg = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else {}
        print(json.dumps(evaluate(load(sys.argv[2]), cfg), indent=1))
    elif cmd == "tune":
        start = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else {}
        cfg, log = tune(start)
        json.dump(cfg, open(f"{DIR}/cfg_tuned.json", "w"), indent=1)
        json.dump(log, open(f"{DIR}/tune_log.json", "w"), indent=1)
    elif cmd == "round":
        cfg = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else {}
        entry = dict(name=sys.argv[2], cfg=cfg, A=evaluate(load("A"), cfg), B=evaluate(load("B"), cfg)
                     if os.path.exists(f"{DIR}/dossiers_B.jsonl") else None)
        with open(f"{DIR}/registry.jsonl", "a") as fo:
            fo.write(json.dumps(entry) + "\n")
        print(json.dumps({k: (v["n"], v["error"]) for k, v in entry["A"].items()}))
    elif cmd == "final":
        H = load("H")
        out = {}
        for name, path in (("start", sys.argv[2]), ("final", sys.argv[3])):
            out[name] = evaluate(H, json.load(open(path)))
        json.dump(out, open(f"{DIR}/final_holdout.json", "w"), indent=1)
        for k in sorted(set(out["start"]) | set(out["final"])):
            a, b = out["start"].get(k, {}), out["final"].get(k, {})
            print(f"{k:28s} start n={a.get('n')} err={a.get('error')}   final n={b.get('n')} err={b.get('error')}")
    elif cmd == "render":
        cfg = json.load(open(sys.argv[5])) if len(sys.argv) > 5 else None
        render_sample(sys.argv[2], int(sys.argv[3]), sys.argv[4], cfg)
