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
