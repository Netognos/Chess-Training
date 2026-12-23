# Blind puzzle-understanding benchmark (method)

Results: `docs/puzzles/results.md` (filled from `benchmarks/puzzles/eval_test.json`).

## Question

Can the system, given only a position, identify *the idea* of a puzzle — whether there is a tactic, the motif,
the pieces and target involved, the opponent's defences and why it works — and not just the first move?

## Components

| Component | Code | Sees | Produces |
|---|---|---|---|
| A. Solver | `research/lab/solver.py`, `lab/scripts/run_solver.py` | the FEN only (the script reads only `id` and `fen` from the puzzle file) | first move, settled line, objective (mate / win material / promote / hold / improve), motifs with evidence squares, key pieces, target, the opponent's best defences, a text built from these facts |
| B. Evaluator | `research/lab/evaluator.py`, `lab/scripts/run_evaluator.py` | puzzle + Lichess solution + ground-truth themes + the solver's output | per-puzzle scores and summaries by rating band |
| Ground truth | `research/lab/groundtruth.py` → `third_party/lichess_tagger` | the known solution | Lichess's own theme tags |
| Independent check of B | separate Claude agent | a sample of puzzles, solutions, ground truth and solver explanations | its own grade per puzzle, compared with B's |

Independence is checked only at the import level by `research/lab/tests/test_independence.py` (no module on the solver
side imports the tagger or `lab.groundtruth`). The developer had read parts of the tagger's code, and several dev-set
changes converged on its rules (audit); the solver and the ground-truth `cp` use the same engine.

## Scores

* **exact**: the solver's own moves equal the solution's own moves.
* **first move**: the first move matches.
* **valid**: first move matches, or a deeper search (2M nodes) rates the solver's move as good as the solution
  (both mate, within 100 cp, or both ≥ +6 in a non-mate puzzle). Lichess puzzles are built to have one solution,
  so alternatives are rare.
* **objective**: the solver's goal matches the ground truth (mate / advantage / equality). *Not evidence of understanding*: the ground truth uses the same engine's eval and the same 200 cp boundary, and a baseline that only thresholds the eval scores 0.990 (audit).
* **motif hit**: at least one solver motif maps to a ground-truth motif theme (mapping in the knowledge base,
  `lichess_themes` per concept). Non-motif tags (length, endgame type, "kingsideAttack", mate-in-N …) are ignored.
* **unsupported claim rate**: solver motifs not in the ground truth, divided by all solver motifs. It covers motif *labels* only:
  a matching label with wrong evidence counts as supported, and targets/objectives/threat claims are not checked.
* **understood** (lenient): valid AND objective AND (motif hit OR the puzzle has no motif theme). Mate puzzles and
  puzzles without a motif tag are credited without any idea being named — so this metric is generous (audit).
* **strict understood** (added after the audit): non-mate puzzles with a motif tag only; valid AND motif hit.
  `lab/scripts/strict_metrics.py`.

## Data and leakage

* 300 test puzzles, 50 per rating band (400–800 … 2400–3200), disjoint from the 120 dev and 3,000 research puzzles.
* Detector development used the dev set. **Protocol breach (found by the audit):** after the first test run, detector
  changes motivated by the game review and the explanation review (which used test puzzles) were applied and the test
  set was re-scored (`*_test_refined*`), without logging. Correction: a fresh test sample (`test2.jsonl`, 300 puzzles never
  used before) was drawn and run once with the frozen post-audit code (`eval_test2.json`).
* The solver's engine settings are fixed before the run (1M nodes, MultiPV 3).

## What this benchmark cannot show

* Lichess puzzles are mostly tactical; strategic understanding is better tested on annotated games (Phase 7).
* The ground truth is itself rule-based. Agreement with it is agreement with Lichess's tagger, not with a human
  master; the agent review is a partial correction.
* A strong engine finds the move in almost every puzzle, so *move* accuracy says little about understanding; the
  motif and objective scores carry the information.
