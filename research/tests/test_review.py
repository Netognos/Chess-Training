"""Coach review helpers that need no engine."""
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from cu import review as R  # noqa: E402


def test_consequence_counts_at_quiet_points():
    start = chess.Board().fen()
    # 1.e4 d5 2.exd5 Qxd5: a pawn is taken and taken back -> nothing
    assert R.consequence(start, ["e2e4", "d7d5", "e4d5", "d8d5", "b1c3"], chess.WHITE) == ""
    # a capture at the very end of a line (recapture cut off) does not count
    assert R.consequence(start, ["e2e4", "d7d5", "e4d5"], chess.WHITE) == ""
    # a clean pawn win
    fen = "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1"
    assert R.consequence(fen, ["e4d5", "e8d7", "e1e2"], chess.WHITE) == "a pawn"


def test_consequence_mate():
    fen = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
    assert R.consequence(fen, ["h5f7"], chess.WHITE) == "mate"


def test_accuracy_and_lines():
    assert R.accuracy(0) > 99 and R.accuracy(30) < 30
    ms = R.line_moves(chess.Board().fen(), ["e2e4", "e7e5", "zzzz"])
    assert [m["san"] for m in ms] == ["e4", "e5"] and ms[-1]["fen"].startswith("rnbqkbnr/pppp1ppp")


def test_slug():
    import review_game as G
    assert G.slug({"Date": "2026.12.09", "White": "Net ognos", "Black": "SFJ/1987"}) == "2026.12.09_Net_ognos_vs_SFJ_1987"
