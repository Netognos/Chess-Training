from lab.checker import check

FACTS = [
    dict(id="F1", text="White to move is slightly worse. Engine candidates in order: Bd4, Bc7.", moves=["Bd4", "Bc7"],
         squares=["e5", "d4", "c7"], lines=[], tags=["standing"]),
    dict(id="F4", text="If White passed, the opponent would play 42... fxe5 43. fxe5, and White would give a bishop for a "
         "pawn. The bishop on e5 is attacked by the pawn on f6.", lines=["42... fxe5 43. fxe5"], moves=["fxe5"],
         squares=["e5", "f6"], tags=["threat"]),
    dict(id="F5", text="After Bc7, White is clearly worse. The reply Rc6 attacks the pawn on c3 and the bishop on c7 at once.",
         lines=["42. Bc7 Rc6 43. Ba5 Rxc3"], moves=["Bc7", "Rc6", "Ba5", "Rxc3"], squares=["c3", "c7", "c6"],
         tags=["double-attack"]),
]


def test_good_note_passes():
    note = ("The bishop on e5 is attacked by the pawn on f6, and doing nothing gives a bishop for a pawn [F4]. "
            "Bd4 is the engine's choice [F1]. Bc7 fails because the reply Rc6 attacks the pawn on c3 and the bishop on c7 at once [F5].")
    assert check(note, FACTS) == []


def test_each_rule_fires():
    rules = lambda n: {v["rule"] for v in check(n, FACTS)}  # noqa: E731
    assert rules("Bd4 is best.") == {"R1"}
    assert rules("Bd4 is best [F9].") == {"R2"}
    assert rules("After Bd4 White plays Kd2 [F1].") == {"R3"}
    assert rules("The knight on g7 is weak [F1].") == {"R4"}
    assert rules("Bc7 is a skewer [F5].") == {"R5"}
    assert rules("Bd4 keeps a +0.5 edge [F1].") == {"R6"}
    assert rules("White is winning [F1].") == {"R7"}
