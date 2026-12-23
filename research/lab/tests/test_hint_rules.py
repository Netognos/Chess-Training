"""Rules of the idea-without-moves experiments (ml/chessml/hint.py, plan_test.py): no engine needed."""
import os
import sys

import chess

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "ml"))
from chessml.hint import check_hint, check_hint_l2  # noqa: E402
from chessml.plan_test import check_plan  # noqa: E402

B = chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
FIRST = chess.Move.from_uci("d1d8")


def test_level1_rejects_notation_and_first_squares():
    assert check_hint("Play Rd8 mate.", B, FIRST)
    assert check_hint("The square d8 is weak.", B, FIRST)
    assert not check_hint("The enemy king has no flight square on the back rank.", B, FIRST)


def test_level2_rejects_own_units_and_instructions():
    assert check_hint_l2("Your rook decides.", B, FIRST)                      # own unit
    assert check_hint_l2("White's rook decides.", B, FIRST)                   # own unit by colour
    assert check_hint_l2("Look at the unit on d1.", B, FIRST)                 # own unit by square
    assert check_hint_l2("Put pressure on the back rank with check.", B, FIRST)
    assert not check_hint_l2("Black's king is shut in by its own pawns on f7, g7 and h7; the back rank is defenceless.",
                             B, FIRST)


def test_plan_rule_rejects_squares_of_later_moves():
    b = chess.Board("6k1/5ppp/8/8/8/8/5PPP/R2R2K1 w - - 0 1")
    sol = ["d1d8", "g8h8", "a1a8"]  # hypothetical line: the a8 square belongs to a solver move
    assert check_plan("The back rank is weak; a8 is the key square.", b, sol)
    assert not check_plan("The back rank is weak and the king has no escape.", b, sol)
