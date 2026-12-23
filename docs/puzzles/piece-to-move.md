# Puzzles without search: understanding the solution, and finding the piece

Script: `research/lab/scripts/piece_to_move.py`. Raw numbers: `benchmarks/piece_to_move.json`.

Following the user's framing, the project did not build an engine. Finding the move is the engine's job. Two
questions are asked here, and neither uses an engine:

1. **Understanding.** Given the known solution, does the structure name the right idea? The concept detectors run on
   the solution line, and the named concept is compared with the puzzle's Lichess motif themes.
2. **Piece to move.** From the information the system gathers statically, how often does it point at the right piece?

The piece predictors:

* **cues**: a rule score per legal move. It counts mate in one, safe captures, checks, promotions, attacks on two
  loose or bigger units, rescuing an attacked unit and one-ply detector hits, and subtracts for hanging the mover.
* **learned**: an MLP on the piece planes that predicts the from-square. It was trained on 23,875 training puzzles,
  with the test sets excluded.
* **both**: the sum of the two ranks.
* **baseline**: a random piece that has a legal move.

`test2` is the honest set: it was never used for tuning. `test` was used during detector development.

## test2 (300 puzzles)

| | All | Non-mate (210) |
|---|---|---|
| Random piece | 17% | 18% |
| **Cues: right piece first** | **60%** | **51%** |
| Cues: right piece in top 3 | 91% | 88% |
| Cues: exact move first | 40% | 29% |
| Learned: right piece first | 54% | 48% |
| Both: right piece first / top 3 | 59% / 93% | 50% / 91% |
| **Understanding of the known solution** (motif named) | **73%** (216 with a motif) | **53%** (126) |

By rating band (test2, 50 each):

| Band | Cues piece first | Both top 3 | Understood known line |
|---|---|---|---|
| 400–800 | 90% | 100% | 98% |
| 800–1200 | 68% | 98% | 95% |
| 1200–1600 | 52% | 90% | 89% |
| 1600–2000 | 56% | 96% | 53% |
| 2000–2400 | 50% | 88% | 56% |
| 2400+ | 42% | 88% | 24% |

On `test` the cues reach 67% for the piece first and 93% for the top 3. The detectors were tuned on that set.

## Reading

* **Finding the piece.**
  * Without any search, the static information points at the right piece first in about 6 of 10 puzzles, and has it
    in the top 3 in 9 of 10.
  * The exact move comes first in 4 of 10.
  * The learned model is no better than the rules, and combining the two adds little at the top.
* **Understanding is the stronger part up to about 1600.**
  * Given the solution, the structure names the right idea in 9 of 10 puzzles.
  * Above 1600 it drops to about half, and to a quarter above 2400.
  * There the ideas are combinations (deflection, then pin, then a quiet move) that the detectors only see in pieces.
* **The gap between the two** shows why the engine finds the move and the structure explains it. At 2000+, the piece
  is right in half the puzzles, but the idea is named in only half of the cases where the structure is handed the
  answer.

## Caveats

* Mate puzzles count as understood when mate is detected on the line. That is easy, so the non-mate column is the
  stricter number.
* The labels come from the Lichess tagger, which is itself rule-based. 50 puzzles per band gives about ±14 percentage
  points of uncertainty.
