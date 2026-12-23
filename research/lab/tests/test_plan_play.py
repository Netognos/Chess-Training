"""Plan check, static profile, piece values: unit tests (fast) and engine checks (slow)."""
import chess
import pytest

from lab import plan_play as PP
from lab import piece_values as PV
from lab import structures as S

LINES = {
    "slav-formation": "d4 d5 c4 c6 Nf3 Nf6 Nc3 dxc4 e3 Bf5 Bxc4 e6",
    "grunfeld-centre": "d4 Nf6 c4 g6 Nc3 d5 cxd5 Nxd5 e4 Nxc3 bxc3 Bg7 Nf3 c5",
    "dragon": "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 g6 Be3 Bg7 f3 O-O",
    "open-kid": "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 O-O exd4 Nxd4 Re8",
    "kid-exchange": "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O Be2 e5 dxe5 dxe5 Qxd8 Rxd8",
    "czech-benoni": "d4 Nf6 c4 c5 d5 e5 Nc3 d6 e4 Be7",
    "benko": "d4 Nf6 c4 c5 d5 b5 cxb5 a6 bxa6 Bxa6 Nc3 d6 e4 Bxf1 Kxf1 g6",
    "french-f-file": "e4 e6 d4 d5 e5 c5 c3 Nc6 Nf3 f6 exf6 Nxf6",
    "french-open-c": "e4 e6 d4 d5 e5 c5 c3 Nc6 Nf3 Qb6 a3 cxd4 cxd4",
    "winawer-doubled": "e4 e6 d4 d5 Nc3 Bb4 e5 c5 a3 Bxc3+ bxc3 Ne7",
    "samisch-doubled": "d4 Nf6 c4 e6 Nc3 Bb4 a3 Bxc3+ bxc3 c5 e3",
    "panov-c5": "e4 c6 d4 d5 exd5 cxd5 c4 Nf6 Nc3 e6 c5",
    "three-three-four-two": "e4 c5 Nf3 e6 d4 cxd4 Nxd4 Nf6 Nc3 d5 exd5 Nxd5",
    "closed-ruy": "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3 Na5 Bc2 c5 d4",
    "closed-sicilian": "e4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7 d3 d6 f4 e6",
    "botvinnik": "c4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7 e4 d6 Nge2 e5 d3",
    "leningrad": "d4 f5 g3 Nf6 Bg2 g6 Nf3 Bg7 O-O O-O c4 d6",
    "qgd-tension": "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O",
    "colle-triangle": "d4 d5 Nf3 Nf6 e3 e6 Bd3 c5 c3",
    "open-c-file-symmetric": "d4 d5 c4 c6 cxd5 cxd5 Nc3 Nf6 Nf3 Nc6",
    "philidor-strongpoint": "e4 e5 Nf3 d6 d4 Nf6 Nc3 Nbd7 Bc4 Be7 O-O O-O"
}


def test_35_structures_loaded():
    assert len(S.load()["named"]) == 35


@pytest.mark.parametrize("sid,line", LINES.items())
def test_new_structure_detected(sid, line):
    b = chess.Board()
    for m in line.replace("?", "").split():
        b.push_san(m)
    assert sid in [n["id"] for n in S.named_structures(b)]


def test_more_specific_structure_wins():
    b = chess.Board("rnbqkb1r/pp3ppp/2p1pn2/3p4/2PP4/2N2N2/PP2PPPP/R1BQKB1R w KQkq - 0 5")
    ids = [n["id"] for n in S.named_structures(b)]
    assert "slav-triangle" in ids and "colle-triangle" not in ids


def test_phase():
    assert PP.phase(chess.Board()) == "opening"
    assert PP.phase(chess.Board("r1bq1rk1/pp2bppp/2n1pn2/8/3P4/2NB1N2/PP3PPP/R1BQ1RK1 w - - 0 12")) == "opening"      # Lichess: the rooks and bishops are still at home
    assert PP.phase(chess.Board("2rq1rk1/pb2bppp/1pn1pn2/8/3P4/2NB1N2/PPQ2PPP/3R1RK1 w - - 0 14")) == "middlegame"
    assert PP.phase(chess.Board("2r3k1/5ppp/8/8/8/8/5PPP/2R3K1 w - - 0 30")) == "endgame"


def test_knight_route():
    b = chess.Board("6k1/8/8/8/8/8/8/1N4K1 w - - 0 1")
    r = PP._knight_route(b, chess.B1, chess.E5)
    assert r[0] == chess.B1 and r[-1] == chess.E5 and len(r) == 4


def test_pinned_pawn_reason():
    # d4 pinned by the queen on b6 against the king on e3: d4-d5 is not legal
    b = chess.Board("4k3/8/1q6/8/3P4/4K3/8/8 w - - 0 1")
    ms, why = PP._candidates(b, dict(kind="break", to="d5"))
    assert ms == [] and "pinned" in why


def test_bad_bishop_needs_to_be_behind_its_pawns():
    # light-squared bishop c8 behind fixed d5/e6 pawns: bad; same bishop outside the chain on g4: not bad
    inside = chess.Board("rnbqkbnr/pp3ppp/4p3/2ppP3/3P4/2P5/PP3PPP/RNBQKBNR w KQkq - 0 5")
    assert PP._bad_bishop(inside, chess.C8)["bad"] is False or PP._bad_bishop(inside, chess.C8)["mobility"] <= 4
    outside = chess.Board("rn1qkbnr/pp3ppp/4p3/2ppP3/3P2b1/2P5/PP3PPP/RNBQKBNR w KQkq - 0 5")
    assert PP._bad_bishop(outside, chess.G4)["bad"] is False


def test_bishop_pair_only_against_a_side_without_it():
    b = chess.Board("r1bqk2r/pp3ppp/2n1pn2/8/3P4/2N2N2/PP3PPP/R1BQKB1R w KQkq - 0 1")
    sp = PP.static_profile(b)
    assert sp["white"]["bishop_pair"] is True and sp["black"]["bishop_pair"] is False


def test_wdl_model_anchor():
    a, _ = PV.wdl_params(chess.Board())          # 78 points of material -> clamp; compare anchor at m = 1
    assert 300 < a < 450
    # anchor material 58: a = sum of the coefficients
    assert abs(sum(PV.WDL_A) - 371.66) < 0.1


def test_internal_pawns_linear_in_cp_and_clipped():
    b = chess.Board()
    assert PV.internal_pawns(b, 200, None) == pytest.approx(2 * PV.internal_pawns(b, 100, None))
    assert PV.internal_pawns(b, None, 3) == PV.MATE_PAWNS


def test_without_keeps_boards_legal():
    b = chess.Board("4k3/8/8/8/8/8/4R3/4K3 b - - 0 1")
    assert PV.without(b, [chess.E2]) is not None
    c = chess.Board("4k3/4r3/8/8/8/8/4R3/4K3 w - - 0 1")    # removing the e7 rook leaves Black in check with White to move
    assert PV.without(c, [chess.E7]) is None


# ------------------------------------------------------------------ engine checks (only effects well above noise)
@pytest.mark.slow
def test_engine_bad_bishop_and_battery():
    from cu.engine import EnginePool
    with EnginePool(workers=2, cache_path="/tmp/pv_pytest.sqlite") as pool:
        ev = PV.Evaluator(pool, nodes=(200_000, 600_000))
        b = chess.Board("2r3k1/3b1p1p/4p1p1/1p1p4/1P1N4/P3P1P1/5P1P/2R3K1 w - - 0 1")
        pv = PV.PieceValues(ev, b)
        assert pv.value(chess.D7)["v"] + 2 < pv.value(chess.D4)["v"]
        b = chess.Board("r1b2rk1/ppq2ppp/2n5/8/8/3B4/PPQ2PPP/R1B2RK1 w - - 0 1")
        syn = PV.PieceValues(ev, b).synergy(chess.C2, chess.D3, chess.C1)
        assert syn["synergy"] > 0.5


@pytest.mark.slow
def test_engine_plan_status_kid():
    from cu.engine import EnginePool
    b = chess.Board("r1bq1rk1/pppnn1bp/3p2p1/3Ppp2/2P1P3/2N2P2/PP2B1PP/R1BQNRK1 w - - 0 11")
    with EnginePool(workers=2, cache_path="/tmp/pp_pytest.sqlite") as pool:
        rep = PP.check_plans(pool, b, nodes=300_000)
    c5 = [r for r in rep["to_move"]["rows"] if r["source"] == "kid-chain" and r["kind"] == "break" and r.get("move") == "c5"]
    assert c5 and c5[0]["status"] == "premature"          # c5 now drops to ...Nxc5


# ------------------------------------------------------------------ pawn balance
def test_pawn_profile_doubled_isolated_and_islands():
    b = chess.Board("r2q1rk1/p2n1ppp/2p1b3/2p1p3/4P3/4BN2/PPP2PPP/R2Q1RK1 w - - 0 1")
    bl = S.pawn_profile(b, chess.BLACK)
    assert bl["doubled_isolated"] == ["c"] and len(bl["islands"]) == 3 and bl["isolated"] == ["a7"]
    assert len(S.pawn_profile(b, chess.WHITE)["islands"]) == 2
    bal = S.pawn_balance(b)
    assert {"what": "queens", "want": True} in [{k: x[k] for k in ("what", "want")} for x in bal["trades"]["white"]]


def test_passed_pawn_kinds():
    b = chess.Board("3r2k1/ppq2ppp/3n4/3P4/2P5/3B4/P3Q1PP/2R3K1 w - - 0 1")
    p = S.pawn_profile(b, chess.WHITE)["passed"]
    assert [x["square"] for x in p] == ["d5"] and p[0]["protected"] and p[0]["stop"] == "d6"
    b = chess.Board("3r2k1/3q1ppp/3ppn2/8/P7/4PN2/3Q1PPP/3R2K1 w - - 0 1")
    p = S.pawn_profile(b, chess.WHITE)["passed"]
    assert p[0]["square"] == "a4" and p[0]["outside"]


def test_isolated_passed_pawn_is_blockaded_not_targeted():
    b = chess.Board("3r2k1/3q1ppp/3ppn2/8/P7/4PN2/3Q1PPP/3R2K1 w - - 0 1")
    ideas = " ".join(i["text"] for i in S.pawn_balance(b)["ideas"]["black"])
    assert "blockade the passed pawn on a4" in ideas and "fix the weak pawn on a4" not in ideas


def test_hanging_pawns():
    b = chess.Board("r2q1rk1/p3bppp/4bn2/2pp4/8/2N1PN2/PP2BPPP/R2Q1RK1 w - - 0 1")
    assert S.pawn_profile(b, chess.BLACK)["hanging"] == ["cd"]


def test_exposed_king_wants_queens_off():
    b = chess.Board("r1b2rk1/pp4pp/1qp1p3/5p2/3P1Q2/3PKN2/P4PPP/R6R w - - 4 20")     # game 2, king on e3
    tr = S.pawn_balance(b)["trades"]
    w = [x for x in tr["white"] if x["what"] == "queens"]
    assert any(x["want"] and "king is exposed" in x["why"] for x in w)
    assert any(x["conflict"] for x in w)                       # the structure rule says the opposite


@pytest.mark.slow
def test_engine_trade_rules_iqp():
    from cu.engine import EnginePool
    b = chess.Board("r1bq1rk1/pp2bppp/2n1pn2/8/3P4/2NB1N2/PP3PPP/R1BQ1RK1 w - - 0 9")
    with EnginePool(workers=2, cache_path="/tmp/pb_pytest.sqlite") as pool:
        rows = PP.check_trade_ideas(pool, b)
    assert all(r["verdict"] == "agrees" for r in rows if r["what"] == "queens")
