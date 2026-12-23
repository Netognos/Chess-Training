"""Position assessment and forcing facts of the earlier coach."""
import chess


def test_opening_done_and_assess():
    from lab import assess as AS
    assert not AS.opening_done(chess.Board())
    b = chess.Board("r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N2N2/PP2BPPP/R2Q1RK1 w - - 0 9")
    a = AS.assess(b, 20, "middlegame")
    assert a["white"]["win_condition"] and a["black"]["win_condition"]
    assert any("development" in x for x in a["black"]["how"])          # the c8 bishop is still at home
    b = chess.Board("8/5k2/8/8/8/8/5PK1/8 w - - 0 1")
    a = AS.assess(b, 600, "endgame")
    assert "passed pawn" in a["white"]["win_condition"] or "convert" in a["white"]["win_condition"]
    assert not any("attack on the king" in x for x in [a["white"]["win_condition"]] + a["white"]["other_ideas"])


def test_undeveloped_only_on_own_starting_square():
    from lab.assess import undeveloped
    b = chess.Board("r1bq1rk1/pp3ppp/2n2n2/2bpp3/8/2P2N1P/PP3PPP/RBBQRNK1 w - - 0 12")   # Bb1, Nf1: moved there
    assert [chess.square_name(s) for s in undeveloped(b, chess.WHITE)] == ["c1"]


def test_en_prise_needs_a_legal_capture():
    from lab.decide import forcing_facts
    # White is in check: Black's pieces are not "en prise" to White's next move
    b = chess.Board("6k1/8/8/8/8/2n5/8/R3K2r w - - 0 1")
    assert not any("is en prise" in f and "Black" in f for f in forcing_facts(b))


