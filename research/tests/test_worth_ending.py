"""cu/worth.py: the last pawn that wins an ending counts for about a queen, an ordinary pawn for one."""
import chess

from cu import worth as W


def test_the_result_hangs_on_it():
    p, w = W.decides(530, 0)
    assert p > 7 and w == "won-drawn"
    assert W.decides(0, -500)[1] == "drawn-lost" and W.decides(400, -400) == (9.0, "won-lost")
    assert W.decides(120, 0)[0] == 0 and W.decides(1200, 900)[0] == 0      # a pawn more; won with and without it


class Pool:
    """Knows only that White wins with the pawn; for two bare kings it has no line, like the engine."""
    def analyse(self, fens, nodes):
        from types import SimpleNamespace as S
        assert not any(chess.Board(f).is_insufficient_material() for f in fens)
        return [S(best=S(cp=530 if chess.Board(f).turn else -530, mate=None)) for f in fens]


def test_bare_kings_are_a_draw():
    b, fate = chess.Board("8/8/3k4/6K1/8/5P2/8/8 w - - 0 1"), []
    W.raw(Pool(), [b], 1000, fate)
    assert fate[0][chess.F3][1] == "won-drawn" and fate[0][chess.F3][0] > 7
