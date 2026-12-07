# Puzzle benchmark results (test split, first and only run)

Method: `docs/puzzles/benchmark.md`. Data: `benchmarks/puzzles/eval_test.json` (per puzzle) and
`solver_test.jsonl` (the solver's answers). 300 puzzles, 50 per rating band, Stockfish 17.1 at 1M nodes
(MultiPV 3) in the solver, 2M nodes in the evaluator's alternative check. Solver time: 2.2 s per puzzle.
The test split was run once, after the detector changes logged in `dev-iterations.md`; nothing was changed
afterwards.

## Overall

| Score | Value | Comment |
|---|---|---|
| first move | 1.00 | the engine finds every first move; says nothing about understanding |
| exact solution (all own moves) | 0.80 | the rest are other winning continuations later in the line |
| valid (incl. alternatives) | 1.00 | no alternative first moves were needed |
| objective (mate / advantage / equality) | 0.99 | after the dev fix "judge the goal by where the line ends" |
| motif hit (puzzles with a ground-truth motif, n = 213) | 0.78 | at least one solver motif equals a Lichess motif tag |
| motif precision | 0.55 | |
| motif recall | 0.72 | |
| unsupported claim rate | 0.50 | upper bound on hallucinations; see the agent review |
| **understood** (all 300) | **0.83** | valid + objective + motif (or no motif theme) |
| **understood, puzzles with a motif theme (n = 213)** | **0.77** | the stricter number |
| puzzles where the solver named no motif | 61 | silent rather than wrong |

## By difficulty (understood, puzzles with a motif theme)

| Rating band | n | understood | motif hit | precision | recall | exact |
|---|---|---|---|---|---|---|
| 400–800 | 47 | 0.96 | 0.96 | 0.88 | 0.96 | 0.96 |
| 800–1200 | 41 | 0.95 | 0.95 | 0.73 | 0.92 | 0.90 |
| 1200–1600 | 37 | 0.92 | 0.92 | 0.55 | 0.84 | 0.82 |
| 1600–2000 | 20 | 0.65 | 0.65 | 0.28 | 0.63 | 0.72 |
| 2000–2400 | 32 | 0.69 | 0.72 | 0.40 | 0.58 | 0.76 |
| 2400–3200 | 36 | 0.31 | 0.31 | 0.24 | 0.23 | 0.62 |

(The "understood" column is restricted to puzzles with a motif theme; the band totals in `eval_test.json`
include motif-free puzzles and are higher.)

## Where it fails

* **Missed motifs** (most frequent): defensive moves (26), forks (9), pins (8), discovered attacks (8), quiet
  moves (8), sacrifices (6), deflections (6), zwischenzug (4: undetectable from a FEN without the last move).
* **Unsupported claims** (most frequent): hanging piece (25), pin (24), removing the defender (15), fork (14),
  deflection (13). Part of these are correct chess that Lichess does not tag (e.g. capturing an undefended piece in a
  longer combination); the agent review below estimates the share.
* **Objective errors**: 4 of 300 (an "equality" puzzle described as winning material / promoting).

## Interpretation

* Up to about 1600 the system names the idea of a puzzle about as well as it names the move: the patterns are
  short and one detector usually fires.
* Above 2000 the engine still finds the move, but the detectors no longer recognise the idea (understood 31% at
  2400+). Long combinations mix several motifs, and our rules only look at the first moves of a settled line.
* Precision is the weak point: the solver says too much. For a coach, an unsupported claim is worse than silence, so
  the text layer should only use the top motif with evidence, and the detectors need stricter "does it matter" tests.

## Agent review of explanations and of the evaluator

See `agent-review.md` (filled after the separate explainer and grader agents finished).
