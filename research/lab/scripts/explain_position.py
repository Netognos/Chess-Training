"""Explain the best move of a single position (FEN) with the current understanding pipeline.

Usage: python lab/scripts/explain_position.py --fen "<FEN>" [--move Bd4] [--nodes 1000000]
Prints the facts (JSON) and the rendered text. Used to re-evaluate the old review positions (P1-P6).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402

from cu.engine import EnginePool  # noqa: E402
from lab.knowledge import KnowledgeBase  # noqa: E402
from cu.scoring import win_pct  # noqa: E402
from lab.understand import explain_move, render  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fen", required=True)
    ap.add_argument("--move", help="SAN of the move to explain (default: engine best)")
    ap.add_argument("--nodes", type=int, default=1_000_000)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    b = chess.Board(a.fen)
    kb = KnowledgeBase.load()
    with EnginePool(workers=2) as pool:
        r = pool.analyse([b.fen()], nodes=a.nodes, multipv=5)[0]
        best = chess.Move.from_uci(r.lines[0].pv[0])
        mv = b.parse_san(a.move) if a.move else best
        cls, reasons = None, []
        if mv != best:
            x = b.copy(); x.push(mv)
            r2 = pool.analyse([x.fen()], nodes=a.nodes)[0]
            loss = win_pct(r.lines[0].cp) - win_pct(-r2.best.cp)
            cls = "blunder" if loss >= 15 else "mistake" if loss >= 10 else "inaccuracy" if loss >= 5 else None
            reasons = ["played_not_best"] if cls else []
        p = dict(san=b.san(mv), mover="white" if b.turn else "black", cls=cls, reasons=reasons,
                 best_uci=best.uci(), best_san=b.san(best))
        f = explain_move(pool, kb, [mv], 0, p, nodes=a.nodes, deep=True, start_fen=a.fen)
    top = [dict(san=b.san(chess.Move.from_uci(l.pv[0])), cp=l.cp, mate=l.mate) for l in r.lines]
    if a.json:
        print(json.dumps(dict(top=top, facts=f), indent=1, default=str))
    print("Engine top:", ", ".join(f"{t['san']} {t['cp'] if t['mate'] is None else '#'+str(t['mate'])}" for t in top))
    print(render(f))


if __name__ == "__main__":
    main()
