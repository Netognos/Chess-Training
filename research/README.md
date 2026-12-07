# research/ — chess-understanding system (Python)

* `cu/` — the system built on this branch: `engine.py` (Stockfish pool + cache), `gameanalysis.py` (Lichess-style
  analysis), `scoring.py`, `knowledge.py`, `concepts.py` (detectors), `understand.py` (game explanations),
  `solver.py` / `evaluator.py` / `groundtruth.py` (puzzle benchmark), `features.py` (representation research).
* `nnue_explain/` — earlier research code (NNUE activations, probes, piece values, why_not, teaching layers), kept as is.
* `scripts/` — runnable entry points (see `docs/architecture/overview.md` → Running); `scripts_legacy/` — old scripts.
* `tests/` — `python -m pytest -q` (engine tests need `STOCKFISH`).
* `engine_patch/` — Stockfish 17.1 patch that dumps NNUE activations (only needed for the NNUE experiments).
* `data/` — downloaded data (not committed): `bash scripts/fetch_data.sh`.

Optional: `--polyglot` for `review_game.py` takes any polyglot opening book (none is shipped: the one used in the
benchmarks has no clear licence).
