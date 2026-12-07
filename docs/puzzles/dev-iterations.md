# Detector development on the dev set (log)

All changes below were made while looking at the **dev** split (120 puzzles) only, before the test split was
run for the first time. Files: `benchmarks/puzzles/eval_dev.json` (before) and `eval_dev_after_tuning.json` (after).

| Metric (dev, n = 120) | Before | After |
|---|---|---|
| first move | 1.00 | 1.00 |
| objective | 0.75 | 0.98 |
| motif hit | 0.78 | 0.73 |
| motif precision | 0.36 | 0.58 |
| motif recall | 0.64 | 0.68 |
| unsupported claim rate | 0.70 | 0.50 |
| understood | 0.63 | 0.78 |

## Changes and their reasons

1. **Objective by where the line ends.** 29 "equality" puzzles were called "win material": the solver regains
   material in a worse position, which only equalises. The goal is now judged by the final evaluation (< +2 pawns =
   equalise/hold), as in chess terms. (Lichess uses the same +2 boundary for its advantage/equality tags.)
2. **A motif must take part in the result.** Pins, forks and similar patterns occur incidentally in many lines. They
   are now reported only if they matter: a forked or pinned unit (or what it defends) is captured later in the line.
3. **Fork targets are pieces or the king**, not pawns (standard usage).
4. **Sacrifice ≠ exchange in progress.** Material counted in the middle of an exchange (we take back on the same
   square next) is not a sacrifice; the piece given must not be recaptured at once.
5. **Hanging piece = undefended**, not "defended but worth more than the capturer" (that is just winning material).
6. **Back-rank mate**: all escape squares on the next rank must be blocked by the king's own units.
7. **Quiet move**: no check, no capture, and no direct attack on an enemy piece (otherwise it is a threat, not a quiet move).
8. **Defensive resource**: a quiet only move in a balanced position; regaining material is not "defence".
9. **Knowledge-base mapping**: `double-attack` is a superset concept and is no longer mapped one-to-one to the Lichess
   `fork`/`discoveredAttack` tags (it double-counted misses).

## Not changed (known gaps, left for the test run to show)

* **Zwischenzug** cannot be detected from a FEN alone: the solver does not know the opponent's last move.
* **Promotion via advanced pawn** (`advancedPawn`) is only detected when a promotion happens inside the line.
* **Deflection / decoy / clearance** detectors are narrow and also over-report some ordinary sequences.
* Lichess's tagger is itself rule-based; several "unsupported" claims on dev are correct chess (e.g. a real clearance
  before a mate) but not tagged by Lichess. The agent review estimates how many.
