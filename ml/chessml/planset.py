"""Plan-vs-tactic dataset from real games (World Championship matches).

usage: python -m chessml.planset PGN_DIR OUT_DIR [--engine-games 260] [--nodes 120000]

Two parts, both split by game (hash of the game header) into train / val / test:

plans.jsonl   every middlegame position (ply 16-90) of every game, no engine. Label: which kinds of plan the side to
              move actually carries out with its next three moves (research/lab/structures.move_vs_plans on each),
              plus structural features. Used for "does the model know what plans look like in real games".
engine.jsonl  every middlegame position of a subset of games, with engine labels:
              - kind: tactic (one forcing move stands out: win% gap >= 10 and the best move is a capture, check or
                promotion, or a forced mate) / quiet (top three moves within 3 win% and none of them forcing) / mixed
              - breaks: each pawn break available now, ready (loss <= 3 win%) or premature (loss >= 10), and whether
                the refutation starts with a capture or check (a tactic ruins the plan)
              - the game's next own moves' plan kinds (as in plans.jsonl)
Consecutive positions of the same game give the "punish" analysis: does a planless opponent move create a tactic.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys

import chess
import chess.pgn

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "research"))
from lab import structures as ST  # noqa: E402
from cu.engine import EnginePool  # noqa: E402
from lab.plan_play import phase  # noqa: E402
from cu.scoring import win_pct  # noqa: E402

KINDS = ["break", "passed", "outpost", "file", "target", "attack", "trade", "prophylaxis"]
KMAP = {"break": "break", "majority": "passed", "against-majority": "break", "passed": "passed", "outpost": "outpost",
        "blockade": "outpost", "file": "file", "target": "target", "attack": "attack", "trade": "trade"}
NAMED = [s["id"] for s in ST.load()["named"]]


def split_of(key: str) -> str:
    h = int(hashlib.md5(key.encode()).hexdigest(), 16) % 100
    return "test" if h < 12 else ("val" if h < 20 else "train")


def plan_kinds(b: chess.Board, mv: chess.Move) -> set[str]:
    m = ST.move_vs_plans(b, mv)
    ks = {KMAP[x["kind"]] for x in m["serves"] if x["kind"] in KMAP}
    if m["prevents_levers"]:
        ks.add("prophylaxis")
    return ks


def features(b: chess.Board) -> dict:
    """Structural features from the side to move's point of view (us / them)."""
    us, them = b.turn, not b.turn
    bal = ST.pawn_balance(b)
    P = {c: bal["profile"]["white" if c else "black"] for c in (us, them)}
    st = ST.analyse(b)
    f = {}
    for tag, c in (("us", us), ("them", them)):
        p = P[c]
        f.update({f"{tag}_islands": len(p["islands"]), f"{tag}_isolated": len(p["isolated"]),
                  f"{tag}_doubled": len(p["doubled"]), f"{tag}_dbl_iso": len(p["doubled_isolated"]),
                  f"{tag}_backward": len(p["backward"]), f"{tag}_hanging": len(p["hanging"]),
                  f"{tag}_passed": len(p["passed"]), f"{tag}_passed_prot": sum(x["protected"] for x in p["passed"]),
                  f"{tag}_majority": len(p["candidates"]), f"{tag}_pawns": p["count"]})
        feats = st["features"][c]
        f.update({f"{tag}_outposts": len(feats["outposts"]), f"{tag}_open": len(feats["files"]["open"]),
                  f"{tag}_halfopen": len(feats["files"]["half_open"]), f"{tag}_levers": len(feats["levers"]),
                  f"{tag}_chains": len(feats["chains"]), f"{tag}_shelter_holes": len(feats["shelter"]["holes"]) if feats["shelter"] else 0})
        kinds = {KMAP.get(x["kind"]) for x in st["plans"][c]}
        for k in KINDS:
            f[f"{tag}_kb_{k}"] = int(k in kinds)
        for pt, nm in ((chess.KNIGHT, "N"), (chess.BISHOP, "B"), (chess.ROOK, "R"), (chess.QUEEN, "Q")):
            f[f"{tag}_{nm}"] = len(b.pieces(pt, c))
    named = {n["id"] for n in st["named"]}
    for sid in NAMED:
        f[f"named_{sid}"] = int(sid in named)
    x = b.copy(stack=False)
    f["us_mobility"] = x.legal_moves.count()
    x.turn = them
    f["them_mobility"] = sum(1 for _ in x.pseudo_legal_moves)
    f["in_check"] = int(b.is_check())
    return f


def iter_games(pgn_dir: str):
    for path in sorted(glob.glob(os.path.join(pgn_dir, "*.pgn"))):
        with open(path, encoding="latin-1") as fh:
            while True:
                try:
                    g = chess.pgn.read_game(fh)
                except Exception:          # noqa: BLE001
                    continue
                if g is None:
                    break
                if g.headers.get("FEN") or g.errors:
                    continue
                key = "|".join(g.headers.get(k, "") for k in ("White", "Black", "Date", "Round", "Event"))
                yield key, g


def game_positions(g):
    """(ply, board, move, next own moves) for middlegame plies 16..90."""
    b = g.board()
    moves = list(g.mainline_moves())
    out = []
    for i, mv in enumerate(moves):
        if 16 <= i <= 90 and phase(b) == "middlegame":
            out.append((i, b.copy(stack=True), mv, moves[i:i + 6:2]))
        b.push(mv)
    return out


def next_kinds(b: chess.Board, own_moves, game_moves_from_here) -> list[str]:
    """Union of plan kinds over the side's next three moves (board advanced along the game)."""
    ks = set()
    x = b.copy(stack=True)
    for j, mv in enumerate(game_moves_from_here[:5]):
        if j % 2 == 0:
            try:
                ks |= plan_kinds(x, mv)
            except Exception:              # noqa: BLE001
                pass
        x.push(mv)
    return sorted(ks)


def build_plans(pgn_dir, out_path):
    n = 0
    with open(out_path, "w") as fo:
        for key, g in iter_games(pgn_dir):
            moves = list(g.mainline_moves())
            sp = split_of(key)
            for i, b, mv, _ in game_positions(g):
                fo.write(json.dumps(dict(game=key, split=sp, ply=i, fen=b.fen(), move=mv.uci(),
                                         kinds=next_kinds(b, None, moves[i:]), f=features(b))) + "\n")
                n += 1
    return n


def label_engine(pool, recs, nodes):
    fens = [r["fen"] for r in recs]
    res = pool.analyse(fens, nodes=nodes, multipv=3)
    after, owners = [], []
    for k, (r, a) in enumerate(zip(recs, res)):
        b = chess.Board(r["fen"])
        if not a.best:
            r["kind"] = None
            continue
        ls = a.lines
        w = [win_pct(x.cp) if x.mate is None else (100.0 if x.mate > 0 else 0.0) for x in ls]
        first = [chess.Move.from_uci(x.pv[0]) for x in ls]
        forcing = [b.is_capture(m) or b.gives_check(m) or m.promotion is not None for m in first]
        gap = w[0] - w[1] if len(w) > 1 else 50.0
        mate = ls[0].mate is not None and ls[0].mate > 0
        if (gap >= 10 and forcing[0]) or mate:
            r["kind"] = "tactic"
        elif len(w) >= 3 and w[0] - w[2] <= 3 and not any(forcing[:3]):
            r["kind"] = "quiet"
        else:
            r["kind"] = "mixed"
        r["best"] = b.san(first[0])
        r["wp"] = round(w[0], 1)
        r["gap"] = round(gap, 1)
        # pawn breaks available now: every pawn move that attacks an enemy pawn (levers), plus named-structure breaks
        cands = {}
        for lv in ST.levers(b, b.turn):
            m = chess.Move(lv["frm"], lv["to"])
            if m in b.legal_moves:
                cands[m.uci()] = "lever"
        for p in ST.analyse(b)["plans"][b.turn]:
            if p["kind"] == "break" and p.get("to"):
                to = chess.parse_square(p["to"])
                for m in b.legal_moves:
                    if m.to_square == to and b.piece_type_at(m.from_square) == chess.PAWN:
                        cands[m.uci()] = p["source"]
        r["breaks"] = []
        for u, src in list(cands.items())[:4]:
            x = b.copy(stack=False)
            x.push(chess.Move.from_uci(u))
            r["breaks"].append(dict(move=u, san=b.san(chess.Move.from_uci(u)), source=src))
            after.append(x.fen())
            owners.append((k, len(r["breaks"]) - 1))
    if after:
        ra = pool.analyse(after, nodes=nodes // 2)
        for (k, j), fen, a in zip(owners, after, ra):
            r = recs[k]
            br = r["breaks"][j]
            x = chess.Board(fen)
            if x.is_checkmate():
                v = 100.0
            elif not a.best:
                v = 50.0
            else:
                v = 100 - (win_pct(a.best.cp) if a.best.mate is None else (100.0 if a.best.mate > 0 else 0.0))
            br["loss"] = round(max(0.0, r["wp"] - v), 1)
            br["status"] = "ready" if br["loss"] <= 3 else ("premature" if br["loss"] >= 10 else "playable")
            if a.best and a.best.pv:
                m = chess.Move.from_uci(a.best.pv[0])
                br["refutation"] = x.san(m)
                br["refuted_by_tactic"] = bool(x.is_capture(m) or x.gives_check(m))
    return recs


def build_engine(pgn_dir, out_path, n_games, nodes):
    keys = []
    for key, g in iter_games(pgn_dir):
        keys.append((hashlib.md5(key.encode()).hexdigest(), key, g))
    keys.sort(key=lambda t: (t[0], t[1]))
    chosen = keys[:n_games]
    done = set()
    if os.path.exists(out_path):
        for line in open(out_path):
            done.add(json.loads(line)["game"])
    with EnginePool(workers=2, cache_path="/tmp/planset.sqlite") as pool, open(out_path, "a") as fo:
        for gi, (_, key, g) in enumerate(chosen):
            if key in done:
                continue
            moves = list(g.mainline_moves())
            recs = []
            for i, b, mv, _ in game_positions(g):
                recs.append(dict(game=key, split=split_of(key), ply=i, fen=b.fen(), move=mv.uci(),
                                 san=b.san(mv), kinds=next_kinds(b, None, moves[i:]),
                                 game_move_kinds=sorted(plan_kinds(b, mv)), f=features(b)))
            if recs:
                label_engine(pool, recs, nodes)
            for r in recs:
                fo.write(json.dumps(r) + "\n")
            fo.flush()
            print(gi, len(recs), key[:60], flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pgn_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--engine-games", type=int, default=260)
    ap.add_argument("--nodes", type=int, default=120_000)
    ap.add_argument("--part", choices=["plans", "engine", "both"], default="both")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    if a.part in ("plans", "both"):
        print("plans", build_plans(a.pgn_dir, os.path.join(a.out_dir, "plans.jsonl")), flush=True)
    if a.part in ("engine", "both"):
        build_engine(a.pgn_dir, os.path.join(a.out_dir, "engine.jsonl"), a.engine_games, a.nodes)


if __name__ == "__main__":
    main()
