"""Interactive multi-move version of the idea-without-moves test.

build:  python -m chessml.plan_test build --per-band 6      -> benchmarks/ml/plan_test/{puzzles,hints_structure}.json, /tmp/plan_key.json
check:  python -m chessml.plan_test check Q01 "<text>"       -> PASS / violations (plan rule)
Plan rule = strict level 2 (no move notation, no own units in any form except the king, no instruction words) AND
no from/to square of ANY solver move in the solution (not only the first).
Puzzles: held-out split, solutions with at least 3 solver moves.
"""
from __future__ import annotations

import csv
import json
import os
import sys

import chess
import numpy as np

from .hint import C, MECH, check_hint_l2, idea_probs, load_model, relations

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "benchmarks", "ml", "plan_test")
KEYP = "/tmp/plan_key.json"


def solver_squares(start: chess.Board, sol: list[str]) -> set[int]:
    s = set()
    for k, u in enumerate(sol):
        if k % 2 == 0:
            m = chess.Move.from_uci(u)
            s |= {m.from_square, m.to_square}
    return s


def check_plan(text: str, start: chess.Board, sol: list[str]) -> list[str]:
    bad = check_hint_l2(text, start, chess.Move.from_uci(sol[0]))
    names = {chess.square_name(q) for q in solver_squares(start, sol)}
    import re
    for q in re.findall(r"(?<![\w])([a-h][1-8])(?![\w])", text):
        if q in names:
            bad.append(f"names a square of a solver move: {q}")
            break
    return bad


def stages(start: chess.Board, sol: list[str], forb: set[int]) -> list[str]:
    out, b = [], start.copy()
    them = not start.turn
    n = 0
    for k, u in enumerate(sol):
        m = chess.Move.from_uci(u)
        if k % 2 == 0:
            n += 1
            kind = "a check" if b.gives_check(m) else ("a capture" if b.is_capture(m) else "a quiet preparing idea")
            txt = f"Stage {n}: {kind}"
            if b.is_capture(m) and b.piece_at(m.to_square) and b.color_at(m.to_square) == them:
                txt += f" that wins the enemy {C.NAME[b.piece_type_at(m.to_square)]}"
            y = b.copy()
            y.push(m)
            if y.is_checkmate():
                txt += ", and it is mate"
            out.append(txt + ".")
        else:
            if b.piece_type_at(m.from_square) == chess.KING and m.to_square not in forb:
                out.append(f"The enemy king has to go to {chess.square_name(m.to_square)}.")
            elif b.is_capture(m) and m.to_square not in forb:
                out.append(f"The opponent recaptures on {chess.square_name(m.to_square)}.")
        b.push(m)
    return out


def structure_plan(model, voc, fen_before, moves) -> str:
    b = chess.Board(fen_before)
    b.push_uci(moves[0])
    sol = moves[1:]
    forb = solver_squares(b, sol)
    probs = idea_probs(model, voc, fen_before, moves)
    ranked = sorted(probs.items(), key=lambda t: -t[1])
    main = [t for t, p in ranked[:2] if p >= 0.35] or [ranked[0][0]]
    head = f"The idea is {' combined with '.join(main)}: {MECH.get(main[0], '')}."
    rel = relations(b, sol, forb)
    txt = " ".join([head] + rel[:4] + stages(b, sol, forb))
    if check_plan(txt, b, sol):      # drop sentences that break the rule
        parts = [head] + rel[:4] + stages(b, sol, forb)
        txt = " ".join(p for p in parts if not check_plan(p, b, sol))
    return txt


def build(per_band: int, seed: int = 11):
    ids = set(open(os.path.join(HERE, "..", "data", "hold_ids.txt")).read().split("\n"))
    used = set(json.load(open(os.path.join(HERE, "..", "..", "benchmarks", "ml", "hint_test", "answer_key.json"))).keys())
    rows = []
    with open("/home/claude/data_dl/puz.csv") as f:
        r = csv.reader(f)
        next(r)
        for x in r:
            if x[0] in ids and len(x[2].split()) >= 6:           # >= 3 solver moves
                rows.append(x)
    rng = np.random.RandomState(seed)
    sel = []
    for lo, hi in ((0, 1200), (1200, 1600), (1600, 2000), (2000, 2400), (2400, 4000)):
        band = [x for x in rows if lo <= int(x[3]) < hi]
        for i in rng.choice(len(band), per_band, replace=False):
            sel.append(band[i])
    model, voc = load_model()
    os.makedirs(OUT, exist_ok=True)
    pz, key, hints = [], {}, {}
    for k, x in enumerate(sel):
        tag = f"P{k + 1:02d}"
        b = chess.Board(x[1])
        mv = x[2].split()
        last = b.san(chess.Move.from_uci(mv[0]))
        b.push_uci(mv[0])
        pz.append(dict(q=tag, fen=b.fen(), to_move="White" if b.turn else "Black", last_move=last,
                       solver_moves=len(mv[1:]) // 2 + len(mv[1:]) % 2))
        key[tag] = dict(id=x[0], rating=int(x[3]), themes=x[7], fen_before=x[1], moves=mv)
        h = structure_plan(model, voc, x[1], mv)
        hints[tag] = dict(hint=h, violations=check_plan(h, b, mv[1:]))
    json.dump(pz, open(os.path.join(OUT, "puzzles.json"), "w"), indent=1)
    json.dump(hints, open(os.path.join(OUT, "hints_structure.json"), "w"), indent=1)
    json.dump(key, open(KEYP, "w"), indent=1)
    print(len(pz), "puzzles; solver moves:", [p["solver_moves"] for p in pz])
    print("violations", sum(bool(h["violations"]) for h in hints.values()))
    for t in list(hints)[:3]:
        print(t, hints[t]["hint"])


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(int(sys.argv[3]) if len(sys.argv) > 3 else 6)
    elif sys.argv[1] == "check":
        k = json.load(open(KEYP))[sys.argv[2]]
        b = chess.Board(k["fen_before"])
        b.push_uci(k["moves"][0])
        v = check_plan(sys.argv[3], b, k["moves"][1:])
        print("PASS" if not v else "FAIL: " + "; ".join(v))
