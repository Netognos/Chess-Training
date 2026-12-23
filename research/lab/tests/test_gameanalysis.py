"""Engine layer: FEN handling, UCI communication, MultiPV, cache correctness, reproducibility, PGN parsing."""
import pytest
import chess

from lab.gameanalysis import Settings, analyse_game, game_positions

pytestmark = pytest.mark.engine

PGN = """[Event "t"]
[Result "1-0"]

1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
"""


def test_pgn_parsing():
    g, fens, moves = game_positions(PGN)
    assert len(fens) == 8 and moves[-1][0] == "Qxf7#"
    assert chess.Board(fens[-1]).is_checkmate()


def test_game_analysis_end_to_end(pool):
    r = analyse_game(pool, PGN, Settings(nodes=50_000, critical_nodes=100_000))
    assert len(r["plies"]) == 7
    assert r["plies"][-1]["eval_white_after"] == 10_000          # mate on the board
    black_errors = [p for p in r["plies"] if p["mover"] == "black" and p["cls"]]
    assert black_errors, "3...Nf6?? allows mate and must be flagged"
    assert r["eval_graph"][-1] >= 97      # win% is clipped at +-1000 cp like lila


