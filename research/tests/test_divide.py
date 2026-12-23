"""The phase rule against Lichess's own test games (scalachess DividerTest.scala) and against the app's JavaScript version."""
import io
import json
import shutil
import subprocess
from pathlib import Path

import chess
import chess.pgn
import pytest

from cu import divide as D

HERE = Path(__file__).parent
GAMES = json.loads((HERE / "divider_games.json").read_text())["games"]


def boards(moves):
    b = chess.pgn.read_game(io.StringIO(moves)).board()
    out = []
    for m in chess.pgn.read_game(io.StringIO(moves)).mainline_moves():
        out.append(b.copy(stack=False))
        b.push(m)
    return out


@pytest.mark.parametrize("g", GAMES, ids=[g["link"][-14:] for g in GAMES])
def test_lichess_games(g):
    mid, end = D.divide(boards(g["moves"]))
    assert g["middle"][0] <= mid <= g["middle"][1]
    assert end is None if g["end"] is None else g["end"][0] <= end <= g["end"][1]


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_same_as_the_app():
    fens = [[b.fen() for b in boards(g["moves"])] for g in GAMES]
    js = ("import {divide} from './analysis.js'; let s=''; process.stdin.on('data',d=>s+=d);"
          "process.stdin.on('end',()=>console.log(JSON.stringify(JSON.parse(s).map(f=>{const d=divide(f);return [d.mid,d.end]}))))")
    r = subprocess.run(["node", "--input-type=module", "-e", js], input=json.dumps(fens), text=True, capture_output=True, cwd=HERE.parents[1])
    assert r.returncode == 0, r.stderr
    assert [tuple(x) for x in json.loads(r.stdout)] == [D.divide([chess.Board(f) for f in g]) for g in fens]


def test_phase_never_goes_back():
    n = D.names(boards(GAMES[0]["moves"]))
    order = [("opening", "middlegame", "endgame").index(x) for x in n]
    assert order == sorted(order) and set(order) == {0, 1, 2}


def test_no_move_number():
    b = chess.Board()
    b.fullmove_number = 60
    assert D.phase(b) == "opening"
