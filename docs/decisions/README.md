# Architectural decisions

## ADR-001 Node limits, not time limits
**Context.** The app uses `movetime` in some places; results then depend on the device.
**Decision.** The research pipeline searches with fixed node counts and Threads=1 per engine.
**Consequence.** Node limits alone are *not* enough: with hash sharing between positions, results depended on the number of workers and on cache history (the independent audit measured 44/95 evals and 4 classifications changing between 1 and 2 workers). **Correction:** `EnginePool(deterministic=True)` is now the default: every position is searched with a cleared hash and only exact cache matches are reused (`test_engine.py::test_deterministic_mode_independent_of_worker_count`). The faster fishnet-style hash reuse is available with `deterministic=False` and is not reproducible.

## ADR-002 Parallelism across positions, not threads inside one search
**Context.** 2–N cores. One multi-threaded search per position is non-deterministic and scales worse.
**Decision.** N single-threaded Stockfish processes, positions distributed in contiguous chunks, searched from the last ply backwards (as fishnet does) so the hash helps earlier positions.
**Consequence.** Near-linear scaling with cores (measured in `docs/benchmarks/engine.md`). Reverse-order hash reuse applies only in the non-deterministic mode (see ADR-001).

## ADR-003 Two passes
**Decision.** Pass 1: one line per position for every ply. Pass 2: MultiPV and more nodes only on critical positions.
**Consequence.** Alternatives where they matter, without paying MultiPV for every ply.

## ADR-004 Explanations by contrast, not by features
**Context.** E02 (correlation explanations ≈ chance) and E10 (the user's review).
**Decision.** An idea is stated only as the difference between two settled lines, a failing swapped move order, or a board rule with evidence squares.
**Consequence.** Statements are traceable, but traceable is not the same as true: the audit found false material counts from lines that stopped too early and misleading null-move claims. Corrections: lines are settled until nothing loose can be taken, material claims must agree with the engine score, and null-move claims need a relevance test. Quiet positional moves mostly get no explanation.

## ADR-005 Ground truth from Lichess's own tagger, solver independent of it
**Context.** The available puzzle mirror has no themes; the app's own categories would make the evaluation circular.
**Decision.** Recompute Lichess themes from the known solution with `ornicar/lichess-puzzler` (vendored, AGPL-3.0) and keep it out of every module the solver uses (`test_independence.py`).
**Consequence.** An external label set; its blind spots are Lichess's (e.g. no "prophylaxis" tag). **Caveat (audit):** independence is enforced only at the import level. Several dev-set changes (the 200 cp objective boundary, stricter motif rules) moved the solver towards the tagger's own rules, and the tagger's `cp` comes from the same engine as the solver. The objective score is therefore not evidence of understanding (an eval-threshold baseline scores 0.990).

## ADR-006 Piece values are a hidden signal
**Decision.** Removal / wall values and "surprise" are used to choose what to test, never printed in user-facing text.

## ADR-007 The LLM only rephrases verified facts
See `docs/llm/grounding.md`.

## ADR-008 Knowledge base in own words, positions verified
**Decision.** No copied book text; every FEN legal; endgame claims checked against Syzygy (≤ 4 pieces here) or the engine (marked).

## ADR-009 The app is not changed on this branch
**Decision.** All new work lives in `research/`, `knowledge/`, `third_party/`, `benchmarks/`, `docs/`. Porting proven parts into the JS app is a separate step after review.
