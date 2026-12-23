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
