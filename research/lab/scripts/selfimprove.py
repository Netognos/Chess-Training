"""Self-improvement loop for the game analysis (coach), without new data and without tuning on the final test.

usage:
  python lab/scripts/selfimprove.py sample                      # positions from games the learned model never saw
  python lab/scripts/selfimprove.py collect SPLIT [N]           # dossiers (base + deep engine facts), resumable
  python lab/scripts/selfimprove.py score SPLIT [CFG.json]      # claims from base numbers checked against deep numbers
  python lab/scripts/selfimprove.py tune                        # grid search on A, accepted only if B agrees
  python lab/scripts/selfimprove.py render SPLIT K OUT.md [CFG] # reports for the reviewer swarm
  python lab/scripts/selfimprove.py round NAME [CFG.json]       # score A and B with a configuration, append to registry
  python lab/scripts/selfimprove.py final CFG0.json CFG1.json   # the holdout, once: starting vs final configuration

Splits (by game, from the planset 'test' games only, so the plan network has seen none of them):
  A  tuning,  B  confirmation,  H  holdout: scored once at the end for the starting and the final configuration.
The referee (decide.REFEREE) is fixed before tuning and never changed.
"""
import hashlib
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402

from lab import decide  # noqa: E402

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
    from lab.dossier import collect as coll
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


# ------------------------------------------------------------------------------------------------ cycle 2
# Fair referee for the long-term claims, fixed before any cycle-2 tuning: a step is right when the champion carries it
# out within HORIZON own moves, or when any near-equal deep engine line does (loss <= 2 win% and <= 30 cp against the
# deep best line), each line extended to 20 plies with further deep searches.
NEAR = dict(wp=2.0, cp=30, plies=20, ext_nodes=1_000_000)


def near_lines(d):
    deep = d["root"][str(d["deep"])]
    if not deep:
        return []
    best, out = deep[0], [deep[0]]
    for x in deep[1:]:
        if best["mate"] is not None or x["mate"] is not None:
            if best["mate"] is not None and x["mate"] is not None and (best["mate"] > 0) == (x["mate"] > 0):
                out.append(x)
            continue
        if best["wp"] - x["wp"] <= NEAR["wp"] and best["cp"] - x["cp"] <= NEAR["cp"]:
            out.append(x)
    return out


def extend(split):
    """Reference lines for the fair referee: near-equal deep lines, extended to NEAR['plies'] plies."""
    from cu.engine import EnginePool
    path = f"{DIR}/refs_{split}.json"
    refs = json.load(open(path)) if os.path.exists(path) else {}
    for line in open(f"{DIR}/dossiers_{split}.jsonl"):
        d = json.loads(line)
        if d["fen"] not in refs:
            refs[d["fen"]] = [dict(move=x["move"], wp=x["wp"], cp=x["cp"], mate=x["mate"], pv=list(x["pv"]))
                              for x in near_lines(d)]
    with EnginePool(workers=2, cache_path=f"/tmp/selfimprove_ext_{split}.sqlite") as pool:
        for rnd in range(8):
            need = []
            for f, ls in refs.items():
                for ln in ls:
                    if len(ln["pv"]) >= NEAR["plies"] or ln.get("end"):
                        continue
                    b = chess.Board(f)
                    for u in ln["pv"]:
                        b.push_uci(u)
                    if b.is_game_over():
                        ln["end"] = True
                        continue
                    need.append((ln, b.fen()))
            print(split, "round", rnd, "lines to extend", len(need), flush=True)
            if not need:
                break
            res = pool.analyse([x[1] for x in need], nodes=NEAR["ext_nodes"])
            for (ln, _), r in zip(need, res):
                if r and r.best and r.best.pv:
                    ln["pv"] += r.best.pv[:NEAR["plies"] - len(ln["pv"])]
                else:
                    ln["end"] = True
            json.dump(refs, open(path, "w"))


def sample2(seed=11, h2_games=110):
    """More tuning positions from the A and B games (other moves of the same games), and a fresh holdout H2 from the
    planset 'val' games, which this loop has never used."""
    rng = random.Random(seed)
    used = {}
    for k in "ABH":
        for p in json.load(open(f"{DIR}/positions_{k}.json")):
            used.setdefault(p["game"], set()).add(p["ply"])
    games = {}
    for line in open(PLANS):
        r = json.loads(line)
        if r["split"] in ("test", "val"):
            games.setdefault((r["split"], r["game"]), []).append(r)
    out = {"A2": [], "B2": [], "H2": []}
    val = sorted(g for sp, g in games if sp == "val")
    h2 = set(rng.sample(val, min(h2_games, len(val))))
    for (sp, g), recs in sorted(games.items()):
        if sp == "test":
            k = subset(g) + "2"
            if k == "H2":
                continue
        elif g in h2:
            k = "H2"
        else:
            continue
        byply = {r["ply"]: r for r in recs}
        cand = [r for r in recs if r["ply"] + 6 in byply and all(abs(r["ply"] - u) >= 8 for u in used.get(g, ()))]
        for r in rng.sample(cand, min(1, len(cand))):
            nxt = [byply[r["ply"] + j]["move"] for j in range(1, 7) if r["ply"] + j in byply]
            out[k].append(dict(game=g, ply=r["ply"], fen=r["fen"], move=r["move"], next=nxt))
    for k, v in out.items():
        rng.shuffle(v)
        json.dump(v, open(f"{DIR}/positions_{k}.json", "w"))
        print(k, len(v), "positions from", len({x["game"] for x in v}), "games")


def loads(*splits):
    return [d for s in splits if os.path.exists(f"{DIR}/dossiers_{s}.jsonl") for d in load(s)]


def load(split):
    ds = [json.loads(line) for line in open(f"{DIR}/dossiers_{split}.jsonl")]
    rp = f"{DIR}/refs_{split}.json"
    refs = json.load(open(rp)) if os.path.exists(rp) else {}
    for d in ds:
        d["refs"] = refs.get(d["fen"])
    cache = f"{DIR}/ml2_{split}.json"
    ml = json.load(open(cache)) if os.path.exists(cache) else {}
    miss = [d for d in ds if d["fen"] not in ml]
    if miss:
        from lab.coach import model_view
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


def chance(ds, cfg):
    """What a guess would score under the same referees, for the long-term claims the coach actually makes:
    the_plan   a random plan kind among the kinds of all legal moves (strict = game, fair = game or engine);
    setup      a random target of the same kind among the structure-template candidates (square / file / break)."""
    from lab import structures as ST
    acc = {}

    def add(key, strict, fair):
        a = acc.setdefault(key, [0.0, 0.0, 0])
        a[0] += strict
        a[1] += fair
        a[2] += 1
    for d in ds:
        b = chess.Board(d["fen"])
        us = b.turn
        cl = decide.claims(d, cfg)
        game, eng = decide.ref_sequences(d, us, 10)
        if any(x["type"] == "the_plan" for x in cl):
            uni = set()
            for m in b.legal_moves:
                uni |= decide.kinds_of(d["fen"], m.uci())
            uni.discard("prophylaxis")
            def first3(pv):
                x, ks = chess.Board(d["fen"]), set()
                for i, u in enumerate(pv[:6]):
                    if i % 2 == 0:
                        ks |= decide.kinds_of(x.fen(), u)
                    x.push_uci(u)
                return ks
            kg = first3([d["game_move"]] + d["game_next"])
            kr = set(kg)
            for ln in d.get("refs") or []:
                kr |= first3(ln["pv"])
            if uni:
                add("the_plan", len(uni & kg) / len(uni), len(uni & kr) / len(uni))
        steps = [s_ for s_ in decide.setup_plan(d, cl, cfg) if s_.get("kind")]
        if not steps:
            continue
        root = decide._root(d, "base")
        sb = decide.settled(d["fen"], root[0]["pv"]) if root else b
        plans = ST.analyse(sb)["plans"][us]
        cand = {"square": set(), "file": set(), "to": set()}
        for p in plans:
            if p["kind"] in ("outpost", "blockade"):
                cand["square"] |= set(p.get("squares") or [])
            if p["kind"] == "file":
                cand["file"] |= set(p.get("files") or [])
            if p["kind"] in ("break", "majority") and p.get("to"):
                cand["to"].add(p["to"])
        for s_ in steps:
            key = next((k for k in ("square", "file", "to") if s_.get(k)), None)
            if not key or not cand[key]:
                continue
            hs = hf = 0
            for t in cand[key]:
                st = dict(kind=s_["kind"], **{key: t})
                g = decide.step_hit(st, game)
                hs += g
                hf += g or any(decide.step_hit(st, q) for q in eng)
            n = len(cand[key])
            add("setup:" + s_["step"], hs / n, hf / n)
    return {k: dict(n=a[2], chance_err_strict=round(1 - a[0] / a[2], 3), chance_err_fair=round(1 - a[1] / a[2], 3))
            for k, a in acc.items()}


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


# cycle 2: the long-term claims, tuned on A+A2 and confirmed on B+B2, against the fair referee (champion or a
# near-equal deep line) with the strict referee (champion only) as a guard against engine circularity.
TUNE2, CONF2 = ("A", "A2"), ("B", "B2")
SETUP_GRID = dict(setup_lines=[1, 3, 5], setup_plies=[6, 10, 12], setup_min=[1, 2, 3], setup_source=["templates", "both"],
                  setup_consensus=[1, 2], setup_min_break=[None, 1, 2, 3])
PLAN_GRID = dict(plan_pick=["pv_consensus", "pv_line"], plan_pv_lines=[1, 3, 5], plan_pv_moves=[2, 3, 4],
                 plan_tol=[None, 2, 3, 5, 8], plan_skip_forced=[False, True])


def _setup_rates(P, cfg):
    acc = {}
    for d, cl in P:
        for v in decide.verify_setup(d, cl, cfg):
            a = acc.setdefault(v["type"], [0, 0])
            a[0] += v["verdict"] == "wrong"
            a[1] += 1
    return {k: (a[0] / a[1], a[1]) for k, a in acc.items()}


def _setup_obj(r, base):
    """Mean over placement and break of (fair error + 0.5 strict error), plus the coverage penalty of cycle 1."""
    tot, pen = 0.0, 0.0
    for k in ("setup", "break"):
        ef, nf = r.get("setup_fair:" + k, (None, 0))
        es, _ = r.get("setup_step:" + k, (None, 0))
        nb = base.get("setup_fair:" + k, (None, 1))[1]
        tot += (ef + 0.5 * es) if nf else 1.5
        if nf < 0.7 * nb:
            pen += (0.7 * nb - nf) / nb
    return tot / 2 + pen


def _plan_rates(ds, cfg):
    r = evaluate(ds, cfg, ("the_plan",))
    return {k: (r[k]["error"], r[k]["n"]) for k in ("the_plan_fair", "the_plan") if k in r}


def tune2(cfg0):
    import itertools
    A, B = loads(*TUNE2), loads(*CONF2)
    log, cfg = [], dict(cfg0)
    # main plan: the most coverage whose fair and strict errors on A are no worse than now; kept if B agrees
    a0, b0 = _plan_rates(A, cfg), _plan_rates(B, cfg)
    best = None
    for vals in itertools.product(*PLAN_GRID.values()):
        g = dict(zip(PLAN_GRID, vals))
        if g["plan_pick"] == "pv_consensus" and g["plan_pv_lines"] == 1:
            continue
        r = _plan_rates(A, dict(cfg, **g))
        if "the_plan_fair" not in r:
            continue
        if r["the_plan_fair"][0] <= a0["the_plan_fair"][0] + 0.005 and r["the_plan"][0] <= a0["the_plan"][0] + 0.005:
            key = (r["the_plan_fair"][1], -r["the_plan_fair"][0])
            if best is None or key > best[0]:
                best = (key, g, r)
    if best:
        rb = _plan_rates(B, dict(cfg, **best[1]))
        ok = (rb["the_plan_fair"][1] >= b0["the_plan_fair"][1] and rb["the_plan_fair"][0] <= b0["the_plan_fair"][0] + 0.02
              and rb["the_plan"][0] <= b0["the_plan"][0] + 0.02)
        log.append(dict(group="the_plan", change=best[1], A_before=a0, A_after=best[2], B_before=b0, B_after=rb, accepted=ok))
        print(log[-1], flush=True)
        if ok:
            cfg = dict(cfg, **best[1])
    # placement and breaks
    PA = [(d, decide.claims(d, cfg)) for d in A]
    PB = [(d, decide.claims(d, cfg)) for d in B]
    ba, bb = _setup_rates(PA, cfg), _setup_rates(PB, cfg)
    best = None
    for vals in itertools.product(*SETUP_GRID.values()):
        g = dict(zip(SETUP_GRID, vals))
        if g["setup_source"] == "templates" and g["setup_consensus"] != 2:
            continue
        o = _setup_obj(_setup_rates(PA, dict(cfg, **g)), ba)
        if best is None or o < best[0] - 0.005:
            best = (o, g)
    rb = _setup_rates(PB, dict(cfg, **best[1]))
    ok = _setup_obj(rb, bb) < _setup_obj(bb, bb) and all(
        rb.get("setup_step:" + k, (1, 0))[0] <= bb.get("setup_step:" + k, (1, 0))[0] + 0.03 for k in ("setup", "break"))
    log.append(dict(group="setup", change=best[1], A_obj=(_setup_obj(ba, ba), best[0]), B_obj=(_setup_obj(bb, bb),
                    _setup_obj(rb, bb)), A_before=ba, A_after=_setup_rates(PA, dict(cfg, **best[1])), B_before=bb,
                    B_after=rb, accepted=ok))
    print({k: v for k, v in log[-1].items() if k in ("group", "change", "A_obj", "B_obj", "accepted")}, flush=True)
    if ok:
        cfg = dict(cfg, **best[1])
    # the labelled fallback ("a typical plan in this structure") is kept only if it is right often enough on both sets
    fb = dict(cfg, setup_fallback=True)
    ra, rb = _setup_rates(PA, fb), _setup_rates(PB, fb)
    ea, eb = ra.get("setup_fair:typical", (None, 0)), rb.get("setup_fair:typical", (None, 0))
    ok = ea[1] > 0 and eb[1] > 0 and ea[0] <= 0.25 and eb[0] <= 0.25
    log.append(dict(group="fallback", A=ea, B=eb, strict_A=ra.get("setup_step:typical"), strict_B=rb.get("setup_step:typical"),
                    accepted=ok))
    print(log[-1], flush=True)
    if ok:
        cfg = fb
    return cfg, log


def render_sample(split, k, out, cfg=None, seed=0):
    ds = load(split)
    rng = random.Random(seed)
    pick = rng.sample(ds, min(k, len(ds)))
    lines = []
    for i, d in enumerate(pick):
        cl = decide.claims(d, cfg)
        b = chess.Board(d["fen"])
        root = sorted(d['root'][str(d['base'])], key=lambda y: -y['wp'])
        main = b.variation_san([chess.Move.from_uci(u) for u in root[0]["pv"][:8]]) if root else ""
        lines += [f"## Report {i + 1}", "", f"FEN: `{d['fen']}`  (side to move: {d['turn']}; move played: "
                  f"{b.san(chess.Move.from_uci(d['game_move']))})",
                  "", decide.render(d, cl, cfg), "", "Facts (engine top moves, win% for the side to move): "
                  + ", ".join(f"{x['san']} {x['wp']:.0f}%" for x in root[:3]) + f"; engine main line: {main}", ""]
    open(out, "w").write("\n".join(lines))
    json.dump([dict(fen=d["fen"], claims=decide.claims(d, cfg), plans=d["plans"], root=d["root"][str(d["base"])][:3],
                    game_move=d["game_move"]) for d in pick], open(out.replace(".md", "_facts.json"), "w"), indent=1)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "sample":
        sample()
    elif cmd == "final2":
        H = load("H2")
        out = {}
        for name, path in (("start", sys.argv[2]), ("final", sys.argv[3])):
            c = json.load(open(path))
            out[name] = dict(score=evaluate(H, c), chance=chance(H, c))
        json.dump(out, open(f"{DIR}/final2_holdout.json", "w"), indent=1)
        for k in sorted(set(out["start"]["score"]) | set(out["final"]["score"])):
            a, b = out["start"]["score"].get(k, {}), out["final"]["score"].get(k, {})
            print(f"{k:28s} start n={a.get('n')} err={a.get('error')}   final n={b.get('n')} err={b.get('error')}")
        print("chance start", out["start"]["chance"])
        print("chance final", out["final"]["chance"])
    elif cmd == "tune2":
        cfg, log = tune2(json.load(open(sys.argv[2])))
        json.dump(cfg, open(f"{DIR}/cfg_c2_tuned.json", "w"), indent=1)
        json.dump(log, open(f"{DIR}/tune2_log.json", "w"), indent=1, default=str)
    elif cmd == "chance":
        cfg = json.load(open(sys.argv[3])) if len(sys.argv) > 3 else {}
        print(json.dumps(chance(loads(*sys.argv[2].split(",")), cfg), indent=1))
    elif cmd == "sample2":
        sample2()
    elif cmd == "extend":
        for sp in sys.argv[2:]:
            extend(sp)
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
