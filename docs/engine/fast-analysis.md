# Fast engine analysis

Code: `research/cu/engine.py` (pool + cache), `research/lab/gameanalysis.py` (game analysis),
`research/cu/scoring.py` (Lichess formulas). Benchmarks: `docs/benchmarks/engine.md`.

## Why the old research pipeline took 15–40 minutes per game

`annotate_game_v2/v3.py` ran the full explanation machinery (dozens of searches: pass tests, piece removals
with Fairy-Stockfish, contrast lines, MultiPV) on **every** move, sequentially, in one engine process, with
deep searches (2M nodes in places) and no cache. Measured: 23–33 plies in 6–7 minutes, i.e. about 16–27 minutes per
game (the user experienced ~15 minutes), plus a separate evaluation pass. Note that this compares research scripts;
the app's own browser analysis (7–12 s per game, no explanations) was never slow.

## How Lichess does it (fishnet), and what we reuse

Read from the fishnet source (github.com/lichess-org/fishnet, GPL-3.0):

* The server sends a game as a batch with a **node limit** per position (not a time limit), optional depth and
  MultiPV.
* The client splits the positions into **chunks**, **reverses** them ("for backwards analysis") and analyses each
  chunk with one engine after `ucinewgame`; one already-analysed position is repeated at the chunk border so the
  hash is warm.
* Many clients work in parallel, each on its own chunks.

We copy the three ideas that matter on one machine: node limits, reverse-order chunks with a shared hash, and one
single-threaded engine per core. The app (browser) already reuses Lichess server evaluations from PGN `%eval`
comments; the Python pipeline adds a persistent position cache.

## Design

| Feature | Implementation |
|---|---|
| PGN input | `game_positions()` (python-chess) |
| Engine | Stockfish 17.1, one process per worker, Threads=1, Hash 64 MB |
| Limits | `nodes` per position (pass 1, default 300k), `critical_nodes` (pass 2, default 1M) |
| Parallelism | `multiprocessing` pool (forkserver), positions split into contiguous chunks, one chunk per worker |
| Hash reuse | only with `deterministic=False`: each chunk last-to-first without `ucinewgame` (fishnet style, faster, not reproducible). Default `deterministic=True`: cleared hash per position |
| Dedupe | identical positions (FEN without counters) in one request are searched once |
| Cache | SQLite: (position key, engine binary hash, nodes, multipv) → lines; deterministic mode reuses exact matches only, the fast mode also deeper/wider results |
| MultiPV | pass 2 only: critical positions (inaccuracy or worse, ≥ 20% win-chance swing) get MultiPV 3 at `critical_nodes`; positions where the best move was played get MultiPV 3 at `nodes` to detect only-moves |
| Classification | Lichess win% (`0.00368208`), accuracy formula, inaccuracy/mistake/blunder at 5/10/15 win% drop (as in the app) |
| Critical moments | classified moves, swings ≥ 20 win%, only moves (gap ≥ 15 win% to the 2nd move) |
| Output | JSON per game: per-ply eval, best move, PV (SAN), win%, accuracy, class, reasons, alternatives; eval graph; per-side summary; timing |
| Background | `scripts/review_game.py` writes a JSON/Markdown file; can be run with `nohup` and its result read later; the cache makes re-runs instant |
| Understanding layer | separate (`lab/understand.py`), runs only on critical plies |

## Settings trade-off (summary, see the benchmark)

* 300k nodes per position is the default: about 0.23 s per position on one core, mean eval error ~21 cp against
  a 3M-node reference.
* 1M nodes halves the eval error but triples the time.
* Inaccuracy/mistake labels flip easily near the thresholds at *any* node count (agreement with the reference
  only 26–46%); this is a property of threshold classification, not of the speed setting. Reported honestly in the
  benchmark; it matters for "what went wrong" statistics, much less for the critical moments the coach explains.
