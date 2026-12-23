"""The vendored Lichess tagger still works with our python-chess version (cases from its own test file)."""
from lab.groundtruth import MATE_CP, themes


def test_fork_cases():
    assert "fork" in themes("0PQep", "6q1/p6p/6p1/4k3/1P2N3/2B2P2/4K1P1/8 b - - 3 43", "e5d5 e4f6 d5c4 f6g8".split(), 800)
    assert "fork" not in themes("6ppA2", "8/p7/1p6/2p5/P6P/2P2Nk1/1r4P1/4R1K1 w - - 1 39", "f3d2 b2d2 h4h5 d2g2".split(), 800)


def test_mate_and_back_rank():
    t = themes("08yJ9", "6k1/1N3ppp/p1p2n2/4p3/1r6/4P1P1/5P1P/3R2K1 b - - 0 29", "b4b7 d1d8 f6e8 d8e8".split(), MATE_CP)
    assert "mateIn2" in t and "backRankMate" in t


def test_attraction():
    t = themes("uf4XN", "r4rk1/pp3pp1/7p/b2Pn3/4N3/6RQ/P4PPP/q1B1R1K1 b - - 8 26", "a5e1 g3g7 g8g7 h3h6 g7g8 e4f6".split(), MATE_CP)
    assert "attraction" in t
