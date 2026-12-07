# Blind puzzle-understanding benchmark (method)

Results: `docs/puzzles/results.md` (filled from `benchmarks/puzzles/eval_test.json`).

## Question

Can the system, given only a position, identify *the idea* of a puzzle — whether there is a tactic, the motif,
the pieces and target involved, the opponent's defences and why it works — and not just the first move?

## Components

| Component | Code | Sees | Produces |
|---|---|---|---|
| A. Solver | `research/cu/solver.py`, `scripts/run_solver.py` | the FEN only (the script reads only `id` and `fen` from the puzzle file) | first move, settled line, objective (mate / win material / promote / hold / improve), motifs with evidence squares, key pieces, target, the opponent's best defences, a text built from these facts |
| B. Evaluator | `research/cu/evaluator.py`, `scripts/run_evaluator.py` | puzzle + Lichess solution + ground-truth themes + the solver's output | per-puzzle scores and summaries by rating band |
| Ground truth | `research/cu/groundtruth.py` → `third_party/lichess_tagger` | the known solution | Lichess's own theme tags |
| Independent check of B | separate Claude agent | a sample of puzzles, solutions, ground truth and solver explanations | its own grade per puzzle, compared with B's |

Independence is enforced by `research/tests/test_independence.py` (no module on the solver side imports the
tagger or `cu.groundtruth`). The concept detectors were written from the knowledge-base definitions, not from the
tagger's code.

## Scores

* **exact**: the solver's own moves equal the solution's own moves.
* **first move**: the first move matches.
* **valid**: first move matches, or a deeper search (2M nodes) rates the solver's move as good as the solution
  (both mate, within 100 cp, or both ≥ +6 in a non-mate puzzle). Lichess puzzles are built to have one solution,
  so alternatives are rare.
* **objective**: the solver's goal matches the ground truth (mate / advantage / equality).
* **motif hit**: at least one solver motif maps to a ground-truth motif theme (mapping in the knowledge base,
  `lichess_themes` per concept). Non-motif tags (length, endgame type, "kingsideAttack", mate-in-N …) are ignored.
* **unsupported claim rate**: solver motifs not in the ground truth, divided by all solver motifs. An *upper bound*
  on hallucinations, because the tagger misses motifs; the agent review estimates the real rate.
* **understood**: valid AND objective AND (motif hit OR the puzzle has no motif theme). A correct first move
  without the right idea does not count.

## Data and leakage

* 300 test puzzles, 50 per rating band (400–800 … 2400–3200), disjoint from the 120 dev and 3,000 research puzzles.
* No detector or threshold was tuned on the test set. Detector development used the dev set only.
* The solver's engine settings are fixed before the run (1M nodes, MultiPV 3).

## What this benchmark cannot show

* Lichess puzzles are mostly tactical; strategic understanding is better tested on annotated games (Phase 7).
* The ground truth is itself rule-based. Agreement with it is agreement with Lichess's tagger, not with a human
  master; the agent review is a partial correction.
* A strong engine finds the move in almost every puzzle, so *move* accuracy says little about understanding; the
  motif and objective scores carry the information.
