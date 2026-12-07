from cu.scoring import MATE_CP, classify, move_accuracy, score_to_cp, win_pct


def test_win_pct_symmetry_and_range():
    assert abs(win_pct(0) - 50) < 1e-9
    assert abs(win_pct(300) + win_pct(-300) - 100) < 1e-9
    assert 0 <= win_pct(-5000) < win_pct(5000) <= 100


def test_win_pct_matches_lichess_constant():
    # lila: 50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1); +100 cp is about 59.1%
    assert abs(win_pct(100) - 59.1) < 0.1


def test_mate_mapping_like_engine_js():
    assert score_to_cp(None, 3) == MATE_CP - 3
    assert score_to_cp(None, -2) == -MATE_CP + 2
    assert score_to_cp(None, 0) == -MATE_CP
    assert score_to_cp(55, None) == 55


def test_classify_thresholds_like_analysis_js():
    assert classify(4.9) is None
    assert classify(5) == "inaccuracy"
    assert classify(10) == "mistake"
    assert classify(15) == "blunder"


def test_accuracy_monotone():
    assert move_accuracy(60, 60) > 99
    assert move_accuracy(60, 40) < move_accuracy(60, 55)
