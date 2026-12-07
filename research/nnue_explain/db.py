"""Storage (WP2).

* SQLite for everything tabular (positions, games, evals, terms, features,
  searches, variations, concept registry, experiments).
* NumPy .npz shards for activations (too wide for SQL: 3072 values/position).
  The table `act_shards` maps (pos_id -> shard file, row) so activations stay
  linked to positions and to the exact engine/network that produced them.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time

import numpy as np

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS games (
  game_id     TEXT PRIMARY KEY,         -- stable hash of source + headers + moves
  source      TEXT,                     -- 'lichess-2025-01', 'twic-1580', 'selfplay', 'constructed'
  white TEXT, black TEXT, white_elo INT, black_elo INT,
  result TEXT, event TEXT, date TEXT, time_control TEXT, eco TEXT,
  split       TEXT                      -- 'train' | 'val' | 'test'  (assigned per GAME, never per position)
);

CREATE TABLE IF NOT EXISTS positions (
  pos_id      INTEGER PRIMARY KEY,
  game_id     TEXT REFERENCES games(game_id),
  ply         INT,
  fen         TEXT NOT NULL,
  pos_key     TEXT UNIQUE,              -- board+stm+castling+ep (no move counters) -> dedupe
  stm         TEXT, piece_count INT, nnue_bucket INT, phase INT,
  in_check    INT,
  origin      TEXT,                     -- 'game' | 'pv' | 'threat' | 'counterfactual' | 'constructed'
  parent_pos  INT,                      -- for pv/threat/counterfactual positions
  split       TEXT
);
CREATE INDEX IF NOT EXISTS ix_pos_game ON positions(game_id);

CREATE TABLE IF NOT EXISTS engine_runs (
  run_id      INTEGER PRIMARY KEY,
  role        TEXT,                     -- 'modern' | 'classical'
  engine      TEXT,                     -- id name reported by UCI
  binary_sha  TEXT,                     -- sha256 of the executable (exact build)
  network     TEXT,                     -- .nnue file name(s)
  options     TEXT,                     -- JSON
  created     REAL
);

CREATE TABLE IF NOT EXISTS static_evals (
  pos_id INT, run_id INT,
  nnue_cp_stm INT, psqt INT, positional INT,
  PRIMARY KEY (pos_id, run_id)
);

CREATE TABLE IF NOT EXISTS classical_terms (
  pos_id INT, run_id INT, term TEXT,
  w_mg REAL, w_eg REAL, b_mg REAL, b_eg REAL, t_mg REAL, t_eg REAL,
  blended_white REAL,                    -- (mg*phase + eg*(128-phase))/128, pawns, White persp.
  PRIMARY KEY (pos_id, run_id, term)
);

CREATE TABLE IF NOT EXISTS features (
  pos_id INT, version TEXT, name TEXT, value REAL,
  PRIMARY KEY (pos_id, version, name)
);

CREATE TABLE IF NOT EXISTS act_shards (
  pos_id INT, run_id INT, shard TEXT, row INT,
  PRIMARY KEY (pos_id, run_id)
);

CREATE TABLE IF NOT EXISTS searches (
  pos_id INT, run_id INT, nodes INT, rank INT,
  move TEXT, score_cp_stm INT, mate INT, depth INT, pv TEXT,
  PRIMARY KEY (pos_id, run_id, nodes, rank)
);

CREATE TABLE IF NOT EXISTS variations (
  var_id      INTEGER PRIMARY KEY,
  root_pos    INT,
  kind        TEXT,                     -- 'candidate' | 'threat' (null move)
  rank        INT,
  move        TEXT,
  score_cp_root INT,                    -- from the ROOT side-to-move perspective
  pv          TEXT
);
CREATE TABLE IF NOT EXISTS variation_steps (
  var_id INT, ply INT, pos_id INT, move_played TEXT,
  PRIMARY KEY (var_id, ply)
);

CREATE TABLE IF NOT EXISTS concepts (          -- the interpretation registry (WP6)
  concept_id  INTEGER PRIMARY KEY,
  name        TEXT,                     -- 'king_safety', 'component_L1_PC7', 'unknown_17'
  source      TEXT,                     -- 'classical' | 'feature' | 'discovered'
  layer       TEXT, bucket INT, method TEXT,     -- 'ridge_probe', 'pca', 'sae', ...
  direction   TEXT,                     -- path to .npy with the direction vector
  metrics     TEXT,                     -- JSON: r2_holdout, ci, control_r2, cf_agreement, ...
  status      TEXT,                     -- 'verified' | 'probable' | 'provisional' | 'unidentified' | 'rejected'
  interpretation TEXT,                  -- human description (for discovered patterns)
  created     REAL
);

CREATE TABLE IF NOT EXISTS experiments (
  exp_id INTEGER PRIMARY KEY, name TEXT, params TEXT, code_version TEXT,
  results TEXT, created REAL
);
"""


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Store:
    def __init__(self, root: str):
        self.root = root
        os.makedirs(os.path.join(root, "activations"), exist_ok=True)
        os.makedirs(os.path.join(root, "concepts"), exist_ok=True)
        self.con = sqlite3.connect(os.path.join(root, "research.sqlite"))
        self.con.executescript(SCHEMA)

    # ---------------------------------------------------------------- runs
    def register_run(self, role: str, engine: str, binary: str, network: str, options: dict) -> int:
        sha = sha256_file(binary)
        row = self.con.execute(
            "SELECT run_id FROM engine_runs WHERE role=? AND binary_sha=? AND options=?",
            (role, sha, json.dumps(options, sort_keys=True))).fetchone()
        if row:
            return row[0]
        cur = self.con.execute(
            "INSERT INTO engine_runs(role,engine,binary_sha,network,options,created) VALUES(?,?,?,?,?,?)",
            (role, engine, sha, network, json.dumps(options, sort_keys=True), time.time()))
        self.con.commit()
        return cur.lastrowid

    # ----------------------------------------------------------- positions
    def add_position(self, **kw) -> int:
        row = self.con.execute("SELECT pos_id FROM positions WHERE pos_key=?", (kw["pos_key"],)).fetchone()
        if row:
            return row[0]
        cols = ",".join(kw)
        cur = self.con.execute(f"INSERT INTO positions({cols}) VALUES({','.join('?' * len(kw))})",
                               tuple(kw.values()))
        return cur.lastrowid

    # --------------------------------------------------------- activations
    def write_act_shard(self, run_id: int, pos_ids: list[int], layers: dict[str, np.ndarray]) -> str:
        name = f"run{run_id}_{int(time.time() * 1000)}.npz"
        path = os.path.join(self.root, "activations", name)
        np.savez_compressed(path, pos_ids=np.array(pos_ids), **layers)
        self.con.executemany("INSERT OR REPLACE INTO act_shards VALUES(?,?,?,?)",
                             [(p, run_id, name, i) for i, p in enumerate(pos_ids)])
        self.con.commit()
        return name

    def load_activations(self, run_id: int, layer: str, pos_ids: list[int] | None = None):
        """Returns (pos_ids, matrix[n, d]) for one layer."""
        shards = [r[0] for r in self.con.execute(
            "SELECT DISTINCT shard FROM act_shards WHERE run_id=?", (run_id,))]
        ids, mats = [], []
        for s in shards:
            z = np.load(os.path.join(self.root, "activations", s))
            ids.append(z["pos_ids"])
            mats.append(z[layer])
        if not ids:
            return np.array([], dtype=int), np.zeros((0, 0))
        all_ids, mat = np.concatenate(ids), np.concatenate(mats)
        if pos_ids is not None:
            index = {p: i for i, p in enumerate(all_ids)}
            sel = [index[p] for p in pos_ids if p in index]
            return all_ids[sel], mat[sel]
        return all_ids, mat

    def commit(self):
        self.con.commit()
