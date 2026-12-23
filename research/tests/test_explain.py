import chess

from cu import explain as XP


def test_line_plan_pawn_runs_and_king_stops_it():
    # White pushes the a-pawn; Black's king walks towards it
    b = chess.Board("8/8/4k3/8/P7/8/8/4K3 w - - 0 1")
    pv = ["a4a5", "e6d6", "a5a6", "d6c7", "a6a7", "c7b7"]
    lp = XP.line_plan(b.fen(), pv)
    assert any("a-pawn runs a4-a7" in f for f in lp["white"]["facts"])
    assert any(f.startswith("the king goes e6-d6-c7-b7") for f in lp["black"]["facts"])


def test_line_plan_rook_behind_passed_pawn():
    b = chess.Board("8/8/4k3/8/P7/8/8/R3K2r w - - 0 1")
    lp = XP.line_plan(b.fen(), ["a1a2", "h1h2", "a4a5"])
    assert not any("goes a1-a1" in f for f in lp["white"]["facts"])


def test_profile_by_eco():
    assert "knight on c6" in XP.profile_for("C99")["idea"] and list(XP.profile_for("C99")["plans"]) == ["White"]
    assert list(XP.profile_for("A85")["plans"]) == ["Black"]
    assert XP.profile_for(None) is None
    # a family by its name, for both sides; a variation with its own text beats the ECO range; "use" borrows a profile
    f = XP.profile_for("A40", "Englund Gambit Complex: Hartlaub-Charlick Gambit")
    assert f["rule"] and set(f["plans"]) == {"White", "Black"}
    assert "c-pawn to open" in XP.profile_for("B21", "Sicilian Defense: Smith-Morra Gambit Accepted")["idea"]
    assert XP.profile_for("B00", "Pirc Defense")["plans"]


