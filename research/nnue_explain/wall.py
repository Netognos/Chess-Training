"""Wall-square experiment with Fairy-Stockfish (FSF).

A wall ('*' in an FSF FEN) is a square nothing can enter, pass or capture, and that attacks nothing:
the neutral blocker that a pawn is not. For a piece P:
  removal value = eval(with P) - eval(P removed)          (square becomes empty)
  wall value    = eval(with P) - eval(P replaced by wall) (square stays blocked)
  difference    = what the EMPTY square is worth to the other pieces (e.g. ...Rhe8 through f8).
FSF runs with its classical evaluation (its chess networks are not reachable from here), so all
three numbers come from the same engine.
"""
from __future__ import annotations

import re
import subprocess

import chess

MATE = 10_000


class FSF:
    def __init__(self, path: str):
        self.p = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, bufsize=1)
        self._send("uci")
        self._wait("uciok")
        self._send("setoption name UCI_Variant value chess")
        self._send("setoption name Use NNUE value false")
        self._send("setoption name Threads value 1")
        self._send("isready")
        self._wait("readyok")
        self.cache = {}

    def _send(self, s):
        self.p.stdin.write(s + "\n")
        self.p.stdin.flush()

    def _wait(self, token):
        lines = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("FSF died")
            lines.append(line.rstrip())
            if line.startswith(token):
                return lines

    def eval_stm(self, fen: str, nodes: int) -> int:
        """Searched score, side-to-move perspective, from a fresh hash."""
        if fen in self.cache:
            return self.cache[fen]
        self._send("ucinewgame")
        self._send(f"position fen {fen}")
        self._send(f"go nodes {nodes}")
        lines = self._wait("bestmove")
        score = None
        for l in lines:
            m = re.search(r" score (cp|mate) (-?\d+)", l)
            if m:
                score = int(m.group(2)) if m.group(1) == "cp" else (MATE if int(m.group(2)) > 0 else -MATE)
        if score is None:      # no legal move etc.
            score = 0
        self.cache[fen] = max(-3000, min(3000, score))
        return self.cache[fen]

    def legal_moves(self, fen: str) -> list[str]:
        self._send(f"position fen {fen}")
        self._send("go perft 1")
        lines = self._wait("Nodes searched")
        return [l.split(":")[0] for l in lines if re.match(r"^[a-h][1-8][a-h][1-8]\w?:", l)]

    def close(self):
        self._send("quit")
        self.p.wait(timeout=5)


def with_wall(board: chess.Board, sq: int) -> str:
    """FEN of board with the piece on sq replaced by a wall '*'."""
    b = board.copy(stack=False)
    b.remove_piece_at(sq)
    b.castling_rights = b.clean_castling_rights()
    rows = []
    for r in range(7, -1, -1):
        row = ""
        for f in range(8):
            s = chess.square(f, r)
            p = b.piece_at(s)
            row += "*" if s == sq else (p.symbol() if p else "1")
        rows.append(row)
    placement = "/".join(re.sub(r"1+", lambda m: str(len(m.group())), row) for row in rows)
    rest = b.fen().split(" ", 1)[1]
    return placement + " " + rest


def without(board: chess.Board, sq: int) -> str:
    b = board.copy(stack=False)
    b.remove_piece_at(sq)
    b.castling_rights = b.clean_castling_rights()
    b.clear_stack()
    return b.fen()


def piece_values_fsf(fsf: FSF, fen: str, nodes: int = 300_000) -> list[dict]:
    board = chess.Board(fen)
    us = board.turn
    root = fsf.eval_stm(fen, nodes)
    out = []
    for sq, pc in board.piece_map().items():
        if pc.piece_type == chess.KING:
            continue
        own = 1 if pc.color == us else -1
        rem = root - fsf.eval_stm(without(board, sq), nodes)
        wal = root - fsf.eval_stm(with_wall(board, sq), nodes)
        out.append(dict(square=chess.square_name(sq), piece=pc.symbol(), side="ours" if pc.color == us else "theirs",
                        removal=own * rem, wall=own * wal, empty_square_worth=own * (wal - rem)))
    return out
