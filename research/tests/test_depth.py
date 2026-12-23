"""The piece story (measured part) and the opening comparison."""
import chess

from cu import book as BK
from cu import opening_depth as OD
from cu import piece_story as PS


def clauses(moves, san):
    b = chess.Board()
    for m in moves.split():
        b.push_san(m)
    return [x for _, x in OD.does(b, b.parse_san(san))]


def test_partners_are_men_in_the_way_and_pawns_that_take_squares():
    b = chess.Board("4k3/8/2p4p/8/8/2N5/8/4K3 w - - 0 1")
    assert PS.partners(b, chess.C3) == {chess.C6: "p"}                    # it covers b5 and d5
    b = chess.Board("4k3/3p4/8/8/6b1/8/8/3RK3 w - - 0 1")
    assert PS.partners(b, chess.D1) == {chess.D7: "a"}


def test_what_an_opening_move_does():
    assert clauses("d4 d5", "Bf4")[0] == "brings the bishop out before the e-pawn shuts it in"
    assert "attacks the pawn on e5" in clauses("e4 e5", "Nf3")
    assert any("own c-pawn" in x for x in clauses("d4 d5", "Nc3"))
    assert any("be taken for now" in x for x in clauses("d4 d5", "c4"))
    assert clauses("e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6", "O-O") == ["brings the king to safety and a rook towards the centre"]
    assert clauses("", "a3") == ["brings no piece out and does nothing in the centre"]


def test_capped_counts_are_repaired():
    ms = BK.counted(chess.Board())
    assert ms[0]["san"] == "e4" and ms[0]["games"] > 65535


def test_compare_names_the_main_move_and_a_rarer_one():
    b = chess.Board()
    for m in ("d4", "Nf6"):
        b.push_san(m)
    d = OD.compare(b, "c1f4")
    assert [r["kind"] for r in d["rows"]] == ["main", "second", "played", "rare"] and d["rows"][0]["san"] == "c4"
    t = OD.text(b, d)
    assert "c4" in t[0] and "Bf4" in t[0] and "rarer try" in t[1]
    assert OD.short(dict(san="Bf4", compare=d)).startswith("Bf4: brings the bishop out before the e-pawn shuts it in. A rare choice")
