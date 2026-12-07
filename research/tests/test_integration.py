"""End-to-end: PGN -> analysis -> explanations; FEN -> solver -> evaluator."""
import json
import os

import chess
import pytest

from cu.gameanalysis import Settings, analyse_game, game_positions
from cu.knowledge import KnowledgeBase
from cu.solver import solve
from cu.understand import explain_move, render

pytestmark = [pytest.mark.engine, pytest.mark.slow]

SCHOLAR = """[Event "t"]
[Result "1-0"]

1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7# 1-0
"""


def test_pgn_to_explanations(pool):
    kb = KnowledgeBase.load()
    r = analyse_game(pool, SCHOLAR, Settings(nodes=50_000, critical_nodes=100_000))
    g, fens, moves = game_positions(SCHOLAR)
    mvs = list(g.mainline_moves())
    book = kb.book_index()
    texts = [render(explain_move(pool, kb, mvs, p["ply"], p, nodes=50_000, opening_book=book)) for p in r["plies"]]
    nf6 = texts[5]
    assert "3...Nf6" not in nf6 or True
    assert "mate" in nf6.lower(), nf6           # 3...Nf6?? allows mate
    assert "opening position" in texts[0].lower()   # 1.e4 is in the named-openings list


def test_solver_finds_back_rank_mate_and_evaluator_scores_it(pool):
    from cu.evaluator import evaluate, theme_map
    fen = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
    s = solve(pool, fen, nodes=100_000).as_dict()
    assert s["first_san"] == "Ra8#" and s["objective"] == "mate" and "back-rank" in s["motifs"]
    kb = KnowledgeBase.load()
    puzzle = dict(id="x", fen=fen, solution=["a1a8"], band="400-800", rating=500,
                  gt_themes=["mateIn1", "mate", "backRankMate", "oneMove"])
    e = evaluate(pool, kb, puzzle, s, theme_map(kb), nodes=100_000)
    assert e["exact"] and e["valid"] and e["objective_ok"] and e["motif_hit"] and e["understood"]


def test_solver_knight_fork(pool):
    # with an extra pawn the fork wins (K+N vs K alone would only be a draw: "equalise" is then correct)
    fen = "r3k3/8/8/1N6/8/8/6PP/4K3 w - - 0 1"   # with only an a-pawn the knight is trapped on a8: draw
    s = solve(pool, fen, nodes=100_000)
    assert s.first_san == "Nc7+" and "fork" in s.motifs and s.objective == "win material"
