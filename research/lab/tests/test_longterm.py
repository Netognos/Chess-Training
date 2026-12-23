"""Cycle 2: the fair referee for long-term steps and the wording helpers."""
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "lab", "scripts"))

from lab import decide  # noqa: E402

FEN = "r1bqkb1r/pp3ppp/2n1pn2/3p4/3P4/2N1PN2/PP3PPP/R1BQKB1R w KQkq - 0 7"


def _seq(fen, ucis):
    b, out = chess.Board(fen), []
    for u in ucis:
        out.append((b.fen(), u))
        b.push_uci(u)
    return out


def test_step_hit_square_file_break():
    seq = _seq(FEN, ["f3e5"])
    assert decide.step_hit(dict(kind="outpost", square="e5"), seq)
    assert not decide.step_hit(dict(kind="outpost", square="d5"), seq)
    seq = _seq("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", ["a1d1"])
    assert decide.step_hit(dict(kind="file", file="d"), seq)
    seq = _seq(FEN, ["e3e4"])
    assert decide.step_hit(dict(kind="break", to="e4"), seq)
    assert not decide.step_hit(dict(kind="break", to="e5"), seq)


def test_ref_sequences_own_moves_only():
    d = dict(fen=FEN, game_cont=[(chess.Board(FEN).fen(), "f1d3")],
             refs=[dict(pv=["f3e5", "f8d6", "f2f4", "e8g8"])])
    game, eng = decide.ref_sequences(d, chess.WHITE, 10)
    assert [u for _, u in game] == ["f1d3"]
    assert [u for _, u in eng[0]] == ["f3e5", "f2f4"]


def test_fair_verdict_accepts_engine_line():
    d = dict(fen=FEN, game_cont=[(FEN, "f1d3"), (FEN, "a7a6")], refs=[dict(pv=["f3e5", "f8d6"])])
    v = decide.verify_setup(d, [], steps=[dict(step="setup", kind="outpost", square="e5", text="")])
    by = {x["type"]: x for x in v}
    assert by["setup_step:setup"]["verdict"] == "wrong"           # the champion did not play it
    assert by["setup_fair:setup"]["verdict"] == "right"           # a near-equal engine line did


def test_pawn_safe_and_reasons():
    b = chess.Board(FEN)
    assert not decide._pawn_safe(b, chess.E5, chess.WHITE)       # ...f6 can drive a piece away
    b = chess.Board("4k3/8/8/3p4/3P4/8/8/4K3 w - - 0 1")
    assert decide._pawn_safe(b, chess.C5, chess.WHITE)
    assert decide._square_reason(b, chess.C5, chess.WHITE, "knight") == "no enemy pawn can drive it away"


def test_wing_text():
    b = chess.Board("3q2k1/5ppp/8/8/P7/8/5PPP/3Q2K1 w - - 0 1")
    assert decide._wing_text(b, chess.Move.from_uci("a4a5")) == "play on the queenside"
    assert "where the enemy king is" in decide._wing_text(b, chess.Move.from_uci("h2h4"))
    b = chess.Board("6k1/5ppp/8/8/P7/8/5PPP/6K1 w - - 0 1")      # no queens: no attack on the king
    assert decide._wing_text(b, chess.Move.from_uci("h2h4")) == "play on the kingside"


def test_near_lines_tolerance():
    import selfimprove as S
    d = dict(deep=1, root={"1": [dict(wp=60.0, cp=40, mate=None), dict(wp=59.0, cp=32, mate=None),
                                 dict(wp=57.0, cp=20, mate=None), dict(wp=59.5, cp=0, mate=None)]})
    got = S.near_lines(d)
    assert [x["cp"] for x in got] == [40, 32]                     # 2 win% and 30 cp, both needed
