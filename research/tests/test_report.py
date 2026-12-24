"""One real game through the whole report (instant setting): no part may fail silently, and the texts must be true."""
import glob
import importlib.util
import os
from pathlib import Path

import chess
import pytest

pytestmark = pytest.mark.engine
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def game(pool):
    os.environ.setdefault("STOCKFISH", pool.path)
    from cu.review import review_pgn
    return review_pgn(open(sorted(glob.glob(str(ROOT / "games" / "*.pgn")))[0]).read(), depth="instant", pool=pool)[0]


def test_no_part_failed(game):
    assert not {k: v for k, v in game.items() if "error" in k}
    assert not [k for q in game["plies"] for k in q if "error" in k]


def test_phases_are_the_ones_of_lichess(game):
    from cu import divide as D
    bs = [chess.Board(q["fen"]) for q in game["plies"]]
    mid, end = D.divide(bs)
    assert game["phase_start"]["middlegame"] == mid and [q["phase"] for q in game["plies"]] == D.names(bs)


def test_big_lines_for_both_sides(game):
    cards = {c["phase"]: c for c in game["briefing"]}
    c = cards["middlegame"]
    assert c["ply"] >= game["phase_start"]["middlegame"] and c["structure"]["text"] and c["stand"]
    for sd in ("white", "black"):
        ks = [r["k"] for r in c["sides"][sd]]
        assert ("Where to play" in ks or "Plan" in ks) and "Next moves" in ks


def test_every_fact_is_on_the_board(game, tmp_path):
    import json
    import subprocess
    import sys
    f = tmp_path / "g.json"
    f.write_text(json.dumps(game))
    r = subprocess.run([sys.executable, str(ROOT / "research" / "scripts" / "briefing_check.py"), str(f)], capture_output=True, text=True)
    assert r.returncode == 0 and " 0 false" in r.stdout, r.stdout + r.stderr


def test_story_and_text_report(game, tmp_path, capsys):
    import json
    import sys
    v = game["coach_view"]
    assert [p["phase"] for p in v["phases"]][0] == "opening" and all(p["lines"] for p in v["phases"])
    f = tmp_path / "g.json"
    f.write_text(json.dumps(game))
    sp = importlib.util.spec_from_file_location("rt", ROOT / "research" / "scripts" / "review_text.py")
    rt = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(rt)
    old, sys.argv = sys.argv, ["review_text.py", str(f)]
    try:
        rt.main()
    finally:
        sys.argv = old
    t = capsys.readouterr().out
    assert "The middlegame starts here" in t and "The story of the game" in t


def test_the_viewer_gets_what_it_needs(game):
    q = game["plies"][20]
    assert set(q["map"]) >= {"v", "m"} and all(len(r) == 64 for r in q["map"]["m"].values())
    b = chess.Board(q["fen"])
    for s, row in q["map"]["m"].items():
        assert b.piece_at(chess.parse_square(s)) and all(ch == "." or b.piece_at(i) is None for i, ch in enumerate(row))
