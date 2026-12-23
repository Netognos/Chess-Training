"""Patterns behind mistakes, opening ideas and the one story of a game."""
import chess

from cu import opening_ideas as OI
from cu import patterns as PT


def ideas(line, san):
    b = chess.Board()
    for m in line.split():
        b.push_san(m)
    return {k: t for k, t, _ in OI.ideas(b, b.parse_san(san))}


def test_fork_back_rank_and_pin():
    k, t, _ = PT.detect("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", ["d5c7", "e8d8", "c7a8"], True)
    assert k == "fork" and "the king" in t and "rook on a8" in t
    k, t, _ = PT.detect("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1", ["a1a8"], True)
    assert k == "backrank" and "f7, g7 and h7" in t
    k, t, _ = PT.detect("4k3/3n4/2p5/1B1P4/8/8/8/4K2R w - - 0 1", ["d5c6", "e8e7", "c6d7"], True)
    assert k in ("loose", "count")


def test_opening_ideas():
    assert "f7" in ideas("e4 e5 Nf3 Nc6 Bc4 Nf6", "Ng5")["weak"]
    assert "knight on c6" in ideas("e4 e5 Nf3 Nc6", "Bb5")["holder"]
    assert "holder" not in ideas("e4 e5 Nf3 Nc6 Bb5 a6", "Ba4")
    assert "challenge" in ideas("d4 d5", "c4")
    assert "sidepawn" in ideas("e4", "c5")
    assert "duo" in ideas("e4 e6", "d4") and "duo" not in ideas("e4 c5 Nf3 d6", "d4")
    assert "shutline" in ideas("e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5", "d5")
