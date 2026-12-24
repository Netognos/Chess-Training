"""The plan next to the blue arrows: reasons speak of pieces that are on the board, the goal is served by a shown move."""
import os
import re
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cu import follow as F    # noqa: E402
from cu.basics import PN    # noqa: E402

TYPE = {n: t for t, n in PN.items()}


def uci(fen, *sans):
    b, out = chess.Board(fen), []
    for s in sans:
        m = b.parse_san(s)
        out.append(m.uci())
        b.push(m)
    return out


def test_passed_pawn_plan():
    fen = "6k1/8/8/3p4/3P4/P7/5K2/8 b - - 0 1"
    pv = uci(fen, "Kf7", "a4", "Ke6", "a5", "Kd6", "a6", "Kc6", "a7")
    b = chess.Board(fen)
    st, e = F.steps(b, pv, True)
    assert st[0]["path"][0] == chess.A3
    t, _ = F.goal(b, e, pv, True, dict(cp=600), st)
    assert t.startswith("pushing the passed a-pawn")


def test_the_winning_capture_is_shown():
    fen = "6k1/5ppp/8/3n4/8/8/5PPP/3R2K1 b - - 0 1"
    pv = uci(fen, "h6", "Rxd5", "Kh7", "Rd7")
    b = chess.Board(fen)
    w = F.winner(b, pv, True)
    st, e = F.steps(b, pv, True, w)
    assert w[2] == "winning the knight on d5" and any(z.get("win") for z in st)


def test_reasons_name_pieces_that_are_there():
    import glob
    import json
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for f in glob.glob(os.path.join(root, "reviews", "20*.json")):
        for q in json.load(open(f))["plies"]:
            d = q.get("plan_now")
            if not d or "checkmate" in d["goal"]:
                continue
            b = chess.Board(q["fen"])
            b.push(chess.Move.from_uci(q["uci"]))
            for s in d["steps"]:
                for n, sq in re.findall(r"attacks the (?:loose )?(pawn|knight|bishop|rook|queen) on ([a-h][1-8])", s["why"]):
                    assert b.piece_at(chess.parse_square(sq)) == chess.Piece(TYPE[n], b.turn), (q["san"], s)


def test_a_reason_for_both_moves_is_none_and_the_order_is_explained():
    """10.Ne2 or 10.Qh4: both protect d4, but the queen does it without moving the knight back."""
    import chess
    from cu import move_order as MO
    from cu.engine import Line, Result
    fen = "rn1qk2r/pp2ppbp/2p2np1/8/3P4/2NB1R2/PPP3PP/R1B1Q1K1 w kq - 1 10"
    b = chess.Board(fen)
    q = dict(fen=fen, uci="c3e2", san="Ne2", color="w", cls="inaccuracy", loss=8, lines=[], alternatives=[dict(uci="e1h4", san="Qh4", eval=dict(cp=-60, mate=None))])
    b.push_uci("c3e2")
    nx = dict(fen=b.fen(), uci="e8g8", san="O-O", color="b", cls="best", loss=0, lines=[], alternatives=[dict(uci="e8g8", san="O-O", eval=dict(cp=-130, mate=None))])
    assert MO.fits_both(q, "defends the pawn on d4") and not MO.fits_both(q, "attacks the rook on h8")

    class Pool:
        def analyse(self, fens, nodes=0):
            return [Result(f, nodes, 1, [Line(1, -60, None, ["c1e3", "b8d7"])]) if " w " in f else Result(f, nodes, 1, [Line(1, 110, None, ["b8d7"])]) for f in fens]

    MO.test(dict(plies=[q, nx]), Pool(), 1000)
    assert q["order"].startswith("Both Qh4 and Ne2 protect the pawn on d4. With Qh4 first, Ne2 is not needed: after Qh4 O-O, Be3")
    assert [x["name"] for x in q["lines"]] == ["Qh4, and then O-O too", "Qh4 one move later"]


def test_a_mate_that_starts_with_checks_is_seen():
    """28.Qxe8 takes a rook and allows Nf2+ Kg1 Nh3+ Kh1 Qg1+ Rxg1 Nf2#."""
    import chess
    from cu import mates as MT
    b = chess.Board("4r3/pp1npQbk/7B/2p4p/3q2n1/6R1/P5PP/5R1K w - - 0 28")
    bad = {}
    for m in b.legal_moves:
        x = b.copy()
        x.push(m)
        bad[m.uci()] = MT.by_checks(x)
    assert len(bad["f7e8"]) == 7 and bad["f7f2"] and bad["f7e7"] and bad["f7h5"] is None
    x = b.copy()
    x.push_uci("f7e8")
    for m in bad["f7e8"]:
        x.push(m)
    assert x.is_checkmate()
