# Agent review: explanation quality and evaluator reliability

Raw files: `benchmarks/puzzles/agent_review/` (inputs, outputs, the X/Y key).

## Setup

* **Sample**: 30 test puzzles, 5 per rating band (seed 42).
* **Explainer agent** (separate Claude instance): received only the solver's facts packet for each puzzle (FEN,
  engine line, objective, motifs with evidence, defences) — no solution, no themes, no rating — and was told to use
  only those facts. It dropped 2 motifs it considered wrong.
* **Grader agent** (another separate instance): received the FEN, the true Lichess solution, the Lichess themes and
  two explanations per puzzle in random order (X/Y): the rule-based text of the solver and the explainer agent's
  text. It could use python-chess to check claims, not an engine. It did not know which text came from which system.

## Results

| | Rule-based text | LLM text (same facts) |
|---|---|---|
| idea correct | 11 / 30 (37%) | 18 / 30 (60%) |
| idea partial | 15 | 10 |
| idea wrong | 4 | 2 |
| main motif correct | 21 / 30 | 26 / 30 |
| unsupported claims (total) | 14 | 12 |
| judged better | 2 | 16 (12 equal) |

## Evaluator reliability (Component B vs the grader)

| Automatic evaluator | Grader: correct | partial | wrong |
|---|---|---|---|
| understood = yes (25) | 11 | 11 | 3 |
| understood = no (5) | 0 | 4 | 1 |

The automatic evaluator is **too generous**: of the 25 puzzles it counts as understood, the grader calls only 11 fully
correct (44%) and 3 wrong. When the evaluator says "not understood", the grader agrees (no fully correct case). So the
headline "understood 0.83" is an upper bound; a stricter estimate from this sample is about 37% fully correct and
another 50% partly correct for the rule-based text.

## What the grader found wrong (rule-based text)

* **Wrong target**: the text names the most valuable piece captured anywhere in the settled line; when the engine line
  runs past the puzzle's point (or follows a sideline), the "target" is not what the puzzle wins (P18, P20, P25, P26).
* **"Best defence" differs from the puzzle line**: the engine's best defence after our move is sometimes not the
  reply in the Lichess solution; the grader counts that as unsupported. Both can be legitimate (the puzzle line is one
  defence), but the text should say "for example".
* **Motif claimed but not the point** (overloading P14, removing the defender P18, quiet move on a forced king move
  P23).
* **Silent on the real idea** when no detector fires (pawn endgames, promotion races, stopping a passed pawn).

## Conclusions

1. On the same verified facts, an LLM rephrasing was judged clearly better (60% vs 37% fully correct) and did not add
   more unsupported claims. The LLM's value is in *selecting and connecting* the facts, not in adding chess.
2. The weak point is upstream: wrong targets and over-reported motifs in the facts. Fixes: target = what the puzzle's
   *own* moves capture or mate (first 2–3 own moves), "for example" wording for defences, and the stricter
   "does it matter" tests.
3. The automatic evaluator must be reported together with this calibration; it cannot stand alone.

Limitations: 30 puzzles; both agents are instances of the same model family as the developer (independent in
information, not in training); the grader's chess judgement was not itself checked by a human.
