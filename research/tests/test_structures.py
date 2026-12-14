"""Pawn-structure detection, plans and move matching (no engine needed)."""
import chess
import pytest

from cu import structures as S

NAMED = {
    "carlsbad": "r1bq1rk1/pp2bppp/2p2n2/3p4/3P4/2NBPN2/PP3PPP/R2QK2R w KQ - 0 1",
    "caro-kann-centre": "rnbqkb1r/pp3ppp/2p1pn2/8/3PN3/8/PPP1QPPP/R1B1KBNR w KQkq - 0 6",
    "french-chain": "rnbqkbnr/pp3ppp/4p3/2ppP3/3P4/2P5/PP3PPP/RNBQKBNR b KQkq - 0 4",
    "kid-chain": "r1bq1rk1/pppnn1bp/3p2p1/3Ppp2/2P1P3/2N2P2/PP2B1PP/R1BQNRK1 w - - 0 11",
    "iqp": "r1bq1rk1/pp3ppp/2n1pn2/2b5/3P4/2NB1N2/PP3PPP/R1BQ1RK1 w - - 0 9",
    "hanging-pawns": "r2q1rk1/p3bppp/1p3n2/8/2PP4/5N2/P3BPPP/R2Q1RK1 w - - 0 14",
    "maroczy": "r1bq1rk1/pp2ppbp/2np1np1/8/2PNP3/2N1B3/PP2BPPP/R2QK2R w KQ - 0 9",
    "hedgehog": "r2q1rk1/1b1nbppp/pp1ppn2/8/2PNP3/2N1B3/PP2BPPP/R2Q1RK1 w - - 0 11",
    "scheveningen": "rnbqkb1r/1p3ppp/p2ppn2/8/3NP3/2N5/PPP2PPP/R1BQKB1R w KQkq - 0 7",
    "najdorf-e5": "rnbqkb1r/1p3ppp/p2p1n2/4p3/4P3/1NN5/PPP2PPP/R1BQKB1R w KQkq - 0 7",
    "benoni": "rnbq1rk1/pp3pbp/3p1np1/2pP4/4P3/2N2N2/PP3PPP/R1BQKB1R w KQ - 0 8",
    "stonewall": "rnbqkb1r/ppp1pppp/5n2/3p4/3P1P2/4P3/PPP3PP/RNBQKBNR b KQkq - 0 3",
    "slav-triangle": "rnbqkb1r/pp3ppp/2p1pn2/3p4/2PP4/2N2N2/PP2PPPP/R1BQKB1R w KQkq - 0 5",
    "open-e-file-symmetric": "rnbqkbnr/ppp2ppp/8/3p4/3P4/8/PPP2PPP/RNBQKBNR w KQkq - 0 4",
}


@pytest.mark.parametrize("sid,fen", NAMED.items())
def test_named_structure_detected(sid, fen):
    ids = [n["id"] for n in S.named_structures(chess.Board(fen))]
    assert sid in ids, ids


@pytest.mark.parametrize("sid,fen", NAMED.items())
def test_named_structure_detected_mirrored(sid, fen):
    """Colours reversed: the same structure must be found, owned by the other side, with mirrored plan squares."""
    b = chess.Board(fen)
    orig = next(n for n in S.named_structures(b) if n["id"] == sid)
    want = {"slav-triangle": "colle-triangle"}.get(sid, sid)      # Semi-Slav reversed is named the Colle
    mir = next((n for n in S.named_structures(b.mirror()) if n["id"] == want), None)
    assert mir is not None
    if sid not in ("open-e-file-symmetric", "slav-triangle"):
        assert mir["owner"] != orig["owner"]


def test_black_iqp_plan_squares_are_mirrored():
    b = chess.Board("r1bq1rk1/pp2bppp/2n2n2/3p4/8/2N2NP1/PP2PPBP/R1BQ1RK1 w - - 0 10")
    iqp = next(n for n in S.named_structures(b) if n["id"] == "iqp")
    assert iqp["owner"] == "Black"
    white_outposts = [p for p in iqp["plans"][chess.WHITE] if p["kind"] == "outpost"]
    assert white_outposts and white_outposts[0]["squares"] == ["d4"]      # blockade square in front of d5
    black_break = [p for p in iqp["plans"][chess.BLACK] if p["kind"] == "break"]
    assert black_break[0]["to"] == "d4"


def test_doubled_isolated_d_pawns_are_not_called_iqp():
    b = chess.Board("6k1/pp3ppp/4p3/8/3P4/3P4/P4PPP/6K1 w - - 0 1")
    assert "iqp" not in [n["id"] for n in S.named_structures(b)]
    w = S.weak_pawns(b, chess.WHITE)
    assert chess.D4 in w["isolated"] and chess.D3 in w["doubled"]


def test_generic_features():
    # White c4-d3-e4 against black c5/e5: d3 is backward on a half-open file; black a-pawn is passed
    b = chess.Board("6k1/p4ppp/8/2p1p3/2P1P3/3P4/5PPP/6K1 w - - 0 1")
    assert S.weak_pawns(b, chess.WHITE)["backward"] == [chess.D3]
    assert [p["square"] for p in S.passed_pawns(b, chess.BLACK)] == [chess.A7]
    assert S.majorities(b, chess.WHITE) == []                    # 2 v 2 and 4 v 4: no majority
    e = chess.Board("6k1/pp3ppp/8/8/8/8/1P3PPP/6K1 w - - 0 1")
    assert [m["wing"] for m in S.majorities(e, chess.BLACK)] == ["queenside"]
    assert S.majorities(e, chess.BLACK)[0]["candidate"] == chess.A7


def test_not_backward_when_supported_or_closed():
    # d3 can be supported by the c2 pawn -> not backward
    b = chess.Board("6k1/p4ppp/8/2p1p3/4P3/3P4/2P2PPP/6K1 w - - 0 1")
    assert chess.D3 not in S.weak_pawns(b, chess.WHITE)["backward"]
    # a black pawn in front on the d-file -> not on a half-open file, not counted
    b = chess.Board("6k1/p4ppp/3p4/2p1p3/2P1P3/3P4/5PPP/6K1 w - - 0 1")
    assert chess.D3 not in S.weak_pawns(b, chess.WHITE)["backward"]


def test_chain_base_break_plan():
    b = chess.Board(NAMED["french-chain"])
    st = S.analyse(b)
    base = [p for p in st["plans"][chess.BLACK] if p["source"] == "generic:chain-base"]
    assert base and base[0]["squares"] == ["d4"]                  # chain d4-e5; c3 only supports it


def test_outpost():
    b = chess.Board("6k1/pp4pp/8/8/3P4/8/PP4PP/6K1 w - - 0 1")
    assert chess.E5 in S.outposts(b, chess.WHITE)                 # no black f- or d-pawn can ever hit e5
    assert chess.C5 not in S.outposts(b, chess.WHITE)             # ...b6 can still hit c5
    b = chess.Board("r1bq1rk1/pp3ppp/2n1pn2/8/3P4/2NB1N2/PP3PPP/R2Q1RK1 w - - 0 1")
    assert chess.E5 not in S.outposts(b, chess.WHITE)             # ...f6 is still possible


def _serves(fen, san):
    b = chess.Board(fen)
    return S.move_vs_plans(b, b.parse_san(san))


def test_minority_attack_move():
    r = _serves(NAMED["carlsbad"], "b4")
    assert any(x["source"] == "carlsbad" and x["why"] == "prepares the break" for x in r["serves"])


def test_knight_to_outpost_in_caro():
    b = chess.Board("r1b1k2r/pp1n1ppp/2p1pn2/8/3P4/3B1N2/PPP2PPP/R3K2R w KQkq - 0 1")
    r = S.move_vs_plans(b, b.parse_san("Ne5"))
    assert any(x["why"] == "puts a piece on the outpost" for x in r["serves"])


def test_queen_is_not_an_outpost_piece():
    b = chess.Board("r1b1k2r/pp1n1ppp/2p1pn2/8/3P4/3B1Q2/PPP2PPP/R3K2R w KQkq - 0 1")
    r = S.move_vs_plans(b, b.parse_san("Qe3"))
    assert not any("outpost" in x["why"] for x in r["serves"])


def test_c5_break_in_french():
    b = chess.Board()
    for m in ["e4", "e6", "d4", "d5", "e5"]:
        b.push_san(m)
    r = S.move_vs_plans(b, b.parse_san("c5"))
    assert any(x["why"] == "plays the break" for x in r["serves"])


def test_castling_does_not_weaken_shelter():
    b = chess.Board("rnbqk2r/ppp2p1p/5np1/3pp3/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1")
    r = S.move_vs_plans(b, b.parse_san("O-O"))
    assert not any("shelter" in c for c in r["changes"])


def test_pawn_capture_that_breaks_shelter():
    # gxf3 after ...Nxf3+ doubles the f-pawns in front of the castled king
    b = chess.Board("r2q1rk1/pp3ppp/4p3/2Pp4/8/3B1n2/PP1N1PP1/R2Q1RK1 w - - 0 13")
    r = S.move_vs_plans(b, b.parse_san("gxf3"))
    assert any("doubled pawns on the f-file" in c for c in r["changes"])
    assert any("shelter" in c for c in r["changes"])


def test_capture_with_pending_recapture_has_no_changes():
    b = chess.Board("rnbqkbnr/pp2pppp/2p5/3p4/3PP3/2N5/PPP2PPP/R1BQKBNR b KQkq - 0 3")
    r = S.move_vs_plans(b, b.parse_san("dxe4"))
    assert r["recapture_pending"] and r["changes"] == []


def test_recapture_is_not_winning_a_weak_pawn():
    b = chess.Board()
    for m in ["e4", "c6", "d4", "d5", "Nc3", "dxe4"]:
        b.push_san(m)
    r = S.move_vs_plans(b, b.parse_san("Nxe4"))
    assert not any(x["why"].startswith("wins") for x in r["serves"])


def test_majority_only_when_simplified():
    b = chess.Board("rnbqkbnr/pp3ppp/2p1p3/8/3P4/8/PPP2PPP/RNBQKBNR w KQkq - 0 1")
    assert not any(p["kind"] == "majority" for c in (True, False) for p in S.analyse(b)["plans"][c])
    e = chess.Board("6k1/pp3ppp/2p1p3/8/3P4/8/PPP2PPP/6K1 w - - 0 1")
    assert any(p["kind"] == "majority" for c in (True, False) for p in S.analyse(e)["plans"][c])


def test_describe_text():
    t = S.describe(chess.Board(NAMED["carlsbad"]))
    assert "Carlsbad" in t and "minority attack" in t


def test_rook_behind_passed_pawn():
    b = chess.Board("6k1/1P3ppp/8/8/8/8/5PPP/R5K1 w - - 0 1")
    r = S.move_vs_plans(b, b.parse_san("Rb1"))
    assert any(x["why"] == "puts a heavy piece behind the passed pawn" for x in r["serves"])


def test_no_piece_plans_without_the_pieces():
    b = chess.Board("6k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1")          # kings and pawns only
    kinds = {p["kind"] for c in (True, False) for p in S.analyse(b)["plans"][c]}
    assert "file" not in kinds and "outpost" not in kinds
