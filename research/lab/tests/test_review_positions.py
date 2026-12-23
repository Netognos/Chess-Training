"""Regression set: the old review positions (research/review_archive/Explanation_review_sheet_v3.md).

Each test checks the point a human reviewer expects the explanation to make. These are the yardstick for the
understanding layer: a change that loses one of these points is a regression, whatever the puzzle scores say.
"""
import chess
import pytest

from lab.knowledge import KnowledgeBase
from lab.understand import explain_move, render

NODES = 1_000_000

P1 = "6r1/4bk2/r3ppp1/1p2B2p/1P3P1P/p1PB2P1/P4K2/4R3 w - - 2 42"   # Bd4: the bishop is attacked; Bc7 fails to ...Rc6
P2 = "4k2N/4b1p1/1pn1pn1p/2pp1q2/2P2P2/P2PB2P/1P4P1/R2Q1RK1 w - - 3 20"   # won: plan, boxed-in knight h8
P4 = "2r1k1q1/pp5p/4PQ1p/2pp4/7P/2P2N2/PP1NPK2/6R1 b - - 1 22"          # Qf8 stops Rxg8#
P3 = "2kr1b1r/1p3pp1/p1n5/5p1p/P1Nq4/6P1/1PPBQ2P/R3K2R w KQ - 0 18"      # defending: the opponent has the initiative


def explain(pool, fen):
    b = chess.Board(fen)
    r = pool.analyse([fen], nodes=NODES)[0]
    best = chess.Move.from_uci(r.best.pv[0])
    p = dict(san=b.san(best), mover="white" if b.turn else "black", cls=None, reasons=[], best_uci=best.uci(), best_san=b.san(best))
    f = explain_move(pool, KnowledgeBase.load(), [best], 0, p, nodes=NODES, deep=True, start_fen=fen)
    return f, render(f)


@pytest.mark.slow
def test_p1_names_the_attacked_bishop_and_the_real_alternative(pool):
    f, text = explain(pool, P1)
    assert f["san"] == "Bd4"
    assert f["problem"]["kind"] == "threat" and f["problem"]["target"] == "bishop on e5"
    alts = {a["alt"]: a for a in f["alternatives"]}
    assert "Bc7" in alts and "c3" in alts["Bc7"]["outcome"] and "c7" in alts["Bc7"]["outcome"]
    assert "Bxg6+" not in text


@pytest.mark.slow
def test_p2_explains_the_plan_and_the_boxed_knight(pool):
    f, text = explain(pool, P2)
    assert f["plan"] and {"Qa4", "Rf3"} <= set(f["plan"]["equal_moves"])
    assert f["plan"]["outlook"] == "won"
    assert any(bx["unit"] == "knight on h8" for bx in f["plan"]["boxed"])


@pytest.mark.slow
def test_p3_says_it_is_about_defending(pool):
    f, _ = explain(pool, P3)
    assert f["problem"] and f["problem"]["kind"] in ("pressure", "threat")


@pytest.mark.slow
def test_p4_sees_the_mate_threat(pool):
    f, text = explain(pool, P4)
    assert f["problem"]["kind"] == "threat" and f["problem"]["mate"]
    assert "mate" in text
