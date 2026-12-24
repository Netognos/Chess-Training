"""cu/how.py: what is needed for a plan is counted on the board."""
import chess

from cu import how as H


def text(fen, c=True, **k):
    b = chess.Board(fen)
    r = H.rows(b, None, True, **k)[c]
    return {x["k"]: x["t"] for x in r}


def test_king_and_pawn():
    t = text("8/8/3k4/6K1/8/5P2/8/8 w - - 0 1")
    assert "key squares are e5, f5 and g5" in t["Plan"] and "king on g5 is already there" in t["Plan"]
    assert "too late" in text("8/8/3k4/6K1/8/5P2/8/8 w - - 0 1", False)["Watch out"]
    assert "simply run" in text("7k/8/8/P7/8/8/8/K7 w - - 0 1")["Plan"]


def test_key_squares():
    n = chess.SQUARE_NAMES
    assert [n[q] for q in H.key_squares(chess.E4, True)] == ["d6", "e6", "f6"]
    assert [n[q] for q in H.key_squares(chess.E5, False)] == ["d3", "e3", "f3"]
    assert [n[q] for q in H.key_squares(chess.A2, True)] == ["b7", "b8"]


def test_the_majority_is_the_real_one():
    t = text("6k1/pp4pp/4p3/5p2/8/3P4/P4PPP/6K1 b - - 0 1", False)["Plan"]
    assert "queenside" in t and "b-pawn goes first" in t
