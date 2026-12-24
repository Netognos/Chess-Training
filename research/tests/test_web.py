import json
import os
import zipfile

import chess

from cu import web

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))


def test_the_package_of_the_app_holds_the_present_coach():
    """After a change in research/cu or knowledge/: python3 tools/build_coach.py"""
    with zipfile.ZipFile(os.path.join(ROOT, "coach", "coach.zip")) as z:
        names = set(z.namelist())
        for n in names:
            if n.startswith(("research/", "knowledge/", "book.js")):
                assert z.read(n) == open(os.path.join(ROOT, n), "rb").read(), n
    for f in os.listdir(os.path.join(ROOT, "research", "cu")):
        assert not f.endswith(".py") or f == "maia.py" or "research/cu/" + f in names, f


def test_pool_of_the_browser(monkeypatch):
    asked = []

    def search(fens, kind, limit, multipv, step):
        fens = json.loads(fens)
        asked.append((kind, len(fens)))
        return json.dumps([50] * len(fens) if kind == "quick" else [[[30, None, "e2e4 e7e5", 12], [None, 3, "d2d4", 11]][:multipv] for _ in fens])

    monkeypatch.setattr(web, "SEARCH", search)
    p, f = web.WebPool(), chess.STARTING_FEN
    r = p.analyse([f, f], 1000, 2)
    assert asked == [("nodes", 1)] and r[0] is r[1] and r[0].lines[0].pv == ["e2e4", "e7e5"] and r[0].lines[1].mate == 3
    p.analyse([f], 1000, 2)
    assert len(asked) == 1                                    # nothing is searched twice
    assert p.quick([f, f.replace(" w ", " b ")]) == [50, -50]


def test_the_board_with_a_memory_is_the_same_board():
    import random
    from cu import fast_board as FB
    rnd, seen = random.Random(3), []
    for _ in range(12):
        b = chess.Board()
        for _ in range(60):
            if b.is_game_over():
                break
            b.push(rnd.choice(list(b.legal_moves)))
            seen.append(b.fen())
    def look(f):
        b = chess.Board(f)
        a = [b.fen(), b.board_fen(), b.status(), sorted(m.uci() for m in b.legal_moves), b.occupied_co[:], b.move_stack[:], b.is_check()]
        m = next(iter(b.legal_moves), None)
        if m:
            b.push(m)                                         # what happens to one board must not reach the memory
            a.append(b.fen())
        return a
    plain = [look(f) for f in seen]
    FB.on()
    try:
        assert [look(f) for f in seen] == plain and [look(f) for f in seen] == plain
        assert chess.Board().fen() == chess.STARTING_FEN and chess.Board(None).fen().startswith("8/8")
    finally:
        FB.off()


def test_searches_in_advance_give_the_same_answers(monkeypatch):
    calls = []

    def later(fens, kind, limit, multipv, step):
        calls.append(len(json.loads(fens)))
        return json.dumps([[[limit, None, "e2e4", 5]] for _ in json.loads(fens)])

    monkeypatch.setattr(web, "LATER", later)
    monkeypatch.setattr(web, "WAIT", lambda x: x)
    monkeypatch.setattr(web, "SEARCH", lambda *a: 1 / 0)
    p, f = web.WebPool(), chess.STARTING_FEN
    p.beforehand([f, f], 2000)
    p.beforehand([f], 2000)
    assert calls == [1] and p.analyse([f], 2000)[0].lines[0].cp == 2000 and not p.later
