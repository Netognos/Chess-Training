from cu import main_reason as M


def _q(best, second, after, san="a3", uci="a2a3", short="a3?: it loses a pawn. Better: Kh7."):
    return dict(color="w", san=san, uci=uci, cls="mistake", short=short, eval_after=dict(cp=after),
                alternatives=[dict(san="Kh7", uci="h8h7", eval=dict(cp=best)), dict(san="b3", uci="b2b3", eval=dict(cp=second))])


def _reply(*cps):
    return dict(fen="4r2k/7p/8/8/8/8/8/K7 b - - 0 1", alternatives=[dict(san=s, uci=u, eval=dict(cp=c)) for (s, u), c in zip((("Re5", "e8e5"), ("h6", "h7h6")), cps)])


def test_one_good_move():
    q = _q(100, -200, -300)
    m = M.measure(q, _reply(-300, -290))
    assert m["main"] == "missed" and M.sentence(q, _reply(-300, -290), m) == "Kh7 was the one good move"


def test_one_answer():
    q, r = _q(50, 45, -300), _reply(-300, 40)
    m = M.measure(q, r)
    assert m["main"] == "answer" and M.sentence(q, r, m).startswith("Only Re5 punishes it")
    q["uci"] = "e4e5"                                       # taking back is not worth a sentence
    assert M.sentence(q, r, m) == ""


def test_lasting_damage_and_the_sentence_replaces_the_old_words():
    q, r = _q(50, 45, -300), _reply(-300, -290)
    assert M.measure(q, r)["main"] == "move"
    g = dict(plies=[_q(100, -200, -300), dict(color="b", **_reply(-300, -290))])
    M.order(g, []); M.apply(g, [])
    assert g["plies"][0]["short"] == "a3?: it loses a pawn. Kh7 was the one good move."


def test_a_piece_left_in_a_decided_game_is_named():
    q = dict(color="w", san="Nh4", uci="f3h4", cls="good", short="Nh4.", fen="3qk3/8/8/8/8/5N2/8/4K3 w - - 0 1", eval_after=dict(cp=-900),
             alternatives=[dict(san="Kf1", uci="e1f1", eval=dict(cp=-600), moves=[dict(uci="e1f1")])])
    nx = dict(fen="3qk3/8/8/8/7N/8/8/4K3 b - - 1 1", alternatives=[dict(san="Qxh4+", uci="d8h4", eval=dict(cp=-900), moves=[dict(uci="d8h4"), dict(uci="e1d1")])])
    assert M.quiet_loss(q, nx).startswith("It leaves the knight on h4: Qxh4+ takes it")
