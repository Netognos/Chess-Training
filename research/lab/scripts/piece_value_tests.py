"""Test contextual piece values (expected-score based) on positions with a known chess truth.

usage: python lab/scripts/piece_value_tests.py OUT.json
Every check compares like with like (same piece type, same side, or a control piece of the same nominal value), so
the material-dependent scale of engine scores cancels. Each position is also run with colours reversed; the
single-piece values must agree within the stability margin.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402

from cu.engine import EnginePool  # noqa: E402
from lab.piece_values import Evaluator, PieceValues, describe  # noqa: E402

W, B = chess.WHITE, chess.BLACK
S = chess.parse_square
CASES = [
    dict(id="bad_bishop_vs_knight", fen="2r3k1/3b1p1p/4p1p1/1p1p4/1P1N4/P3P1P1/5P1P/2R3K1 w - - 0 1",
         truth="Black's bishop d7 is hemmed in by its own light-square pawns; White's knight d4 is centralised.",
         checks=[("value_lt", "d7", "d4", 0)]),
    dict(id="good_and_bad_bishop", fen="2r3k1/1p1b1p1p/1np1p1p1/3pP3/3P1P2/2PB2P1/1P5P/2B2RK1 w - - 0 1",
         truth="White's pawns are all on dark squares: bishop c1 (dark) is bad, bishop d3 (light) is good.",
         checks=[("value_lt", "c1", "d3", 0)]),
    dict(id="bishop_pair", fen="r4rk1/pp3ppp/2n1bn2/8/8/1P1B4/PB1N1PPP/R4RK1 w - - 0 1",
         truth="Open position: each white bishop is worth more while the other bishop is on the board than after "
               "losing the knight d2 instead (the bishop pair).",
         checks=[("synergy_gt", "b2", "d3", "d2", 0), ("synergy_gt", "d3", "b2", "d2", 0)]),
    dict(id="battery_h7", fen="r1b2rk1/ppq2ppp/2n5/8/8/3B4/PPQ2PPP/R1B2RK1 w - - 0 1",
         truth="Queen c2 and bishop d3 aim at h7 together: the queen is worth more with the d3 bishop than with "
               "the c1 bishop.",
         checks=[("synergy_gt", "c2", "d3", "c1", 0)]),
    dict(id="lone_defender_f6", fen="r1b2rk1/pp3ppp/2n2n2/q5B1/8/2NB4/PPQ2PPP/R4RK1 w - - 0 1",
         truth="Knight f6 is Black's only kingside defender against the Qc2/Bd3 battery: it is worth more than "
               "knight c6, and White prefers trading the g5 bishop for it over trading the bishop for c6.",
         checks=[("value_lt", "c6", "f6", 0), ("trade_gt", "g5", "f6", "g5", "c6")]),
    dict(id="ahead_trades", fen="r2r2k1/p4ppp/2n1bn2/8/8/2N1BN2/PP3PPP/R2R2K1 w - - 0 1",
         truth="White is a clean pawn up: equal trades help White.",
         checks=[("even_trades_mostly_pos", W)]),
    dict(id="bishop_vs_knight_open", fen="3r2k1/pp2qppp/4n3/8/8/4B3/PP2QPPP/3R2K1 w - - 0 1",
         truth="Open board with pawns on both wings: the bishop is a little better than the knight; Black's "
               "knight-for-bishop trade is welcome to Black (soft expectation).",
         checks=[("trade_pos", B, "e6", "e3")]),
]


def run_case(eng, c):
    b = chess.Board(c["fen"])
    pv = PieceValues(eng, b)
    rep = pv.report()                       # warms all one- and two-piece removals
    res = []
    for chk in c["checks"]:
        k = chk[0]
        if k == "value_lt":
            a, z = pv.value(S(chk[1])), pv.value(S(chk[2]))
            res.append(dict(check=f"value {chk[1]} < value {chk[2]}", ok=a["v"] + chk[3] < z["v"],
                            got=f"{a['v']} vs {z['v']}", unstable=a["unstable"] or z["unstable"]))
        elif k == "synergy_gt":
            r = pv.synergy(S(chk[1]), S(chk[2]), S(chk[3]))
            res.append(dict(check=f"synergy {chk[1]}+{chk[2]} (control {chk[3]}) > {chk[4]}", ok=r["synergy"] > chk[4],
                            got=f"{r['synergy']} (with {r['value_a_with_b']}, without {r['value_a_without_b']})",
                            unstable=r["unstable"]))
        elif k == "trade_gt":
            t1, t2 = pv.trade(S(chk[1]), S(chk[2])), pv.trade(S(chk[3]), S(chk[4]))
            res.append(dict(check=f"trade {chk[1]}x{chk[2]} better than {chk[3]}x{chk[4]}", ok=t1["gain"] > t2["gain"],
                            got=f"{t1['gain']} vs {t2['gain']}", unstable=t1["unstable"] or t2["unstable"]))
        elif k == "trade_pos":
            t = pv.trade(S(chk[2]), S(chk[3]))
            res.append(dict(check=f"{'White' if chk[1] else 'Black'} gains by trading {chk[2]} for {chk[3]}",
                            ok=t["gain"] > 0, got=t["gain"], unstable=t["unstable"]))
        elif k == "even_trades_mostly_pos":
            ev = [t for t in rep["trades"]["white" if chk[1] else "black"] if t["nominal_gain"] == 0]
            pos = sum(t["gain"] > 0 for t in ev)
            res.append(dict(check="most equal trades gain for the side ahead", ok=pos > len(ev) / 2,
                            got=f"{pos}/{len(ev)} positive", unstable=False))
    return b, pv, rep, res


def main():
    out = sys.argv[1]
    pool = EnginePool(workers=2, cache_path="/tmp/piece_values.sqlite")
    nodes = tuple(int(x) for x in sys.argv[2].split(",")) if len(sys.argv) > 2 else (200_000, 600_000)
    eng = Evaluator(pool, nodes=nodes)
    results = []
    try:
        for c in CASES:
            b, pv, rep, res = run_case(eng, c)
            mpv = PieceValues(eng, b.mirror())
            mpv.warm(max_removed=1)
            sym = []
            for s in pv.pieces():
                v, mv = pv.value(s), mpv.value(chess.square_mirror(s))
                if v and mv:
                    sym.append(abs(v["v"] - mv["v"]))
            results.append(dict(id=c["id"], fen=c["fen"], truth=c["truth"], checks=res, V_white=rep["V_white"], E_white=rep["E_white"],
                                singles=rep["singles"], synergy={k: v[:4] for k, v in rep["synergy"].items()},
                                trades={k: v[:4] for k, v in rep["trades"].items()}, text=describe(rep),
                                symmetry_max_diff=round(max(sym, default=0), 1)))
            print(c["id"], [("OK" if r["ok"] else "FAIL") + ("*" if r["unstable"] else "") + f" {r['got']}" for r in res],
                  "sym", results[-1]["symmetry_max_diff"], flush=True)
            json.dump(results, open(out, "w"), indent=1)
    finally:
        pool.close()


if __name__ == "__main__":
    main()
