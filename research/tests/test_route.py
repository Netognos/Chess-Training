"""cu/route.py: the first moves of a plan, with the reason that the board shows at that moment."""
import chess

from cu import route as R


def seq(fen, line):
    b, out = chess.Board(fen), []
    for s in line.split():
        m = b.parse_san(s)
        out.append((b.copy(stack=False), m))
        b.push(m)
    return chess.Board(fen), out


def test_knight_route_and_answers():
    b, q = seq("3r2k1/6pp/p1b4q/Pp1p4/1P1Q4/2N4P/2P3P1/5R1K w - - 2 25", "Ne4 Re8 Nc5 Qg6 Nxa6 Qxc2")
    r = R.route(b, q, True)
    assert [chess.square_name(s) for s in r[0]["path"]] == ["c3", "e4", "c5"]
    assert r[1]["san"].startswith("Nxa6") and "wins the pawn on a6" in r[1]["why"]
    t = R.text(R.route(b, q, False)[0])
    assert t.startswith("Re8")


def test_discovered_attack_is_named():
    b, q = seq("1kbr1b1r/pnp2ppp/QpBp4/3P4/PP2q3/5N2/3B1PPP/R4RK1 b - - 2 17", "Na5")
    assert "queen on a6" in R.route(b, q, False)[0]["why"]


def test_taking_back_is_no_step():
    b, q = seq("r1bqkbnr/pppp1ppp/2n5/4p3/3PP3/5N2/PPP2PPP/RNBQKB1R b KQkq - 0 3", "exd4 Nxd4 Nf6 Nc3")
    assert [e["san"] for e in R.route(b, q, True)] == ["Nc3"]
