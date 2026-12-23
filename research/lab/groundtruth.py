"""Ground-truth puzzle themes, computed with Lichess's own tagger (third_party/lichess_tagger, AGPL-3.0).

ONLY the evaluator and the dataset builder may import this module. The solver must not (see
tests/test_independence.py): the tagger looks at the known solution, which the solver never sees.
"""
from __future__ import annotations

import os
import sys

import chess
import chess.pgn

_TAGGER = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "third_party", "lichess_tagger"))
if _TAGGER not in sys.path:
    sys.path.insert(0, _TAGGER)

import cook  # noqa: E402  (third_party, AGPL)
from model import Puzzle  # noqa: E402

MATE_CP = 999_999_998  # what lichess-puzzler stores for mate puzzles


def make_puzzle(pid: str, fen: str, moves: list[str], cp: int) -> Puzzle:
    """fen: position BEFORE the opponent's first move (Lichess convention); moves: opponent move + solution."""
    b = chess.Board(fen)
    node = chess.pgn.Game.from_board(b)
    for u in moves:
        node = node.add_main_variation(chess.Move.from_uci(u))
    return Puzzle(pid, node.game(), int(cp))


def themes(pid: str, fen: str, moves: list[str], cp: int) -> list[str]:
    return list(cook.cook(make_puzzle(pid, fen, moves, cp)))
