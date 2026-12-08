"""Grade the third-party solvers of the idea-without-moves experiment.

Correct = the solution's first move, OR a move the engine rates as equally decisive (both mate, or the alternative
keeps a winning score within 50 cp of the solution's and above +300). Lichess puzzles are built to have one winning
move, so alternatives are rare.
usage: python -m chessml.hint_grade --key /tmp/hint_key.json --answers A.json B.json ... --out report.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import chess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "research"))
from cu.engine import EnginePool  # noqa: E402

BANDS = ((0, 1200), (1200, 1600), (1600, 2000), (2000, 2400), (2400, 4000))


def score_after(pool, b: chess.Board, mv: chess.Move) -> float:
    a = b.copy()
    a.push(mv)
    if a.is_checkmate():
        return 100000
    r = pool.analyse([a.fen()], nodes=1_000_000)[0].best
    return -(r.mate and (100000 - abs(r.mate)) * (1 if r.mate > 0 else -1) or r.cp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True)
    ap.add_argument("--answers", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    key = json.load(open(a.key))
    rep = {}
    with EnginePool(workers=2) as pool:
        for path in a.answers:
            ans = json.load(open(path))
            name = os.path.basename(path).replace(".json", "")
            rows = []
            for q, k in key.items():
                b = chess.Board(k["fen_before"])
                b.push_uci(k["moves"][0])
                sol = chess.Move.from_uci(k["moves"][1])
                given = (ans.get(q) or {}).get("move", "") if isinstance(ans.get(q), dict) else (ans.get(q) or "")
                ok, how = False, "no answer"
                try:
                    mv = b.parse_san(given.strip().replace("0-0", "O-O"))
                    if mv == sol:
                        ok, how = True, "exact"
                    else:
                        s_sol, s_alt = score_after(pool, b, sol), score_after(pool, b, mv)
                        if (s_sol >= 99000 and s_alt >= 99000) or (s_alt >= 300 and s_alt >= s_sol - 50):
                            ok, how = True, "engine-equivalent"
                        else:
                            how = "wrong"
                except Exception:  # noqa: BLE001
                    how = "illegal/unparsable" if given else "no answer"
                # full line: every solver-side move of the solution must appear in order in the given line
                full = None
                line_txt = (ans.get(q) or {}).get("line") if isinstance(ans.get(q), dict) else None
                if line_txt:
                    sol_san, y = [], b.copy()
                    for u in k["moves"][1:]:
                        mm = chess.Move.from_uci(u)
                        sol_san.append(y.san(mm).rstrip("+#"))
                        y.push(mm)
                    toks = [t.rstrip("+#!?") for t in line_txt.replace("...", " ").split() if not t.rstrip(".").isdigit()]
                    mine = toks[0::2]
                    full = mine[:len(sol_san[0::2])] == sol_san[0::2]
                band = next(f"{lo}-{hi}" for lo, hi in BANDS if lo <= k["rating"] < hi)
                rows.append(dict(q=q, given=given, solution=k["first_san"], ok=ok, full_line=full, how=how, band=band, rating=k["rating"]))
            by = {}
            for lo, hi in BANDS:
                rs = [r for r in rows if r["band"] == f"{lo}-{hi}"]
                by[f"{lo}-{hi}"] = round(sum(r["ok"] for r in rs) / max(1, len(rs)), 3)
            fl = [r["full_line"] for r in rows if r["full_line"] is not None]
            rep[name] = dict(full_line_correct=sum(fl) if fl else None, correct=sum(r["ok"] for r in rows), n=len(rows), rate=round(sum(r["ok"] for r in rows) / len(rows), 3),
                             by_band=by, rows=rows)
            print(name, rep[name]["correct"], "/", len(rows), "full line:", rep[name]["full_line_correct"], by)
    json.dump(rep, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
