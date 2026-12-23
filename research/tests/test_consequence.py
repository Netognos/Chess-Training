import ast
import json
import os
import subprocess
import sys

import chess

from cu import positional as P
from cu.consequence import why_reply

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def uci(fen, *sans):
    b, out = chess.Board(fen), []
    for s in sans:
        m = b.parse_san(s)
        out.append(m.uci())
        b.push(m)
    return out


def test_recapture_with_tempo():
    fen = "r2q1rk1/pp3ppp/4pn2/2Pp4/3n2b1/3B1NP1/PP1N1PP1/R2Q1RK1 b - - 0 12"
    assert why_reply(fen, uci(fen, "Nxf3+", "gxf3", "Bh5", "b4")) == "it takes back and attacks the bishop on g4"


def test_pawn_fork_is_named():
    fen = "rnbqk2r/pppp1ppp/3b1n2/8/3PP3/8/PPP2PPP/RNBQKBNR b KQkq - 0 4"
    t = why_reply(fen, uci(fen, "a6", "e5", "Bb4+", "c3", "O-O", "exf6"))
    assert "bishop on d6" in t and "knight on f6" in t and "at the same time" in t


def test_quiet_reply_says_nothing():
    fen = chess.STARTING_FEN
    assert why_reply(fen, uci(fen, "e4", "e5")) == ""


def test_no_race_with_pieces_on_the_board():
    assert P.race("8/6p1/8/8/8/8/1P6/K6k w - - 0 1")
    assert P.race("8/6p1/8/8/8/8/1P5R/K6k w - - 0 1") is None


def test_claims_checker_is_independent_and_catches_a_false_claim(tmp_path):
    tree = ast.parse(open(os.path.join(ROOT, "scripts", "claims_check.py")).read())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {
        n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not any((m or "").split(".")[0] == "cu" for m in mods)
    b = chess.Board("4r1k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1")      # Black, not White, holds the e-file
    p = dict(num="1.", san="h3", uci="h2h3", fen=b.fen(), color="w", short="h3: afterwards White holds the open e-file.")
    b.push_uci("h2h3")
    p["fen_after"] = b.fen()
    f = tmp_path / "g.json"
    f.write_text(json.dumps(dict(plies=[p], coach_view={})))
    out = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "claims_check.py"), "--show", "1", str(f)],
                         capture_output=True, text=True).stdout
    assert "FALSE holds open file" in out


def test_long_run_names_the_side_and_the_move():
    from cu.consequence import long_term
    # after a6 the knight reaches d5 for good; after c6 it never can
    fen = "4k3/pp3p1p/3p2p1/4p3/4P3/2N5/PP3P1P/4K3 b - - 0 1"
    t = long_term(fen, uci(fen, "a6", "Nd5", "Kd7", "Ke2", "Kc6", "Kd3", "b5"), uci(fen, "Kd7", "Ke2", "Kc6", "Kd3", "a6", "a3", "b5"))
    assert t == "lets White's knight settle on d5 (2.Nd5 in the line), where no pawn can chase it"
