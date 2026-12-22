"""The long-term notes quote only what really happened later in the game."""
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cu import line_notes as LN, long_view as LV    # noqa: E402


def game(sans: str, fen: str = chess.STARTING_FEN) -> list:
    b, out = chess.Board(fen), []
    for s in sans.split():
        m = b.parse_san(s)
        out.append(dict(fen=b.fen(), uci=m.uci(), san=s, num=f"{b.fullmove_number}{'.' if b.turn else '...'}", color="w" if b.turn else "b",
                        eval=dict(wp=50), eval_after=dict(wp=50), cls="best"))
        b.push(m)
    return out


def test_space_pawn_only_when_it_stays():
    g = "d4 d5 c4 e6 Nc3 Nf6 Nf3 Be7 c5 O-O"
    tail = " e3 b6 Bd3 bxc5 dxc5 Nc6 O-O Rb8 a3 a6 h3 h6 Re1 Re8 Qc2 Bd7 Rb1 Qc8"
    ns = LV.notes(game(g + tail))
    assert not any("c5 the pawn" in t for _, t in ns.values())                 # it was traded off at once
    quiet = " e3 c6 Bd3 Nbd7 O-O Re8 a3 a6 h3 h6 Re1 Nf8 Qc2 Bd7 Rb1 Qc7"
    ns = LV.notes(game(g + quiet))
    assert "from c5 the pawn keeps Black's pieces off b6 and d6" in ns[8][1]


def test_line_notes_read_the_board():
    b = chess.Board("4k3/8/8/3q4/8/8/4N3/4K3 w - - 0 1")
    t, arrows, _ = LN.note(b, b.parse_san("Nc3"))
    assert t == "attacks the queen on d5" and arrows[0]["from"] == "c3" and arrows[0]["to"] == "d5"
    b = chess.Board("6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")
    assert LN.note(b, b.parse_san("Ra8#"))[0] == "mate"
