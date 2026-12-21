"""Phase 1 regression tests: one material truth, threats, opening plans, traps (round 12 error classes)."""
import chess

from cu.material import outcome
from cu.tactic_words import parried_threat, threat_value
from cu.explain import _feasible


def _ucis(fen, sans):
    b = chess.Board(fen)
    out = []
    for s in sans:
        m = b.parse_san(s)
        out.append(m.uci())
        b.push(m)
    return out


def test_queen_trade_wins_nothing():
    # round 12, 22...Qxd4+ 23.Kxd4: an even queen trade is no win for either side
    fen = "r1b2rk1/pp4pp/1q2p3/4Np2/3Q4/3PK3/P4PPP/1R5R b - - 0 22"
    pv = _ucis(fen, ["Qxd4+", "Kxd4", "b6"])
    assert not outcome(fen, pv, chess.WHITE).gain
    assert not outcome(fen, pv, chess.BLACK).gain


def test_recapture_is_not_a_gain_with_base():
    # counted from before the opponent's capture, a recapture wins nothing
    base = chess.Board()
    for m in ["e4", "d5", "exd5"]:
        base.push_san(m)
    fen = base.fen()
    before = chess.Board()
    for m in ["e4", "d5"]:
        before.push_san(m)
    pv = _ucis(fen, ["Qxd5", "Nc3"])
    assert outcome(fen, pv, chess.BLACK).net == 1          # from now: a pawn
    assert not outcome(fen, pv, chess.BLACK, base_fen=before.fen()).gain   # from before the capture: nothing


def test_promotion_named_as_promotion():
    fen = "8/5P2/8/8/8/8/k7/4K3 w - - 0 1"
    oc = outcome(fen, _ucis(fen, ["f8=Q", "Ka1"]), chess.WHITE)
    assert oc.gain and oc.promoted and "promotes" in oc.words() and "wins the queen" not in oc.words()


def test_gain_given_back_at_end_of_line_is_no_gain():
    # White wins a pawn, then the line ends with Black taking it back: not proven
    fen = "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1"
    pv = _ucis(fen, ["exd5", "Kd7", "Kd2", "Kd6", "Kd3", "Kxd5"])
    assert not outcome(fen, pv, chess.WHITE).gain


def test_check_fork_threat_value():
    # Nc2+ forks king and rook: worth the rook
    b = chess.Board("4k3/8/8/8/1n6/8/8/R3K3 b - - 0 1")
    v, what = threat_value(b, b.parse_san("Nc2+"))
    assert v >= 5 and "rook" in what


def test_parried_threat_named():
    # White's Kd1 stops ...Nc2+ forking king and rook
    b = chess.Board("4k3/8/8/8/1n6/8/8/R3K3 w - - 0 1")
    assert parried_threat(b, b.parse_san("Kd2")) is None or "Nc2+" in parried_threat(b, b.parse_san("Kd2"))
    assert "Nc2+" in (parried_threat(b, b.parse_san("Ra2")) or "")


def test_bishop_shut_in_cannot_get_out():
    b = chess.Board()
    for m in "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Nf6 Qe2 e6 Bg5 Be7".split():
        b.push_san(m)
    assert not _feasible("Like the French, but the light-squared bishop gets out to f5/g4 first.", b)
    assert not _feasible("...Bf5, ...e6, ...Nd7: solid development", b)
    b2 = chess.Board()
    for m in "e4 c6 d4 d5 Nc3 dxe4 Nxe4".split():
        b2.push_san(m)
    assert _feasible("the light-squared bishop gets out to f5/g4 first", b2)


def test_new_motifs():
    from cu.tactic_words import motif, guard_left, weakened_squares
    assert "skewers the king" in motif("8/8/q2k4/8/8/8/8/4K2R w - - 0 1", ["h1h6", "d6c5", "h6a6"], chess.WHITE)
    assert "back rank" in motif("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", ["a1a8"], chess.WHITE)
    assert "removes the defender" in motif("6k1/8/5n2/3r4/8/2B5/8/3QK3 w - - 0 1", ["c3f6", "g8f7", "d1d5"], chess.WHITE)
    # a plain recapture is no deflection
    assert motif("3rr3/pq1n1bbk/1pp3pp/3pBp2/PP1P4/2PN1PP1/2Q1R1BP/4R1K1 b - - 3 31",
                 ["g7e5", "d3e5", "d7e5", "e2e5"], chess.BLACK) is None or "deflect" not in motif(
        "3rr3/pq1n1bbk/1pp3pp/3pBp2/PP1P4/2PN1PP1/2Q1R1BP/4R1K1 b - - 3 31", ["g7e5", "d3e5", "d7e5", "e2e5"], chess.BLACK)
    b = chess.Board("rnbqkb1r/pp2pppp/2p2n2/8/3PN3/8/PPP2PPP/R1BQKBNR w KQkq - 1 5")
    assert "stops guarding the pawn on d4" in guard_left(b, b.parse_san("Qe2"))
    b = chess.Board("8/3k3p/r2P2p1/5p2/5K2/3R3P/5PP1/8 b - - 2 42")
    assert [chess.square_name(q) for q in weakened_squares(b, b.parse_san("h6"))] == ["g6"]
