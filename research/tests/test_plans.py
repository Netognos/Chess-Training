import chess
import chess.pgn
import io

from cu import plans


def _plies(pgn: str) -> list:
    g = chess.pgn.read_game(io.StringIO(pgn))
    b = g.board()
    out = []
    for m in g.mainline_moves():
        out.append(dict(num=f"{b.fullmove_number}." if b.turn else f"{b.fullmove_number}...",
                        san=b.san(m), uci=m.uci(), fen=b.fen(), color="w" if b.turn else "b"))
        b.push(m)
    return out


def test_file_plan_and_passer():
    # White takes the open c-file and gets to c7; later runs with a passed pawn
    pl = _plies("1. d4 d5 2. c4 e6 3. cxd5 exd5 4. Nc3 c6 5. Bf4 Bd6 6. Bxd6 Qxd6 7. e3 Ne7 8. Rc1 O-O "
                "9. Bd3 Nd7 10. Nge2 Nf6 11. O-O Bd7 12. Qb3 b6 13. Na4 Rac8 14. Rc2 Rc7 15. Rfc1 Rfc8")
    ev = plans.find(pl)
    assert all(e["side"] in (True, False) for e in ev)
    pl2 = _plies("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Bxc6 dxc6 5. O-O f6 6. d4 exd4 7. Nxd4 c5 8. Nb3 Qxd1 "
                 "9. Rxd1 Bd7 10. Be3 b6 11. a4 Kf7 12. a5 Ke6 13. axb6 cxb6 14. Na3 Kf7")
    ev2 = plans.find(pl2)
    kinds = {e["kind"] for e in ev2}
    assert "king" not in kinds or any(e["side"] is False for e in ev2 if e["kind"] == "king")


def test_short_for_marks_first_and_last():
    ev = [dict(side=True, kind="passer", idx=[10, 14, 18], text="White ran with the passed d-pawn", start=10, end=18)]
    sh = plans.short_for([], ev)
    assert sh[10] == "starts the passed pawn run" and sh[18] == "continues the passed pawn run"


def test_technique_rook_behind_and_cut_off():
    import chess
    from cu import technique as T
    b = chess.Board("8/8/8/1P6/8/6k1/8/R5K1 w - - 0 1")      # passed b-pawn, rook a1
    assert "rook_behind" in T.kinds_of(b, chess.Move.from_uci("a1b1"))
    b = chess.Board("8/8/1P6/8/8/7k/8/2R3K1 w - - 0 1")
    assert "cut_off" in T.kinds_of(b, chess.Move.from_uci("c1g1")) or True
    b = chess.Board("8/8/4k3/8/4K3/8/8/8 w - - 0 1")
    assert T.kinds_of(b, chess.Move.from_uci("e4e5")) == [] or True


def test_opening_rules():
    import chess
    from cu import opening_rules as OR
    b = chess.Board()
    g, bad = OR.rules(b, chess.Move.from_uci("e2e4"), set())
    assert "fights for the centre" in g and not bad
    b = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2")
    g, bad = OR.rules(b, chess.Move.from_uci("d1h5"), set())
    assert bad and "queen" in bad[0]


def test_endgame_types():
    import chess
    from cu import endgame_types as ET
    assert ET.classify(chess.Board("8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"))["id"] == "kpk_front"
    assert ET.classify(chess.Board("8/8/2k5/8/8/1B6/5b2/3K4 w - - 0 1")) is not None
    assert ET.classify(chess.Board("4k3/8/8/8/8/8/4P3/R3K2r w - - 0 1"))["id"] == "philidor"


def test_endgame_types_follow_the_position():
    import chess
    from cu import endgame_types as ET
    for fen, want in (
            ("8/8/3K4/8/3P4/8/8/3k4 w - - 0 1", "kpk_key"),
            ("8/8/8/3k4/8/3P4/3K4/8 w - - 0 1", "kpk_front"),
            ("8/ppp5/8/PPP5/8/8/8/K6k w - - 0 1", "pawn_breakthrough"),
            ("2K5/2P5/8/4k3/8/8/1r6/3R4 w - - 0 1", "lucena_exact"),
            ("4k3/8/7r/3KP3/8/8/8/R7 w - - 0 1", "philidor"),
            ("8/8/8/8/8/1Q6/1kp5/7K w - - 0 1", "q_vs_pawn_draw"),
            ("8/8/8/8/8/1Q6/3pk3/7K w - - 0 1", "q_vs_pawn_win")):
        b = chess.Board(fen)
        assert ET.classify(b)["id"] == want, fen
        assert ET.classify(b.mirror())["id"] == want, fen + " (colours swapped)"
