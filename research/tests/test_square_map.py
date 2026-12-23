"""The piece-square map: legal positions only, right numbers, reasons that the board shows, routes a piece can walk."""
import chess
import pytest

from cu import square_map as SM

engine = pytest.mark.engine


def all_fens(b):
    for c in (True, False):
        sd = SM._Side(b, c)
        if not sd.ok:
            continue
        yield sd.base()
        for s in SM.pieces(b):
            if b.color_at(s) != c:
                continue
            if b.piece_type_at(s) != chess.KING:
                yield from filter(None, [sd.without(s)] + ([sd.without(s, True)] if b.turn == c else []))
            yield from sd.squares(s).values()


@pytest.mark.parametrize("fen", [
    "rnb1rk2/pp3R1p/2q3p1/8/2B5/8/PPQ1N2P/2K3R1 b - - 0 19",         # in check, discovered lines everywhere
    "rnb1r1k1/ppR4p/2q3p1/8/2B5/8/PPQ1N2P/2K3R1 b - - 2 20",
    "4r1k1/8/8/8/4N3/8/4B3/4K3 w - - 0 1",                             # two white men in front of the king
    "4k3/8/8/8/4r3/8/4N3/4K3 w - - 0 1",                               # a pinned knight
    "r3k2r/pppq1ppp/2npbn2/4p3/4P3/2NPBN2/PPPQ1PPP/R3K2R w KQkq - 0 9",
    "8/5k2/8/3K4/8/8/4R3/8 w - - 0 1"])
def test_only_legal_positions(fen):
    n = 0
    for f in all_fens(chess.Board(fen)):
        x = chess.Board(f)
        assert x.is_valid(), f
        n += 1
    assert n


def test_bishop_keeps_its_colour_and_a_pinned_piece_stays():
    b = chess.Board("4k3/8/8/4r3/8/8/4B3/4K3 w - - 0 1")
    assert set(SM._Side(b, True).squares(chess.E2)) == {chess.E3, chess.E4} - {s for s in (chess.E3, chess.E4) if not chess.BB_SQUARES[s] & SM.SQUARE_COLOUR[chess.E2]}
    b.remove_piece_at(chess.E5)
    assert all(chess.BB_SQUARES[t] & SM.SQUARE_COLOUR[chess.E2] for t in SM._Side(b, True).squares(chess.E2))


@engine
def test_map_knows_a_good_and_a_bad_square(pool):
    b = chess.Board("r2q1rk1/pp2bppp/2n1pn2/3p4/3P4/2N1PN2/PP2BPPP/R2Q1RK1 w - - 0 11")
    m = SM.maps(pool, [b], ["all"])[0]
    assert set(m["v"]) == {chess.square_name(s) for s in SM.pieces(b)}
    assert SM.gain(m, chess.C3, chess.C3) == 0 and SM.gain(m, chess.C3, chess.E4) < -0.5          # the pawn takes it there
    assert SM.gain(m, chess.C3, chess.D4) is None and SM.gain(m, chess.E2, chess.E5) is None      # occupied; the other colour
    assert SM.gain(m, chess.F3, chess.H1) < 0


@engine
def test_hanging_piece_does_not_spoil_the_others(pool):
    b = chess.Board("r1b1k2r/pp2q1pp/2p1pp2/3nQ3/3P4/3B1N2/PPP2PPP/R3K2R w KQkq - 0 13")         # the queen on e5 is attacked
    m = SM.maps(pool, [b], [set()])[0]
    assert m.get("d") and m["v"]["a1"] > 3 and m["v"]["f3"] > 2


def test_reach_walks_like_the_piece():
    b = chess.Board("4k3/8/8/3p4/8/2N5/8/4K3 w - - 0 1")
    r = SM.reach(b, chess.C3, 2)
    assert chess.E4 not in r or len(r[chess.E4]) > 2                                             # a pawn takes it on e4
    assert all(chess.square_distance(a, t) == 2 for p in r.values() for a, t in zip(p, p[1:]))
    assert max(len(p) for p in r.values()) == 3


def test_reasons_are_on_the_board():
    b = chess.Board("6k1/pp3ppp/4p3/3p4/8/4P3/PP3PPP/1N4K1 w - - 0 1")
    assert not any("no pawn can chase it away" in t for _, t in SM.why(b, chess.B1, chess.D4))      # ...e5 can
    b = chess.Board("6k1/pp3ppp/8/3p4/8/4P3/PP3PPP/1N4K1 w - - 0 1")
    assert any("no pawn can chase it away" in t for _, t in SM.why(b, chess.B1, chess.D4))
    b = chess.Board("3r2k1/5ppp/8/8/8/8/1P3PPP/1R4K1 w - - 0 1")
    assert SM.purpose(b, chess.B1, chess.E1)[0] == "takes the open e-file"
    assert SM.held_back(chess.Board("6k1/8/8/8/3P4/2P5/8/B5K1 w - - 0 1"), chess.A1).startswith("its own pawn on c3 blocks it")
