"""Game review prototype: find the mistakes in a game and explain each one.

usage: python scripts/game_review.py --modern PATH [--pgn FILE] [--side white|black|both] --out review.md
Without --pgn a club-level game is generated (engine with deliberate inaccuracies).
"""
import argparse
import io
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402
import chess.pgn  # noqa: E402

from nnue_explain.coach import why_not  # noqa: E402
from nnue_explain.engines import ModernEngine  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--modern", required=True)
ap.add_argument("--pgn")
ap.add_argument("--side", default="both")
ap.add_argument("--out", required=True)
ap.add_argument("--threshold", type=int, default=100)
a = ap.parse_args()
eng = ModernEngine(a.modern)


def club_game(seed=5, plies=70):
    rng = random.Random(seed)
    b = chess.Board()
    g = chess.pgn.Game()
    g.headers.update({"White": "Club player A", "Black": "Club player B", "Event": "generated"})
    node = g
    for ply in range(plies):
        if b.is_game_over():
            break
        ls = eng.search(b.fen(), nodes=20_000, multipv=5)
        if ply < 6:
            mv = rng.choice(ls[:3]).move
        else:
            # mostly reasonable, sometimes a 'human' slip within 250 cp
            pool = [l for l in ls if ls[0].score_cp_stm - l.score_cp_stm <= (250 if rng.random() < 0.15 else 40)]
            mv = rng.choice(pool).move
        m = chess.Move.from_uci(mv)
        b.push(m)
        node = node.add_variation(m)
    g.headers["Result"] = b.result(claim_draw=True)
    return g


game = chess.pgn.read_game(open(a.pgn)) if a.pgn else club_game()
board = game.board()
lines = ["# Game review", "", "```", str(game.mainline_moves()) if False else game.board().variation_san(list(game.mainline_moves())), "```", ""]
prev = eng.search(board.fen(), nodes=400_000)[0].score_cp_stm
n_mistakes = 0
for ply, mv in enumerate(game.mainline_moves()):
    side = "white" if board.turn else "black"
    fen = board.fen()
    san = board.san(mv)
    board.push(mv)
    if board.is_game_over():
        break
    after = -eng.search(board.fen(), nodes=400_000)[0].score_cp_stm      # from the mover's view
    drop = prev - after
    if drop >= a.threshold and a.side in ("both", side) and abs(prev) < 800:
        n_mistakes += 1
        num = f"{ply // 2 + 1}{'.' if side == 'white' else '...'}"
        lines += [f"## {num} {san}? ({side}, loses {drop} cp: {prev:+d} -> {after:+d})", "",
                  f"Board: https://lichess.org/analysis/standard/{fen.replace(' ', '_')}", "", "```",
                  why_not(eng, fen, san, nodes=800_000), "```", ""]
        print("mistake", num, san, drop, flush=True)
    prev = -after if True else after       # next mover's view
with open(a.out, "w") as fh:
    fh.write("\n".join(lines))
print("mistakes:", n_mistakes)
eng.close()
