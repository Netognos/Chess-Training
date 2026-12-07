"""Dataset construction (WP2): PGN ingestion, sampling, leakage-safe splits,
and batch extraction of engine data for stored positions."""
from __future__ import annotations

import hashlib
import io
import random

import chess
import chess.pgn
import numpy as np

from .db import Store
from .engines import ClassicalEngine, ModernEngine, blend, sf_phase
from .features import FEATURE_VERSION, compute_features


def pos_key(board: chess.Board) -> str:
    """Position identity without move counters (dedupes transpositions)."""
    return " ".join(board.fen().split()[:4])


def split_for(game_id: str, val_pct: int = 15, test_pct: int = 15) -> str:
    """Deterministic split per GAME. All positions of a game share its split,
    which prevents the most common leakage (near-identical neighbouring plies).
    For stricter control also group by opening family (see roadmap WP2)."""
    h = int(hashlib.sha1(game_id.encode()).hexdigest(), 16) % 100
    return "test" if h < test_pct else "val" if h < test_pct + val_pct else "train"


def _game_id(source: str, game: chess.pgn.Game) -> str:
    moves = " ".join(m.uci() for m in game.mainline_moves())
    hd = game.headers
    raw = f"{source}|{hd.get('Site','')}|{hd.get('White','')}|{hd.get('Black','')}|{hd.get('Date','')}|{moves}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def ingest_pgn(store: Store, pgn_text_or_file, source: str, per_game: int = 6,
               skip_opening_plies: int = 10, min_elo: int = 0, max_games: int | None = None,
               seed: int = 0) -> int:
    """Sample `per_game` positions from each game (after the opening book phase).
    Few positions per game = more diverse dataset and less within-game correlation."""
    rng = random.Random(seed)
    fh = io.StringIO(pgn_text_or_file) if isinstance(pgn_text_or_file, str) else pgn_text_or_file
    n_games = n_pos = 0
    while True:
        game = chess.pgn.read_game(fh)
        if game is None or (max_games and n_games >= max_games):
            break
        hd = game.headers
        try:
            elos = [int(hd.get("WhiteElo", 0)), int(hd.get("BlackElo", 0))]
        except ValueError:
            elos = [0, 0]
        if min(elos) < min_elo:
            continue
        gid = _game_id(source, game)
        split = split_for(gid)
        store.con.execute(
            "INSERT OR IGNORE INTO games VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (gid, source, hd.get("White"), hd.get("Black"), elos[0], elos[1], hd.get("Result"),
             hd.get("Event"), hd.get("Date"), hd.get("TimeControl"), hd.get("ECO"), split))
        board = game.board()
        candidates = []
        for ply, mv in enumerate(game.mainline_moves(), start=1):
            board.push(mv)
            if ply > skip_opening_plies and not board.is_game_over():
                candidates.append((ply, board.copy(stack=False)))
        for ply, b in rng.sample(candidates, min(per_game, len(candidates))):
            store.add_position(
                game_id=gid, ply=ply, fen=b.fen(), pos_key=pos_key(b),
                stm="w" if b.turn else "b", piece_count=len(b.piece_map()),
                nnue_bucket=(len(b.piece_map()) - 1) // 4, phase=sf_phase(b),
                in_check=int(b.is_check()), origin="game", split=split)
            n_pos += 1
        n_games += 1
    store.commit()
    return n_pos


def selfplay_pgn(engine: ModernEngine, n_games: int, nodes: int = 4000, seed: int = 1,
                 random_plies: int = 8, max_plies: int = 160) -> str:
    """Quick synthetic games (for testing the pipeline when no PGN database is at hand).
    Random opening moves -> diverse structures; then a weak fixed-node engine plays on."""
    rng = random.Random(seed)
    out = []
    for g in range(n_games):
        board = chess.Board()
        game = chess.pgn.Game()
        game.headers.update({"Event": "selfplay", "White": "sf", "Black": "sf", "Round": str(g)})
        node = game
        for ply in range(max_plies):
            if board.is_game_over(claim_draw=True):
                break
            if ply < random_plies:
                mv = rng.choice(list(board.legal_moves))
            else:
                lines = engine.search(board.fen(), nodes=nodes, multipv=3)
                # mild randomness among near-equal moves
                good = [l for l in lines if l.score_cp_stm >= lines[0].score_cp_stm - 30]
                mv = chess.Move.from_uci(rng.choice(good).move)
            board.push(mv)
            node = node.add_variation(mv)
        game.headers["Result"] = board.result(claim_draw=True)
        out.append(str(game))
    return "\n\n".join(out)


def extract_all(store: Store, modern: ModernEngine, classical: ClassicalEngine,
                modern_run: int, classical_run: int, shard_size: int = 2000,
                search_nodes: int | None = None) -> int:
    """Fill static evals, activations, classical terms and features for every
    position that does not have them yet."""
    todo = store.con.execute(
        "SELECT pos_id, fen FROM positions WHERE pos_id NOT IN "
        "(SELECT pos_id FROM act_shards WHERE run_id=?)", (modern_run,)).fetchall()
    buf_ids, buf = [], {k: [] for k in ("l1", "fc0", "l2", "fc1", "ac1")}

    def flush():
        if not buf_ids:
            return
        layers = {
            "l1": np.array(buf["l1"], dtype=np.uint8),
            "l2": np.array(buf["l2"], dtype=np.uint8),
            "ac1": np.array(buf["ac1"], dtype=np.uint8),
            "fc0": np.array(buf["fc0"], dtype=np.int32),
            "fc1": np.array(buf["fc1"], dtype=np.int32),
        }
        store.write_act_shard(modern_run, list(buf_ids), layers)
        buf_ids.clear()
        for v in buf.values():
            v.clear()

    for pos_id, fen in todo:
        board = chess.Board(fen)
        a = modern.activations(fen)
        store.con.execute("INSERT OR REPLACE INTO static_evals VALUES(?,?,?,?,?)",
                          (pos_id, modern_run, a.nnue_cp_stm, a.psqt, a.positional))
        buf_ids.append(pos_id)
        for k in buf:
            buf[k].append(getattr(a, k))

        tr = classical.trace(fen)
        ph = sf_phase(board)
        for term, v in tr.terms.items():
            store.con.execute(
                "INSERT OR REPLACE INTO classical_terms VALUES(?,?,?,?,?,?,?,?,?,?)",
                (pos_id, classical_run, term, v["w_mg"], v["w_eg"], v["b_mg"], v["b_eg"],
                 v["t_mg"], v["t_eg"], blend(v["t_mg"], v["t_eg"], ph)))

        feats = compute_features(board)
        store.con.executemany("INSERT OR REPLACE INTO features VALUES(?,?,?,?)",
                              [(pos_id, FEATURE_VERSION, k, v) for k, v in feats.items()])
        if search_nodes:
            for l in modern.search(fen, nodes=search_nodes, multipv=1):
                store.con.execute(
                    "INSERT OR REPLACE INTO searches VALUES(?,?,?,?,?,?,?,?,?)",
                    (pos_id, modern_run, search_nodes, l.rank, l.move, l.score_cp_stm, l.mate,
                     l.depth, " ".join(l.pv)))
        if len(buf_ids) >= shard_size:
            flush()
            store.commit()
    flush()
    store.commit()
    return len(todo)
