"""The coach review in the browser (Pyodide): the same code as on a computer, with another way to reach the engine.

coachworker.js loads Python, python-chess and this package, and hands over one function
    search(json list of FENs, kind, nodes or depth, multipv) -> json
that asks Stockfish (WebAssembly) in the same worker and returns when it is done.
"""
from __future__ import annotations

import io
import json
import os
import sys
import types

os.environ["REVIEW_MAIA"] = "0"                             # the model of human moves is too big for a phone
for _n in ("sqlite3", "multiprocessing"):                    # only used by the pool with real processes
    try:
        __import__(_n)
    except ImportError:
        sys.modules[_n] = types.ModuleType(_n)

import chess  # noqa: E402
import chess.pgn  # noqa: E402

from . import engine as E  # noqa: E402

SEARCH = None


class WebPool:
    """The interface of engine.EnginePool on one engine. Results of a run are kept, so nothing is searched twice."""

    workers, deterministic, engine_id, path = 1, True, "stockfish-web", ""

    def __init__(self, *_, **__):
        self.stats = {"searched": 0, "cached": 0, "seconds": 0.0}
        self.mem: dict = {}
        self.cache = types.SimpleNamespace(hits=0, misses=0)

    def analyse(self, fens, nodes=300_000, multipv=1, fresh=False, chunk=None, shared=0):
        out = [None] * len(fens)
        todo: dict = {}
        for i, f in enumerate(fens):
            k = (E.position_key(f), nodes, multipv, bool(shared))
            if k in self.mem:
                out[i] = self.mem[k]
            else:
                todo.setdefault(k, []).append(i)
        ks = list(todo)
        ask = [fens[todo[k][0]] for k in ks]
        if ask:
            step = shared or 0
            got = json.loads(SEARCH(json.dumps(ask), "keep" if shared else "nodes", nodes, multipv, step))
            for k, f, ls in zip(ks, ask, got):
                r = E.Result(f, nodes, multipv, [E.Line(rank=n + 1, cp=x[0], mate=x[1], pv=x[2].split(), depth=x[3]) for n, x in enumerate(ls)])
                self.mem[k] = r
                for i in todo[k]:
                    out[i] = r
            self.stats["searched"] += len(ask)
        return out

    def quick(self, fens, depth=1, clear=E.CLEAR):
        return quick(fens, depth, clear)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


def quick(fens, depth=1, clear=E.CLEAR):
    v = json.loads(SEARCH(json.dumps(list(fens)), "quick", depth, 1, clear))
    return [max(-3000, min(3000, x)) * (1 if f.split()[1] == "w" else -1) for f, x in zip(fens, v)]


def start(search) -> None:
    global SEARCH
    SEARCH = search
    E.EnginePool = WebPool
    E.quick_here = quick
    E.find_stockfish = lambda: ""


def review(pgn: str, depth: str = "instant", progress=None) -> str:
    from . import review as R
    g = chess.pgn.read_game(io.StringIO(pgn))
    if g is None or not list(g.mainline_moves()):
        raise ValueError("no moves in this game")
    POOL = WebPool()
    data = R.review_game(g, POOL, 150_000, progress, 10, depth=depth)
    from . import threats
    threats.add(data, POOL, 36_000 if depth != "instant" else 15_000)                          # the orange arrows, with short searches
    data["web"] = True
    return json.dumps(data, separators=(",", ":"))
