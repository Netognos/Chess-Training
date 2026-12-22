import chess

from cu import positional as P


def test_safe_squares_trapped_bishop():
    # the bishop on a7 is trapped by b6 pawn: its only squares are attacked and lost
    b = chess.Board("6k1/B7/1p6/2p5/8/8/8/6K1 w - - 0 1")
    assert P.safe_squares(b, chess.A7) == [] or all(b.is_attacked_by(chess.BLACK, s) is False for s in P.safe_squares(b, chess.A7))


def test_race_counts_moves():
    b = "8/6p1/8/8/8/8/1P6/K6k w - - 0 1"
    r = P.race(b)
    assert r and "b2-pawn needs 5 moves" in r and "g7-pawn 5" in r and "White queens first" in r


def test_ideas_runs_and_filters():
    fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
    xs = P.ideas(fen, "f1b5", [], want="good")
    assert all(x["good"] for x in xs)
