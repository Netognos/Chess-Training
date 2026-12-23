"""Fast engine layer: a pool of Stockfish processes, node-limited searches, a persistent position cache.

Design (see docs/engine/fast-analysis.md for the reasoning and the Lichess/fishnet comparison):

* One Stockfish process per worker, Threads=1. On a machine with N cores, N single-threaded engines
  analysing different positions scale almost linearly; one N-threaded engine on one position scales
  worse (search overhead) and is not deterministic.
* Node limits, not time limits: the same settings give the same result on a fast and a slow machine.
* Positions of one game are given to a worker as a contiguous chunk and searched from the LAST
  position to the first, without clearing the hash between them (what fishnet does): the search of an
  earlier position finds the later positions' results in the transposition table.
* Every result is stored in SQLite under (position key, engine id, nodes, multipv). A cached result
  with at least as many nodes and at least as many lines is reused, so shared opening positions and
  re-runs cost nothing.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing as mp
import os
import shutil
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass, field

import chess
import chess.engine

from .scoring import score_to_cp


def find_stockfish() -> str:
    """STOCKFISH env var, else `stockfish` on PATH, else the research build used in this project."""
    for c in (os.environ.get("STOCKFISH"), shutil.which("stockfish"),
              "/home/claude/engines/sf17/src/stockfish"):
        if c and os.path.exists(c):
            return c
    raise FileNotFoundError("No Stockfish binary: set STOCKFISH=/path/to/stockfish")


def position_key(fen: str) -> str:
    """FEN without move counters (transpositions with different counters are the same position)."""
    return " ".join(fen.split(" ")[:4])


@dataclass
class Line:
    rank: int
    cp: int | None          # side to move
    mate: int | None        # side to move
    pv: list[str]
    depth: int = 0

    @property
    def value(self) -> int:
        return score_to_cp(self.cp, self.mate)


@dataclass
class Result:
    fen: str
    nodes: int
    multipv: int
    lines: list[Line] = field(default_factory=list)
    cached: bool = False
    seconds: float = 0.0

    @property
    def best(self) -> Line | None:
        return self.lines[0] if self.lines else None

    def to_json(self) -> str:
        return json.dumps({"lines": [asdict(l) for l in self.lines]})

    @staticmethod
    def from_json(fen: str, nodes: int, multipv: int, s: str) -> "Result":
        d = json.loads(s)
        return Result(fen, nodes, multipv, [Line(**l) for l in d["lines"]], cached=True)


# ---------------------------------------------------------------------------- cache
class Cache:
    """SQLite cache. Thread/process safe enough for one writer at a time (we write from the parent)."""

    def __init__(self, path: str | None):
        self.path = path
        self.lock = threading.Lock()
        self.hits = 0
        self.misses = 0
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            self.db = sqlite3.connect(path, check_same_thread=False)
            self.db.execute("""CREATE TABLE IF NOT EXISTS evals(
                key TEXT, engine TEXT, nodes INTEGER, multipv INTEGER, result TEXT,
                PRIMARY KEY(key, engine, nodes, multipv))""")
            self.db.commit()
        else:
            self.db = None
            self.mem: dict = {}

    def get(self, fen: str, engine_id: str, nodes: int, multipv: int, exact: bool = False) -> Result | None:
        """exact=True (deterministic mode): only a result searched with exactly these nodes and multipv is reused."""
        k = position_key(fen)
        with self.lock:
            if self.db is None:
                for (kk, e, n, m), v in self.mem.items():
                    if kk == k and e == engine_id and (n == nodes and m == multipv if exact else n >= nodes and m >= multipv):
                        self.hits += 1
                        r = Result.from_json(fen, n, m, v)
                        r.lines = r.lines[:multipv]
                        return r
                self.misses += 1
                return None
            if exact:
                row = self.db.execute(
                    "SELECT nodes, multipv, result FROM evals WHERE key=? AND engine=? AND nodes=? AND multipv=?",
                    (k, engine_id, nodes, multipv)).fetchone()
            else:
                row = self.db.execute(
                    "SELECT nodes, multipv, result FROM evals WHERE key=? AND engine=? AND nodes>=? AND multipv>=? "
                    "ORDER BY nodes DESC LIMIT 1", (k, engine_id, nodes, multipv)).fetchone()
        if row:
            self.hits += 1
            r = Result.from_json(fen, row[0], row[1], row[2])
            r.lines = r.lines[:multipv]
            return r
        self.misses += 1
        return None

    def put(self, r: Result, engine_id: str) -> None:
        with self.lock:
            if self.db is None:
                self.mem[(position_key(r.fen), engine_id, r.nodes, r.multipv)] = r.to_json()
                return
            self.db.execute("INSERT OR REPLACE INTO evals VALUES (?,?,?,?,?)",
                            (position_key(r.fen), engine_id, r.nodes, r.multipv, r.to_json()))
            self.db.commit()


# ---------------------------------------------------------------------------- worker process
_ENGINE: chess.engine.SimpleEngine | None = None


def _init_worker(path: str, hash_mb: int) -> None:
    global _ENGINE, _PATH
    _PATH = path
    _ENGINE = chess.engine.SimpleEngine.popen_uci(path)
    _ENGINE.configure({"Threads": 1, "Hash": hash_mb})


def _search_chunk(args) -> list[Result]:
    """Search a list of FENs (one game segment), last to first, keeping the hash between them."""
    fens, nodes, multipv, fresh = args
    if fresh and nodes <= SMALL:
        return _small_chunk(fens, nodes, multipv)
    assert _ENGINE is not None
    out: dict[int, Result] = {}
    game_token = object()
    for i in range(len(fens) - 1, -1, -1):
        fen = fens[i]
        b = chess.Board(fen)
        t0 = time.perf_counter()
        if b.is_game_over():
            out[i] = Result(fen, nodes, multipv, [], seconds=0.0)
            continue
        infos = _ENGINE.analyse(b, chess.engine.Limit(nodes=nodes), multipv=multipv,
                                game=object() if fresh else game_token)
        if isinstance(infos, dict):
            infos = [infos]
        lines = []
        for k, info in enumerate(infos):
            sc = info.get("score")
            if sc is None or not info.get("pv"):
                continue
            rel = sc.relative
            lines.append(Line(rank=k + 1, cp=rel.score(), mate=rel.mate(),
                              pv=[m.uci() for m in info["pv"]], depth=info.get("depth", 0)))
        out[i] = Result(fen, nodes, multipv, lines, seconds=time.perf_counter() - t0)
    return [out[i] for i in range(len(fens))]


_PATH: str | None = None
_RAW = None
_LITTLE = None

CLEAR = 16                                                  # quick evaluations between two resets of the engine
SMALL = 20_000                                              # searches of this size need no large hash table


def _small_chunk(fens: list[str], nodes: int, multipv: int) -> list[Result]:
    """Short searches, each with a cleared engine like the long ones, but with a hash table of 4 MB (clearing 64 MB takes longer than
    the search itself) and without waiting for every answer: about 5 ms instead of 14 ms for 2,500 nodes."""
    global _LITTLE
    import subprocess
    if _LITTLE is None:
        _LITTLE = [subprocess.Popen([_PATH], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1 << 16), 0]
        _LITTLE[0].stdin.write("uci\nsetoption name Hash value 4\n")
    e = _LITTLE[0]
    out: list[Result | None] = [Result(f, nodes, multipv, [], seconds=0.0) if chess.Board(f).is_game_over() else None for f in fens]
    todo = [i for i, r in enumerate(out) if r is None]
    if _LITTLE[1] != multipv:
        e.stdin.write(f"setoption name MultiPV value {multipv}\n")
        _LITTLE[1] = multipv
    for k in range(0, len(todo), 8):                         # small enough never to fill both pipes
        part = todo[k:k + 8]
        e.stdin.write("".join(f"ucinewgame\nposition fen {fens[i]}\ngo nodes {nodes}\n" for i in part))
        e.stdin.flush()
        for i in part:
            t0, best = time.perf_counter(), {}
            while True:
                ln = e.stdout.readline()
                if not ln:
                    _LITTLE = None                          # a new engine for the next call
                    raise RuntimeError(f"the engine stopped at {fens[i]}")
                if ln.startswith("info") and " pv " in ln and " score " in ln:
                    t = ln.split()
                    n = int(t[t.index("multipv") + 1]) if "multipv" in t else 1
                    kind, num = t[t.index("score") + 1], int(t[t.index("score") + 2])
                    best[n] = Line(rank=n, cp=num if kind == "cp" else None, mate=num if kind == "mate" else None, pv=t[t.index("pv") + 1:], depth=int(t[t.index("depth") + 1]))
                elif ln.startswith("bestmove"):
                    break
            out[i] = Result(fens[i], nodes, multipv, [best[n] for n in sorted(best)], seconds=time.perf_counter() - t0)
    return out  # type: ignore[return-value]


def _quick_chunk(args) -> list[int]:
    """Very short searches of many positions, White's view in centipawns (mate = 3000). The engine gets the positions in
    blocks without waiting for each answer, so one position takes about 0.4 ms instead of 2 ms. The engine corrects its
    evaluation by what it learned from the positions before; after hundreds of boards with a piece missing that is wrong by
    pawns (1 in 100 evaluations by more than three). So it is told to forget after every `clear` positions."""
    global _RAW
    import subprocess
    fens, depth, clear = args
    if _RAW is None:
        _RAW = subprocess.Popen([_PATH], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1 << 16)
        _RAW.stdin.write("uci\nsetoption name Hash value 1\n")
    out = []
    for k in range(0, len(fens), 48):                       # small enough never to fill both pipes
        part = fens[k:k + 48]
        _RAW.stdin.write("".join(("ucinewgame\n" if (k + j) % clear == 0 else "") + f"position fen {f}\ngo depth {depth}\n" for j, f in enumerate(part)))
        _RAW.stdin.flush()
        for f in part:
            v = 0
            while True:
                ln = _RAW.stdout.readline()
                if not ln:
                    _RAW = None                             # a new engine for the next call
                    raise RuntimeError(f"the engine stopped during the quick evaluations, at {f}")
                if ln.startswith("info") and " score " in ln:
                    kind, num = ln.split(" score ", 1)[1].split()[:2]
                    v = int(num) if kind == "cp" else 3000 if int(num) > 0 else -3000
                elif ln.startswith("bestmove"):
                    break
            out.append(max(-3000, min(3000, v)) * (1 if f.split()[1] == "w" else -1))
    return out


def quick_here(fens: list[str], depth: int = 1) -> list[int]:
    """The same as EnginePool.quick, in this process (for writing texts without a pool)."""
    global _PATH
    _PATH = _PATH or find_stockfish()
    return _quick_chunk((fens, depth, CLEAR))


# ---------------------------------------------------------------------------- pool
class EnginePool:
    """N single-threaded Stockfish workers plus a shared result cache.

    analyse(fens, nodes, multipv) returns one Result per FEN, in order. Positions that are in the
    cache (same or deeper search) are not searched again; duplicates in the request are searched once.
    """

    def __init__(self, workers: int | None = None, path: str | None = None, hash_mb: int = 64,
                 cache_path: str | None = None, deterministic: bool = True):
        """deterministic=True: every position is searched with a cleared hash (ucinewgame) and only exact cache
        matches are reused, so results do not depend on the number of workers, chunking or cache history
        (the independent audit found 44/95 evals changing between 1 and 2 workers in the hash-sharing mode).
        deterministic=False: fishnet-style hash reuse within a chunk + deeper cache reuse (faster, not reproducible)."""
        self.deterministic = deterministic
        self.path = path or find_stockfish()
        self.workers = workers or max(1, os.cpu_count() or 1)
        self.engine_id = self._engine_id(self.path)
        self.cache = Cache(cache_path)
        ctx = mp.get_context("forkserver" if "forkserver" in mp.get_all_start_methods() else "spawn")
        self.pool = ctx.Pool(self.workers, initializer=_init_worker, initargs=(self.path, hash_mb))
        self.stats = {"searched": 0, "cached": 0, "seconds": 0.0}

    @staticmethod
    def _engine_id(path: str) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()[:16]

    def analyse(self, fens: list[str], nodes: int = 300_000, multipv: int = 1, fresh: bool = False,
                chunk: int | None = None, shared: int = 0) -> list[Result]:
        """shared=k: blocks of k neighbouring positions share one hash table, searched last to first. Much deeper for the
        same nodes, and still the same answer on every machine, because the blocks do not depend on the worker count."""
        t0 = time.perf_counter()
        if shared:
            parts = [fens[i:i + shared] for i in range(0, len(fens), shared)]
            done = self.pool.map(_search_chunk, [(p, nodes, multipv, False) for p in parts], chunksize=1)
            self.stats["searched"] += len(fens)
            self.stats["seconds"] += time.perf_counter() - t0
            return [r for part in done for r in part]
        results: list[Result | None] = [None] * len(fens)
        todo_idx: dict[str, list[int]] = {}
        fresh = fresh or self.deterministic
        for i, f in enumerate(fens):
            c = self.cache.get(f, self.engine_id, nodes, multipv, exact=self.deterministic)
            if c:
                results[i] = c
                self.stats["cached"] += 1
            else:
                todo_idx.setdefault(position_key(f), []).append(i)
        uniq = [fens[idx[0]] for idx in todo_idx.values()]
        if uniq:
            # contiguous chunks (keeps neighbouring plies of a game on one worker for hash reuse)
            n = chunk or max(1, -(-len(uniq) // self.workers))
            parts = [uniq[i:i + n] for i in range(0, len(uniq), n)]
            done = self.pool.map(_search_chunk, [(p, nodes, multipv, fresh) for p in parts])
            flat = [r for part in done for r in part]
            for r in flat:
                self.cache.put(r, self.engine_id)
                for i in todo_idx[position_key(r.fen)]:
                    results[i] = r
            self.stats["searched"] += len(flat)
        self.stats["seconds"] += time.perf_counter() - t0
        return results  # type: ignore[return-value]

    def quick(self, fens: list[str], depth: int = 1, clear: int = CLEAR) -> list[int]:
        """Centipawns from White's view after a very short search (captures are played out), for thousands of positions."""
        parts = [fens[i:i + 192] for i in range(0, len(fens), 192)]        # fixed blocks: independent of the worker count
        return [v for part in self.pool.map(_quick_chunk, [(p, depth, clear) for p in parts], chunksize=1) for v in part]

    def close(self) -> None:
        self.pool.close()
        self.pool.terminate()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
