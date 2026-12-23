"""Pawn-structure detection, plans and move matching (no engine needed)."""
import chess
import pytest

from lab import structures as S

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


def test_describe_text():
    t = S.describe(chess.Board(NAMED["carlsbad"]))
    assert "Carlsbad" in t and "minority attack" in t


def test_rook_behind_passed_pawn():
    b = chess.Board("6k1/1P3ppp/8/8/8/8/5PPP/R5K1 w - - 0 1")
    r = S.move_vs_plans(b, b.parse_san("Rb1"))
    assert any(x["why"] == "puts a heavy piece behind the passed pawn" for x in r["serves"])
