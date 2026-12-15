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
    assert XP.profile_for("C99")["id"] == "ruy"
    assert XP.profile_for("A85")["name"].startswith("Dutch")
    assert XP.profile_for(None) is None


def test_lessons_group_by_cause():
    plies = [dict(ply=1, num="1.", san="e4", color="w", cls="best", fen=chess.STARTING_FEN, uci="e2e4", text=""),
             dict(ply=3, num="2.", san="Qh5", color="w", cls="blunder", loss=30, uci="d1h5", fen=chess.STARTING_FEN,
                  text="Qh5 is a blunder. The problem: Qh5 no longer guards d4: Nd4 lands there.", lines=[])]
    ls = XP.lessons(plies)
    assert ls["white"][0]["cause"] == "guard" and "once" in ls["white"][0]["text"]
