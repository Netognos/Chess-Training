from cu import main_reason as M


def _q(best, second, after, san="a3", uci="a2a3", short="a3?: it loses a pawn. Better: Kh7."):
    return dict(color="w", san=san, uci=uci, cls="mistake", short=short, eval_after=dict(cp=after),
                alternatives=[dict(san="Kh7", uci="h8h7", eval=dict(cp=best)), dict(san="b3", uci="b2b3", eval=dict(cp=second))])


def _reply(*cps):
    return dict(alternatives=[dict(san=s, uci=u, eval=dict(cp=c)) for (s, u), c in zip((("Re5", "e8e5"), ("h6", "h7h6")), cps)])


def test_one_good_move():
    q = _q(100, -200, -300)
    m = M.measure(q, _reply(-300, -290))
    assert m["main"] == "missed" and M.sentence(q, _reply(-300, -290), m) == "Kh7 was the one good move"


def test_one_answer():
    q, r = _q(50, 45, -300), _reply(-300, 40)
    m = M.measure(q, r)
    assert m["main"] == "answer" and M.sentence(q, r, m) == "Only Re5 punishes it"
    q["uci"] = "e4e5"                                       # taking back is not worth a sentence
    assert M.sentence(q, r, m) == ""


def test_lasting_damage_and_the_sentence_replaces_the_old_words():
    q, r = _q(50, 45, -300), _reply(-300, -290)
    assert M.measure(q, r)["main"] == "move"
    g = dict(plies=[_q(100, -200, -300), dict(color="b", **_reply(-300, -290))])
    M.order(g, []); M.apply(g, [])
    assert g["plies"][0]["short"] == "a3?: it loses a pawn. Kh7 was the one good move."
