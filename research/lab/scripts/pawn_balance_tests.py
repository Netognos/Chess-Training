"""Do the pawn-structure trade rules agree with the engine? usage: python lab/scripts/pawn_balance_tests.py OUT.json"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402

from lab import structures as ST  # noqa: E402
from cu.engine import EnginePool  # noqa: E402
from lab.plan_play import check_trade_ideas  # noqa: E402

CASES = {
    "doubled_isolated_c_black": "r2q1rk1/p2n1ppp/2p1b3/2p1p3/4P3/4BN2/PPP2PPP/R2Q1RK1 w - - 0 1",
    "outside_passed_a4_white": "3r2k1/3q1ppp/3ppn2/8/P7/4PN2/3Q1PPP/3R2K1 w - - 0 1",
    "protected_passed_d5_white": "3r2k1/ppq2ppp/3n4/3P4/2P5/3B4/P3Q1PP/2R3K1 w - - 0 1",
    "hanging_pawns_black": "r2q1rk1/p3bppp/4bn2/2pp4/8/2N1PN2/PP2BPPP/R2Q1RK1 w - - 0 1",
    "iqp_white": "r1bq1rk1/pp2bppp/2n1pn2/8/3P4/2NB1N2/PP3PPP/R1BQ1RK1 w - - 0 9",
    "game2_doubled_isolated_d_white": "r1b2rk1/pp4pp/1qp1p3/5p2/3P1Q2/3PKN2/P4PPP/R6R w - - 4 20",
}


def main():
    out = []
    with EnginePool(workers=2, cache_path="/tmp/pawn_balance.sqlite") as pool:
        for k, fen in CASES.items():
            for mirrored in (False, True):
                b = chess.Board(fen)
                b = b.mirror() if mirrored else b
                assert b.is_valid(), k
                rows = check_trade_ideas(pool, b)
                bal = ST.pawn_balance(b)
                out.append(dict(id=k + ("_mirrored" if mirrored else ""), fen=b.fen(), text=ST.describe_balance(bal),
                                score=bal["score"], checks=rows))
                print(k, "M" if mirrored else " ", [(r["side"], r["what"], "want" if r["want"] else "avoid",
                                                     r["engine_gain"], r["verdict"] + ("/conflict" if r["conflict"] else ""))
                                                    for r in rows], rows[0]["tactic"] if rows else "", flush=True)
                json.dump(out, open(sys.argv[1], "w"), indent=1)
    v = [r["verdict"] for o in out for r in o["checks"]]
    print({x: v.count(x) for x in set(v)})


if __name__ == "__main__":
    main()
