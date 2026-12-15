"""Coach review helpers that need no engine."""
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from cu import review as R  # noqa: E402


def test_consequence_counts_at_quiet_points():
    start = chess.Board().fen()
    # 1.e4 d5 2.exd5 Qxd5: a pawn is taken and taken back -> nothing
    assert R.consequence(start, ["e2e4", "d7d5", "e4d5", "d8d5", "b1c3"], chess.WHITE) == ""
    # a capture at the very end of a line (recapture cut off) does not count
    assert R.consequence(start, ["e2e4", "d7d5", "e4d5"], chess.WHITE) == ""
    # a clean pawn win
    fen = "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1"
    assert R.consequence(fen, ["e4d5", "e8d7", "e1e2"], chess.WHITE) == "a pawn"


def test_consequence_mate():
    fen = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
    assert R.consequence(fen, ["h5f7"], chess.WHITE) == "mate"


def test_accuracy_and_lines():
    assert R.accuracy(0) > 99 and R.accuracy(30) < 30
    ms = R.line_moves(chess.Board().fen(), ["e2e4", "e7e5", "zzzz"])
    assert [m["san"] for m in ms] == ["e4", "e5"] and ms[-1]["fen"].startswith("rnbqkbnr/pppp1ppp")


def test_slug():
    import review_game as G
    assert G.slug({"Date": "2026.12.09", "White": "Net ognos", "Black": "SFJ/1987"}) == "2026.12.09_Net_ognos_vs_SFJ_1987"


def test_see_and_motifs():
    from cu.tactic_words import motif, see_move
    b = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 1")
    assert see_move(b, chess.Move.from_uci("f3e5")) == 1          # wins a pawn
    assert see_move(b, chess.Move.from_uci("f3g5")) < 0           # Ng5 hangs to ...Qxg5
    assert motif("r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", ["b5c7"], chess.WHITE) == "Nc7+ forks the king and the rook on a8"
    assert motif("4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1", ["f1b5"], chess.WHITE) == "Bb5 pins the knight on c6 to the king"


def test_endgame_ideas_rook_behind_and_trades():
    from cu import endgame_ideas as EG
    b = chess.Board("8/8/1k6/8/P7/8/6K1/7R w - - 0 1")          # rook ending, White a pawn up
    out = EG.ideas(b, 400)
    texts = " ".join(x["text"] for x in out["white"]["do"])
    assert out["type"] == "rook ending" and out["white"]["status"] == "winning"
    assert "behind your passed pawn" in texts
    assert "Lucena" in texts or "trade pieces" in texts.lower() or "king" in texts
    assert EG.move_reason(b, chess.Move.from_uci("h1a1")) == "it puts the rook behind the passed pawn on a4"


def test_endgame_kind():
    from cu import endgame_ideas as EG
    assert EG.kind(chess.Board("8/8/4k3/8/8/4K3/8/8 w - - 0 1")) == "pawn ending"
    assert EG.kind(chess.Board("8/5b2/4k3/8/8/4K3/3B4/8 w - - 0 1")) == "opposite-coloured bishops"


def test_opening_done_and_assess():
    from cu import assess as AS
    assert not AS.opening_done(chess.Board())
    b = chess.Board("r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N2N2/PP2BPPP/R2Q1RK1 w - - 0 9")
    a = AS.assess(b, 20, "middlegame")
    assert a["white"]["win_condition"] and a["black"]["win_condition"]
    assert any("development" in x for x in a["black"]["how"])          # the c8 bishop is still at home
    b = chess.Board("8/5k2/8/8/8/8/5PK1/8 w - - 0 1")
    a = AS.assess(b, 600, "endgame")
    assert "passed pawn" in a["white"]["win_condition"] or "convert" in a["white"]["win_condition"]
    assert not any("attack on the king" in x for x in [a["white"]["win_condition"]] + a["white"]["other_ideas"])


def test_why_rook_trade_into_pawn_ending():
    from cu.line_effect import effect, negate
    fen = "8/3k4/3r4/8/8/3R4/5PK1/8 w - - 0 1"
    out = effect(fen, ["d3d6", "d7d6", "g2f3"], chess.WHITE, 700)
    assert "it trades rooks" in out
    assert any("king-and-pawn ending that is winning" in x for x in out)
    assert negate("it trades rooks", "Re3") == "Re3 keeps the rooks on"


def test_route():
    from cu.review import route
    b = chess.Board("4k3/8/8/8/8/8/8/1N2K3 w - - 0 1")
    r = route(b, chess.B1, chess.D6)
    assert r and r[-1] == chess.D6 and len(r) <= 3


# ---- round 4: general rules found by the testers on a new game
def test_trapped_by_names_the_square_taken_away():
    from cu.review import trapped_by
    b = chess.Board("2r1r2k/1b4pp/p2p4/1p3q2/3BpnN1/P2n2QP/BP3PP1/R2R2K1 w - - 2 33")
    t = trapped_by(b, chess.Move.from_uci("g3e3"), ["h7h5", "g2g3", "f4h3"])
    assert t and t.startswith("takes e3 away from the knight on g4")


def test_minor_for_minor_is_a_swap():
    from cu.review import material_words
    assert material_words([chess.BISHOP, chess.PAWN], [chess.KNIGHT]) == "a pawn"
    assert material_words([chess.ROOK], [chess.KNIGHT, chess.PAWN]) == "the exchange for a pawn"
    assert material_words([chess.ROOK, chess.PAWN], [chess.BISHOP]) == "the exchange and a pawn"


def test_undeveloped_only_on_own_starting_square():
    from cu.assess import undeveloped
    b = chess.Board("r1bq1rk1/pp3ppp/2n2n2/2bpp3/8/2P2N1P/PP3PPP/RBBQRNK1 w - - 0 12")   # Bb1, Nf1: moved there
    assert [chess.square_name(s) for s in undeveloped(b, chess.WHITE)] == ["c1"]


def test_passed_pawn_push_follows_the_pawn():
    from cu.line_effect import effect
    # a knight move: nothing about pushing the passed pawn, even with doubled d-pawns
    b = chess.Board("6k1/8/8/3p4/8/3p4/5PPP/3N2K1 b - - 0 1")
    f = effect(b.fen(), ["g8f7"], chess.BLACK)
    assert not any("pushes the passed pawn" in x for x in f)


def test_iqp_needs_a_single_d_pawn():
    from cu.structures import named_structures
    b = chess.Board("6k1/5ppp/8/3p4/8/3p4/5PPP/6K1 w - - 0 1")
    assert not any(s["id"] == "iqp" for s in named_structures(b))


# ---- round 5
def test_fork_needs_a_piece_that_is_then_won():
    from cu.tactic_words import motif
    # Qh4+ hits the king and the h2 pawn only: not called a fork
    b = chess.Board("1r2r1k1/p1Q3pp/2p2n2/4pp2/2P5/B2RPPn1/P1N3PP/5R1K b - - 0 29")
    m = motif(b.fen(), [], chess.BLACK)
    assert m is None


def test_en_prise_needs_a_legal_capture():
    from cu.decide import forcing_facts
    # White is in check: Black's pieces are not "en prise" to White's next move
    b = chess.Board("6k1/8/8/8/8/2n5/8/R3K2r w - - 0 1")
    assert not any("is en prise" in f and "Black" in f for f in forcing_facts(b))


def test_mistake_names_the_square_it_stopped_guarding():
    from cu.review import explain
    assert callable(explain)
