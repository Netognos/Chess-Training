"""The last truth check: what the board, the evaluation or the game contradicts does not reach the reader."""
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cu import gates as G    # noqa: E402

FEN = "4k3/8/8/3n4/8/8/3R4/4K3 b - - 0 1"


def ply(fen, san, **k):
    b = chess.Board(fen)
    m = b.parse_san(san)
    return dict(dict(fen=fen, san=san, uci=m.uci(), color="w" if b.turn else "b", num="1.", cls="good", alternatives=[]), **k)


def test_wins_needs_the_evaluation():
    q = ply(FEN, "Ke7", eval_after=dict(cp=-20), alternatives=[dict(san="Nf4", eval=dict(cp=-60))])
    assert "clearly better" in G.wins(q, "Ke7?: it misses Nf4, which wins the queen.")
    q = ply(FEN, "Ke7", eval_after=dict(cp=900), alternatives=[dict(san="Nf4", eval=dict(cp=-60))])
    assert "wins the queen" in G.wins(q, "Ke7?: it misses Nf4, which wins the queen.")


def test_an_old_attack_is_no_new_attack():
    q = ply("4k3/8/8/3n4/8/8/3R4/4K3 w - - 0 1", "Ke2")
    assert G.attacks(q, "Ke2: attacks the knight on d5.") == "Ke2."


def test_a_piece_left_to_be_taken():
    q = ply("4k3/8/8/3n4/8/8/3R4/4K3 b - - 0 1", "Ke7")
    assert G.dropped(q) is None                       # it was attacked before the move already
    q = ply("4k3/8/5n2/8/8/8/3R4/4K3 b - - 0 1", "Nd5")
    assert G.dropped(q)[1] == "leaves the knight on d5 to be taken"


def test_same_reply_is_no_reason():
    mv = lambda u, s: dict(uci=u, san=s)
    q = ply(FEN, "Ke7", lines=[dict(kind="refutation", moves=[mv("e8e7", "Ke7"), mv("d2d5", "Rxd5")]),
                               dict(kind="best", moves=[mv("e8f7", "Kf7"), mv("d2d5", "Rxd5")])])
    assert G.same_reply(q, "Ke7?: it allows Rxd5; Kf7 was better.") == "Ke7?: Kf7 was better."
