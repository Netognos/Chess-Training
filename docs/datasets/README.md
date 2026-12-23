# Datasets

| Dataset | Where | Size | Licence | Used for |
|---|---|---|---|---|
| Lichess puzzles (FeXd mirror) | downloaded by `research/scripts/fetch_data.sh` | 24,595 (id, FEN, moves, rating 400–3000+) | CC0 (Lichess open database) | puzzle benchmark, representation research, KB examples |
| Puzzle splits | `benchmarks/puzzles/{test,dev,research}.jsonl` | 300 / 120 / 3,000 | CC0 | see below |
| Benchmark games | `benchmarks/games/*.pgn` | 8 games, 711 plies | game scores are facts; files from python-chess test data (GPL-3.0) + the user's own game | engine benchmark, game review |
| Self-play research data | not in the repository (`run1/`, 1,192 positions, 150 games) | | own | E01–E09 (pilot) |
| Lichess openings list | `knowledge/openings/lichess_openings.tsv` | 3,865 lines | CC0 | opening names, book moves |
| Syzygy 3–4 piece tables | downloaded (python-chess test data) | 5.7 MB | free | endgame verification |

## Puzzle splits and leakage rules

* Stratified by rating band: 400–800, 800–1200, 1200–1600, 1600–2000, 2000–2400, 2400–3200.
* `test`: 50 per band (300). Intended only for the final numbers. The rule "no change after looking at test results" was broken once (see `docs/puzzles/benchmark.md`); a fresh sample `test2` (300, seed 20261208, never used before) was therefore drawn and run once.
* `dev`: 20 per band (120). Allowed for developing and debugging detectors.
* `research`: 3,000 others. Used by the representation experiments (Phase 5), never for the benchmark.
* All three are disjoint by puzzle id; fixed seed 20261207.
* Ground-truth themes are recomputed with Lichess's tagger from the known solution (`lab/groundtruth.py`); the evaluation needs an engine eval of the puzzle position (300k nodes) to tell "crushing/advantage/equality" apart, exactly like Lichess's generator.

## Known biases

* Lichess puzzles come from real games and favour tactics that a single engine line can verify; quiet strategic ideas are rare and "prophylaxis" is not a Lichess theme.
* The tagger's motif tags are rule-based and incomplete (it misses some motifs and occasionally mislabels), so "unsupported" solver claims are an upper bound on hallucinations; a manual sample estimates the real rate.
