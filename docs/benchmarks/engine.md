# Engine benchmark

Raw data: `benchmarks/engine_benchmark.json` (script `research/lab/scripts/bench_engine.py`).
Machine: 2 CPU cores, 7.8 GB RAM, no GPU. Stockfish 17.1 (x86-64, native), Threads=1 per worker, 2 workers, Hash 64 MB.
Games: 8 games, 711 plies, 719 positions (`benchmarks/games/`: Kasparov–Deep Blue 1997 (6), Nepomniachtchi–Ding 2023
game 1, the user's game). Reference: 3M nodes per position, single PV, on the 3 shortest games (215 plies; 9 minutes).

## Speed

| Nodes / position (pass 1) | Total, 8 games | Per game | Pass 1 | Pass 2 (MultiPV 3, critical) | ms / position (pass 1) | Positions / s | CPU | Peak RAM | Re-run (cache) |
|---|---|---|---|---|---|---|---|---|---|
| 50k | 77 s | 9.6 s | 31 s | 46 s | 43 | 23.4 | 92% | 729 MB | 0.5 s |
| 150k | 161 s | 20 s | 85 s | 76 s | 119 | 8.4 | 95% | 737 MB | 0.5 s |
| **300k (default)** | **291 s** | **36 s** | 167 s | 123 s | 233 | 4.3 | 94% | 738 MB | 0.6 s |
| 1M | 842 s | 105 s | 534 s | 309 s | 742 | 1.35 | 95% | 739 MB | 0.5 s |

* **Scaling**: 3 games at 300k: 1 worker 217 s, 2 workers 110 s (×1.97).
* **Cache**: a second run of the same 8 games takes about half a second (every position comes from SQLite / memory);
  shared opening positions across games are searched once.
* Pass 2 searches about 365 extra positions (critical positions at 1M nodes + only-move checks at the pass-1 node count).

## Accuracy against the 3M-node reference (215 plies)

| Nodes | Mean abs eval error (cp, clipped ±1000) | Same best move | Same move label (on plies flagged by either) |
|---|---|---|---|
| 50k | 33.1 | 69.8% | 26% (23 flagged plies) |
| 150k | 24.6 | 73.5% | 30% |
| 300k | 21.3 | 74.9% | 41% |
| 1M | 12.4 | 79.5% | 46% |

Interpretation: the evaluation itself converges well (≈ 21 cp at the default). Best-move disagreement is mostly between
near-equal moves. **Move labels (inaccuracy/mistake/blunder) are unstable at every setting**: a move whose win% drop is
near a threshold flips class with small eval changes. This affects per-game counts of inaccuracies, not the detection
of large errors; it is a property of threshold classification that Lichess shares.

## Full game review (engine + explanations)

| Pipeline | User's game (95 plies) | Notes |
|---|---|---|
| Old research scripts (`annotate_game_v2/v3.py`) | ≈ 16–27 min (measured 23–33 plies in 6–7 min) | every step for every move, one engine, no cache |
| New, fast mode (`review_game.py`) | **55 s** (engine 33 s, explanations 17 s, knowledge 5 s) | explanations only on critical moves |
| New, deep mode (`--deep`) | ≈ 2.5 min (user's game) to 5 min (Nepomniachtchi–Ding, 98 plies), uncached | explanation steps on every non-forced move |
| Browser app (Stockfish 19 lite WASM, 1 thread) | 7–12 s per game (README) | single PV, depth target, no explanations |

Speed-up of the research review: about 17–30× (fast mode) and 3–11× (deep mode), with deterministic node limits.
