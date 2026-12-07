"""Engine access layer.

Two engines, both talked to over UCI:

* ``ModernEngine``  - Stockfish 17.1 with the activation patch (engine_patch/).
  Gives: search (score, PV, MultiPV), static NNUE eval, and the internal
  activations of the big network via the custom ``acts`` command.
* ``ClassicalEngine`` - Stockfish 15.1 with ``Use NNUE = false``.
  Gives: the handcrafted evaluation broken down per term (``eval`` command).

Conventions (important - most interpretation bugs come from sign errors):
* Everything returned by this module is tagged with its perspective.
* ``*_stm``   = from the side to move's point of view.
* ``*_white`` = from White's point of view.
* Scores are centipawns (cp). Mate scores are converted to +/-MATE_CP.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
from dataclasses import dataclass, field

import chess
import chess.engine

MATE_CP = 10_000


# ----------------------------------------------------------------------------
# Low level: a persistent raw UCI process (needed for non-standard commands)
# ----------------------------------------------------------------------------
class RawUCI:
    def __init__(self, path: str, options: dict[str, str | int | bool] | None = None):
        self.path = path
        self.p = subprocess.Popen(
            [path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1,
        )
        self.lock = threading.Lock()
        self.send("uci")
        self.id_name = ""
        for line in self._read_until(lambda l: l == "uciok"):
            if line.startswith("id name"):
                self.id_name = line[8:].strip()
        for k, v in (options or {}).items():
            if isinstance(v, bool):
                v = "true" if v else "false"
            self.send(f"setoption name {k} value {v}")
        self.send("isready")
        list(self._read_until(lambda l: l == "readyok"))

    def send(self, cmd: str) -> None:
        assert self.p.stdin is not None
        self.p.stdin.write(cmd + "\n")
        self.p.stdin.flush()

    def _read_until(self, stop):
        assert self.p.stdout is not None
        while True:
            line = self.p.stdout.readline()
            if line == "":
                raise RuntimeError(f"engine {self.path} closed unexpectedly")
            line = line.rstrip("\n")
            yield line
            if stop(line):
                return

    def close(self) -> None:
        try:
            self.send("quit")
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


# ----------------------------------------------------------------------------
# Data containers
# ----------------------------------------------------------------------------
@dataclass
class Activations:
    fen: str
    stm: str                 # 'w' or 'b'
    bucket: int              # layer-stack bucket = (piece_count - 1) // 4
    psqt: int                # internal units, stm perspective
    positional: int          # internal units, stm perspective
    nnue_cp_stm: int         # NNUE eval in cp, side-to-move perspective
    l1: list[int]            # 3072 transformed features: [stm half (1536) | other half (1536)]
    fc0: list[int]           # 16 = 15 hidden + 1 direct-forward output
    l2: list[int]            # 30 = SqrClippedReLU(15) ++ ClippedReLU(15)
    fc1: list[int]           # 32 pre-activation
    ac1: list[int]           # 32 post-ClippedReLU (input to the final neuron)

    @property
    def nnue_cp_white(self) -> int:
        return self.nnue_cp_stm if self.stm == "w" else -self.nnue_cp_stm


@dataclass
class ClassicalTrace:
    fen: str
    terms: dict[str, dict[str, float | None]]  # term -> {w_mg,w_eg,b_mg,b_eg,t_mg,t_eg}
    classical_white: float | None               # pawns, White perspective
    final_white: float | None
    in_check: bool = False


@dataclass
class SearchLine:
    rank: int
    move: str                # UCI
    score_cp_stm: int        # side to move at the searched position
    mate: int | None
    depth: int
    nodes: int
    pv: list[str] = field(default_factory=list)


# ----------------------------------------------------------------------------
# Modern engine (patched SF 17.1)
# ----------------------------------------------------------------------------
class ModernEngine:
    def __init__(self, path: str, threads: int = 1, hash_mb: int = 128):
        # Threads=1 + fixed node limits => deterministic, reproducible searches.
        self.opts = {"Threads": threads, "Hash": hash_mb}
        self.raw = RawUCI(path, self.opts)
        self.uci = chess.engine.SimpleEngine.popen_uci(path)
        self.uci.configure(self.opts)
        self.version = self.raw.id_name

    # -- internal activations -------------------------------------------------
    def activations(self, fen: str) -> Activations:
        with self.raw.lock:
            self.raw.send(f"position fen {fen}")
            self.raw.send("acts")
            line = ""
            for line in self.raw._read_until(lambda l: l.startswith("{")):
                pass
        d = json.loads(line)
        return Activations(
            fen=d["fen"], stm=d["stm"], bucket=d["bucket"], psqt=d["psqt"],
            positional=d["positional"], nnue_cp_stm=d["nnue_cp_stm"],
            l1=d["l1"], fc0=d["fc0"], l2=d["l2"], fc1=d["fc1"], ac1=d["ac1"],
        )

    # -- per-piece NNUE values from the standard 'eval' command ---------------
    def piece_values(self, fen: str) -> dict[str, float]:
        """NNUE 'derived piece values': eval drop when each piece is removed.
        Returns {square_name: value_in_pawns_white_perspective}."""
        with self.raw.lock:
            self.raw.send(f"position fen {fen}")
            self.raw.send("eval")
            lines = list(self.raw._read_until(lambda l: l.startswith("Final evaluation")))
        out: dict[str, float] = {}
        grid = [l for l in lines if l.startswith("|") and "Bucket" not in l]
        board_rows = [l for l in grid if l.count("|") == 9][:16]
        for r in range(8):  # pairs of lines: piece row, value row; rank 8 first
            if 2 * r + 1 >= len(board_rows):
                break
            vals = board_rows[2 * r + 1].split("|")[1:-1]
            for f, cell in enumerate(vals):
                cell = cell.strip()
                if cell:
                    try:
                        out[chess.square_name(chess.square(f, 7 - r))] = float(cell)
                    except ValueError:
                        pass
        return out

    # -- search -------------------------------------------------------------
    def search(self, fen: str, nodes: int = 300_000, multipv: int = 1) -> list[SearchLine]:
        board = chess.Board(fen)
        if board.is_game_over():
            return []
        infos = self.uci.analyse(board, chess.engine.Limit(nodes=nodes), multipv=multipv)
        if isinstance(infos, dict):
            infos = [infos]
        res = []
        for i, info in enumerate(infos):
            pv = [m.uci() for m in info.get("pv", [])]
            if not pv:
                continue
            sc = info["score"].relative  # relative = side to move
            mate = sc.mate()
            cp = sc.score(mate_score=MATE_CP)
            res.append(SearchLine(rank=i + 1, move=pv[0], score_cp_stm=int(cp), mate=mate,
                                  depth=info.get("depth", 0), nodes=info.get("nodes", 0), pv=pv))
        return res

    def search_move(self, board: chess.Board, move: str, nodes: int) -> int:
        """Score (cp, side to move) of ONE root move, from a cleared hash
        (new game) so repeated counterfactual searches don't influence each other."""
        info = self.uci.analyse(board, chess.engine.Limit(nodes=nodes),
                                root_moves=[chess.Move.from_uci(move)], game=object())
        return int(info["score"].relative.score(mate_score=MATE_CP))

    def close(self) -> None:
        self.raw.close()
        self.uci.quit()


# ----------------------------------------------------------------------------
# Classical engine (SF 15.1, handcrafted eval)
# ----------------------------------------------------------------------------
_TERM_ROW = re.compile(r"^\|\s*([A-Za-z ]+?)\s*\|(.*)\|(.*)\|(.*)\|$")


def _num(tok: str) -> float | None:
    tok = tok.strip()
    return None if tok.startswith("-") and set(tok) == {"-"} else float(tok)


class ClassicalEngine:
    TERMS = ["Material", "Imbalance", "Pawns", "Knights", "Bishops", "Rooks", "Queens",
             "Mobility", "King safety", "Threats", "Passed", "Space", "Winnable", "Total"]

    def __init__(self, path: str):
        self.raw = RawUCI(path, {"Use NNUE": False, "Threads": 1})
        self.version = self.raw.id_name

    def trace(self, fen: str) -> ClassicalTrace:
        with self.raw.lock:
            self.raw.send(f"position fen {fen}")
            self.raw.send("eval")
            lines = list(self.raw._read_until(lambda l: l.startswith("Final evaluation")))
        if any("in check" in l for l in lines):
            return ClassicalTrace(fen, {}, None, None, in_check=True)
        terms: dict[str, dict[str, float | None]] = {}
        classical = final = None
        for l in lines:
            m = _TERM_ROW.match(l)
            if m and m.group(1).strip() in self.TERMS:
                cols = [m.group(i).split() for i in (2, 3, 4)]
                if all(len(c) == 2 for c in cols):
                    (wm, we), (bm, be), (tm, te) = cols
                    terms[m.group(1).strip()] = dict(
                        w_mg=_num(wm), w_eg=_num(we), b_mg=_num(bm), b_eg=_num(be),
                        t_mg=_num(tm), t_eg=_num(te))
            elif l.startswith("Classical evaluation"):
                classical = float(l.split()[2])
            elif l.startswith("Final evaluation"):
                final = float(l.split()[2])
        return ClassicalTrace(fen, terms, classical, final)

    def close(self) -> None:
        self.raw.close()


# ----------------------------------------------------------------------------
# SF 15.1 game phase, used to blend MG/EG term values into one number
# ----------------------------------------------------------------------------
_NPM = {chess.KNIGHT: 781, chess.BISHOP: 825, chess.ROOK: 1276, chess.QUEEN: 2538}
MIDGAME_LIMIT, ENDGAME_LIMIT = 15258, 3915


def sf_phase(board: chess.Board) -> int:
    """0 (pure endgame) .. 128 (full middlegame), same formula as SF 15.1."""
    npm = sum(len(board.pieces(pt, c)) * v for pt, v in _NPM.items() for c in chess.COLORS)
    npm = max(ENDGAME_LIMIT, min(npm, MIDGAME_LIMIT))
    return ((npm - ENDGAME_LIMIT) * 128) // (MIDGAME_LIMIT - ENDGAME_LIMIT)


def blend(mg: float | None, eg: float | None, phase: int) -> float | None:
    if mg is None or eg is None:
        return None
    return (mg * phase + eg * (128 - phase)) / 128
