"""Engine layer: FEN handling, UCI communication, MultiPV, cache correctness, reproducibility, PGN parsing."""
import pytest
import chess

from cu.engine import Cache, EnginePool, Line, Result, position_key
from cu.gameanalysis import Settings, analyse_game, game_positions

pytestmark = pytest.mark.engine

PGN = """[Event "t"]
[Result "1-0"]

1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
"""


def test_position_key_ignores_counters():
    assert position_key("8/8/8/8/8/8/8/K6k w - - 0 1") == position_key("8/8/8/8/8/8/8/K6k w - - 12 40")


def test_cache_reuses_deeper_and_wider(tmp_path):
    c = Cache(str(tmp_path / "c.sqlite"))
    fen = chess.STARTING_FEN
    c.put(Result(fen, 500_000, 3, [Line(1, 30, None, ["e2e4"]), Line(2, 20, None, ["d2d4"]), Line(3, 10, None, ["c2c4"])]), "x")
    hit = c.get(fen, "x", 100_000, 2)
    assert hit and hit.cached and len(hit.lines) == 2
    assert c.get(fen, "x", 1_000_000, 1) is None   # needs more nodes than stored
    assert c.get(fen, "y", 100_000, 1) is None     # other engine binary


def test_pgn_parsing():
    g, fens, moves = game_positions(PGN)
    assert len(fens) == 8 and moves[-1][0] == "Qxf7#"
    assert chess.Board(fens[-1]).is_checkmate()


def test_search_and_multipv(pool):
    r = pool.analyse([chess.STARTING_FEN], nodes=50_000, multipv=3, fresh=True)[0]
    assert len(r.lines) == 3 and len({l.pv[0] for l in r.lines}) == 3
    assert all(chess.Move.from_uci(l.pv[0]) in chess.Board().legal_moves for l in r.lines)


def test_mate_score_extraction(pool):
    r = pool.analyse(["6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"], nodes=50_000, fresh=True)[0]
    assert r.best.mate == 1 and r.best.value == 10_000 - 1 and r.best.pv[0] == "a1a8"


def test_reproducible_with_fixed_nodes(pool):
    fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
    a = pool.analyse([fen], nodes=40_000, fresh=True)
    pool.cache.mem.clear() if pool.cache.db is None else None
    b = EnginePool(workers=1, path=pool.path).analyse([fen], nodes=40_000, fresh=True)
    assert a[0].best.pv[0] == b[0].best.pv[0] and a[0].best.cp == b[0].best.cp


def test_dedupe_and_cache_hits(pool):
    fen = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    before = dict(pool.stats)
    pool.analyse([fen, fen, fen], nodes=30_000)
    pool.analyse([fen], nodes=30_000)
    assert pool.stats["searched"] - before["searched"] <= 1
    assert pool.stats["cached"] - before["cached"] >= 1


def test_game_analysis_end_to_end(pool):
    r = analyse_game(pool, PGN, Settings(nodes=50_000, critical_nodes=100_000))
    assert len(r["plies"]) == 7
    assert r["plies"][-1]["eval_white_after"] == 10_000          # mate on the board
    black_errors = [p for p in r["plies"] if p["mover"] == "black" and p["cls"]]
    assert black_errors, "3...Nf6?? allows mate and must be flagged"
    assert r["eval_graph"][-1] >= 97      # win% is clipped at +-1000 cp like lila


def test_deterministic_mode_independent_of_worker_count(pool):
    """Audit finding: with hash sharing, results depended on the number of workers. Deterministic mode must not."""
    from cu.engine import EnginePool
    g, fens, moves = game_positions(PGN)
    a = EnginePool(workers=1, path=pool.path, deterministic=True).analyse(fens, nodes=30_000)
    b = EnginePool(workers=2, path=pool.path, deterministic=True).analyse(fens, nodes=30_000)
    assert [x.best.pv[0] if x.best else None for x in a] == [x.best.pv[0] if x.best else None for x in b]
    assert [x.best.value if x.best else None for x in a] == [x.best.value if x.best else None for x in b]
