"""Detector unit tests on hand-checked positions (lines given explicitly, no engine)."""
import chess

from lab.concepts import detect_tactics, pawn_facts, structure, det_pawn_lever


def names(fen, line):
    return [e.concept for e in detect_tactics(chess.Board(fen), line.split())]


def test_knight_fork_king_and_rook():
    # White Nc7+ forks Ke8 and Ra8, then takes the rook
    fen = "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1"
    assert "fork" in names(fen, "b5c7 e8d7 c7a8")


def test_back_rank_mate():
    fen = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
    n = names(fen, "a1a8")
    assert "mating-attack" in n and "back-rank" in n


def test_smothered_mate_pattern_detail():
    fen = "6rk/6pp/7N/8/8/8/8/6K1 w - - 0 1"
    ev = detect_tactics(chess.Board(fen), ["h6f7"])
    assert ev and ev[0].concept == "mating-attack" and "smothered" in ev[0].detail


def test_pin_created_and_exploited():
    # Bb5 pins the c6 knight to the e8 king, then the pinned knight is taken
    fen = "4k3/p7/2n5/8/8/8/8/4KB2 w - - 0 1"
    assert "pin" in names(fen, "f1b5 a7a6 b5c6")


def test_incidental_pin_not_claimed():
    # a pin that plays no role in the line is not reported
    fen = "4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1"
    assert "pin" not in names(fen, "f1b5 e8d7")


def test_promotion():
    fen = "8/P6k/8/8/8/8/8/K7 w - - 0 1"
    assert "promotion-tactic" in names(fen, "a7a8q")


def test_hanging_piece_capture():
    fen = "4k3/8/8/3q4/8/8/8/3QK3 w - - 0 1"
    assert "hanging-piece" in names(fen, "d1d5")


def test_no_fork_when_targets_defended_and_equal():
    # knight attacks two defended knights: not a fork
    fen = "4k3/8/2n1n3/8/3N4/8/8/4K3 w - - 0 1"
    assert "fork" not in names(fen, "d4b5 e8d7")


def test_pawn_facts_isolated_and_passed():
    b = chess.Board("4k3/8/8/8/3P4/8/P5P1/4K3 w - - 0 1")
    pf = pawn_facts(b, chess.WHITE)
    assert {chess.square_name(s) for s in pf["isolated"]} == {"a2", "d4", "g2"}
    assert len(pf["passed"]) == 3


def test_pawn_lever():
    b = chess.Board("4k3/8/8/1p6/8/P7/8/4K3 w - - 0 1")
    assert det_pawn_lever(b, chess.Move.from_uci("a3a4")) is not None


def test_detectors_raise_no_errors_on_sample():
    import lab.concepts as C
    C.DETECTOR_ERRORS.clear()
    names("r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", "b5c7 e8d7 c7a8")
    names("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "a1a8")
    assert C.DETECTOR_ERRORS == []


def test_no_quiet_move_when_in_check():
    fen = "4k3/8/8/8/8/8/3q4/R3K3 w - - 0 1"
    assert "quiet-move" not in names(fen, "e1d2")


def test_ray_beyond_only_the_far_side():
    from lab.concepts import ray_beyond
    # rook c6 looking at c7: only c8 lies behind c7 (c4..c1 are on the other side of the rook)
    assert [chess.square_name(x) for x in ray_beyond(chess.C6, chess.C7)] == ["c8"]
