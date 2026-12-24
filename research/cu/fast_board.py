"""python-chess, faster, with the same answers: a position that was read or written before is remembered.

The coach makes the same few hundred boards from FEN text many thousands of times. `on()` puts a memory in front of
Board(fen), board_fen() and nothing else; tests/test_web.py compares the results."""
from __future__ import annotations

import chess

_read: dict = {}
_written: dict = {}
_init, _board_fen = chess.Board.__init__, chess.BaseBoard.board_fen
_NAMES = ("pawns", "knights", "bishops", "rooks", "queens", "kings", "occupied", "promoted", "turn", "castling_rights", "ep_square",
          "halfmove_clock", "fullmove_number")


def _new(self, fen=chess.STARTING_FEN, *, chess960=False):
    if fen is None or chess960 or type(self) is not chess.Board:
        return _init(self, fen, chess960=chess960)
    z = _read.get(fen)
    if z is None:
        _init(self, fen)
        if len(_read) > 30_000:
            _read.clear()
        _read[fen] = (tuple(getattr(self, n) for n in _NAMES), self.occupied_co[0], self.occupied_co[1])
        return None
    v = z[0]
    (self.pawns, self.knights, self.bishops, self.rooks, self.queens, self.kings, self.occupied, self.promoted, self.turn,
     self.castling_rights, self.ep_square, self.halfmove_clock, self.fullmove_number) = v
    self.occupied_co = [z[1], z[2]]
    self.chess960 = False
    self.move_stack = []
    self._stack = []
    return None


def _write(self, *, promoted=False):
    if promoted:
        return _board_fen(self, promoted=promoted)
    k = (self.pawns, self.knights, self.bishops, self.rooks, self.queens, self.kings, self.occupied_co[1])
    s = _written.get(k)
    if s is None:
        if len(_written) > 60_000:
            _written.clear()
        s = _written[k] = _board_fen(self)
    return s


def on() -> None:
    chess.Board.__init__ = _new
    chess.BaseBoard.board_fen = _write


def off() -> None:
    chess.Board.__init__ = _init
    chess.BaseBoard.board_fen = _board_fen
