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

from . import engine as E, fast_board as FB  # noqa: E402

SEARCH = None
LATER = WAIT = None                                         # searches that run while Python goes on (several engines only)


class WebPool:
    """The interface of engine.EnginePool on one engine. Results of a run are kept, so nothing is searched twice."""

    workers, deterministic, engine_id, path = 1, True, "stockfish-web", ""
    own_lists = True

    def __init__(self, *_, **__):
        self.stats = {"searched": 0, "cached": 0, "seconds": 0.0}
        self.mem: dict = {}
        self.later: dict = {}                                 # key of a position -> the list it was asked in beforehand
        self.cache = types.SimpleNamespace(hits=0, misses=0)

    def beforehand(self, fens, nodes, multipv=1):
        """Give the engines something to do while Python thinks: these searches are needed later in any case."""
        if LATER is None:
            return
        ks = {(E.position_key(f), nodes, multipv, False): f for f in fens}
        ks = {k: f for k, f in ks.items() if k not in self.mem and k not in self.later}
        if ks:
            z = [list(ks), list(ks.values()), LATER(json.dumps(list(ks.values())), "nodes", nodes, multipv, 0)]
            self.later.update(dict.fromkeys(ks, z))

    def _fetch(self, z):
        for k in z[0]:
            self.later.pop(k, None)
        self._keep(z[0], z[1], json.loads(WAIT(z[2])))

    def _keep(self, ks, fens, got):
        for k, f, ls in zip(ks, fens, got):
            self.mem[k] = E.Result(f, k[1], k[2], [E.Line(rank=n + 1, cp=x[0], mate=x[1], pv=x[2].split(), depth=x[3]) for n, x in enumerate(ls)])
        self.stats["searched"] += len(ks)

    def analyse(self, fens, nodes=300_000, multipv=1, fresh=False, chunk=None, shared=0):
        _between()
        for f in fens if self.later else []:
            z = self.later.get((E.position_key(f), nodes, multipv, bool(shared)))
            if z:
                self._fetch(z)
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
            self._keep(ks, ask, got)
            for k in ks:
                for i in todo[k]:
                    out[i] = self.mem[k]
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


def start(search, wait=False, later=None) -> None:
    """wait: search gives a JavaScript promise (several engines at once) and Python sleeps until it is ready."""
    global SEARCH, LATER, WAIT
    FB.on()
    if wait:
        from pyodide.ffi import run_sync
        SEARCH = lambda *a: run_sync(search(*a))    # noqa: E731
        LATER, WAIT = later, run_sync
    else:
        SEARCH = search
    E.EnginePool = WebPool
    E.quick_here = quick
    E.find_stockfish = lambda: ""


# ---------- the review in steps: first look, the full text, then the squares of the pieces
S = types.SimpleNamespace(pool=None, data=None, depth="fast", ask=None, tell=None, busy=False)


def _dump(x) -> str:
    return json.dumps(x, separators=(",", ":"))


def _between() -> None:
    """Between two searches of a long step: the squares of the position that somebody is looking at go first."""
    if S.busy or not S.ask or not S.data:
        return
    k = S.ask()
    if k is None or k < 0:
        return
    S.busy = True
    try:
        S.tell(k, squares([k]))
    finally:
        S.busy = False


def _game(pgn: str):
    g = chess.pgn.read_game(io.StringIO(pgn))
    if g is None or not list(g.mainline_moves()):
        raise ValueError("no moves in this game")
    return g


def first(pgn: str) -> str:
    """Evaluations, marks and lines after one short search of every position."""
    from . import review as R
    S.pool, S.data = WebPool(), None
    S.data = R.review_game(_game(pgn), S.pool, 6_000, None, 10, depth="first")
    S.data["web"] = True
    return _dump(S.data)


def text(pgn: str, depth: str = "fast", progress=None, ask=None, tell=None) -> str:
    """The review without the squares of the pieces."""
    from . import review as R, threats
    S.pool, S.depth, S.ask, S.tell = S.pool or WebPool(), depth, ask, tell
    game = _game(pgn)
    beforehand(game, depth)
    try:
        data = R.review_game(game, S.pool, 150_000, progress, 10, depth=depth, grid=False)
        threats.add(data, S.pool, 36_000 if depth != "instant" else 15_000)                          # the orange arrows, with short searches
    finally:
        S.ask = S.tell = None
    data["web"] = True
    S.data = data
    return _dump(data)


def beforehand(game, depth: str) -> None:
    """Searches that the review needs whatever it finds: the threats, the worth of the pieces, the first look at every square."""
    if LATER is None:
        return
    from . import review as R, threats, worth as WO
    b, boards, D = game.board(), [], R.DEPTH[depth]
    boards.append(b.copy(stack=False))
    for m in game.mainline_moves():
        b.push(m)
        boards.append(b.copy(stack=False))
    boards = [chess.Board(x.fen()) for x in boards]
    n = (36_000 if depth != "instant" else 15_000) // 3
    jobs = threats.jobs_of(boards[:-1])
    S.pool.beforehand([x.fen() for _, x, _ in jobs], n)
    S.pool.beforehand([x.fen() for _, _, x in jobs], n)
    S.pool.beforehand(WO.raw_jobs(boards)[0], D["worth"])
    for x in boards:
        S.pool.beforehand(WO.cost_jobs([x])[0], D["costs"])


def warm() -> None:
    """Read every file and load every part once, before the image of the memory is made."""
    import importlib
    from . import book, explain, structures
    here = os.path.dirname(os.path.abspath(__file__))
    for f in sorted(os.listdir(here)):
        if f.endswith(".py") and f not in ("__init__.py", "maia.py"):
            importlib.import_module("cu." + f[:-3])
    book.named()
    explain._profiles()
    explain._profiles("families.yaml")
    structures.load()


def resume(data: str) -> None:
    """A stored review whose squares were not finished."""
    S.pool, S.data = WebPool(), json.loads(data)
    S.depth = (S.data.get("engine") or {}).get("depth") or "fast"


def values() -> str:
    from . import review as R, worth as WO
    return _dump(WO.values(S.data["plies"], S.data["end_fen"], S.pool, R.DEPTH[S.depth]["worth"]))


def squares(ks) -> str:
    from . import review as R, worth as WO
    return _dump(WO.squares(S.data["plies"], S.data["end_fen"], S.pool, R.DEPTH[S.depth]["costs"], list(ks)))


def review(pgn: str, depth: str = "instant", progress=None) -> str:
    """Everything at once."""
    text(pgn, depth, progress)
    for k, z in json.loads(squares(range(len(S.data["plies"]) + 1))).items():
        (S.data["end_map"] if int(k) == len(S.data["plies"]) else S.data["plies"][int(k)]["map"])["mv"] = z
    return _dump(S.data)
