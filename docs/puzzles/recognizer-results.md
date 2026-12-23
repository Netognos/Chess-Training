# Recognition model — results (run 1)

Strategy: [training-strategy.md](training-strategy.md). Raw numbers: `benchmarks/recognizer/report.json`.
Script: `research/lab/scripts/train_recognizer.py`.

## Setup

* Training data: 21,488 Lichess puzzles. Validation: 2,387 puzzles. The test, test2 and dev sets are excluded.
* Labels: the 16 motif themes from the vendored Lichess tagger.
* Input: board planes before and after the key move, the move itself, flags and 101 board features.
* Models:
  * logistic regression and an MLP (256, 128);
  * thresholds per theme are tuned on validation;
  * `test2` (300 puzzles) is used once.

## 1. Does the model learn the patterns? (test2)

| Variant | macro AUC | macro F1 |
|---|---|---|
| position+move / MLP | **0.83** | **0.35** |
| position+move / logistic | 0.81 | 0.27 |
| position only / MLP | 0.77 | 0.28 |
| position only / logistic | 0.73 | 0.22 |

* Knowing the move matters: AUC is 0.06–0.08 lower without it.
* The model ranks well (AUC 0.8–0.99) for most themes, but precision is weak, which keeps F1 low.

Best model, per theme (test2):

* **Strong**:
  * mate: AUC 0.95, F1 0.81;
  * back-rank mate: AUC 0.99, F1 0.60;
  * hanging piece: AUC 0.94, F1 0.60;
  * advanced pawn: AUC 0.96, F1 0.63;
  * fork: AUC 0.83, F1 0.57.
* **Medium**: quiet move (F1 0.45), defensive move (0.39), intermezzo (0.31), discovered attack (0.29), attraction (0.29).
* **Weak or absent**:
  * pin (0.22), deflection (0.11) and sacrifice (0.25) are weak;
  * skewer, trapped piece and clearance score F1 0, with fewer than 5 positives on test2 and little training data.

## 2. Does the model see the same patterns as the built structure (the detectors)?

There are two comparisons:

* **test2**: 300 puzzles. The detectors run on the solver's own line, which is the realistic setting.
* **Validation, solution line**: 2,387 puzzles. The detectors run on the known correct line, which is a larger sample.

The validation figures come from the set the thresholds were tuned on, so they slightly favour the model. On this sample the mate detector is trivially exact.

| Pattern | κ model↔detector | F1 model | F1 detector | Precision detector → hint+verify | Verdict |
|---|---|---|---|---|---|
| mate | 0.80 | 0.86 | 1.00 | 1.00 → 1.00 | **same pattern** |
| fork | 0.47 (test2 0.60) | 0.51 | **0.82** | 0.86 → 0.88 | same pattern, detector better |
| back-rank mate | 0.39 | 0.72 | 0.58 | 0.41 → **0.96** | same pattern, model removes detector false positives |
| hanging piece | 0.37 | 0.40 | 0.49 | 0.32 → **0.52** | partly the same; hint+verify best |
| advanced pawn | 0.36 | 0.46 | 0.61 | 1.00 → 1.00 | partly the same |
| skewer | 0.32 | 0.38 | **0.68** | 0.56 → 0.84 | detector better |
| attraction | 0.22 | 0.30 | **0.69** | 0.54 → 0.91 | detector better |
| discovered attack | 0.20 | 0.29 | **0.60** | 0.49 → 0.77 | detector better |
| trapped piece | 0.17 | 0.30 | **0.65** | 0.48 → 1.00 | detector better |
| quiet move | 0.17 | **0.40** | 0.29 | 0.41 → 0.55 | **different**; model finds 65 the detector misses |
| sacrifice | 0.16 | 0.32 | 0.42 | 0.41 → 0.59 | different |
| pin | 0.03 | 0.29 | 0.23 | 0.22 → 0.56 | **not the same**; both weak |
| deflection | −0.01 | 0.27 | 0.26 | 0.29 → 0.50 | **not the same**; both weak |
| defensive move | — | **0.38** | 0 (no detector) | — | model only |
| intermezzo | — | **0.19** | 0 (no detector) | — | model only |
| clearance | — | 0 | 0 (detector experimental) | — | neither |

## Conclusions

1. **The same pattern is found** for mate, fork and back-rank mate, and partly for hanging piece and advanced pawn. A model that learns from puzzles alone ends up near the hand-built rules. That confirms these detectors measure what Lichess means by the tag.
2. **The detectors are clearly better** for the geometric tactics: fork, skewer, discovered attack, attraction and trapped piece. They should stay the source of truth.
3. **The model sees something the structure does not**:
   * on quiet move, defensive move and intermezzo, the model is right on 65, 104 and 7 validation puzzles where the detector is silent;
   * these are the "plan" patterns the game notes were weakest on;
   * next step: build a detector for defensive move and intermezzo, using the model's positive cases as development examples.
4. **Pin and deflection disagree** (κ ≈ 0): the model and the detector find different puzzles, and both are weak. The pin detector over-fires. Pinned pieces are common, but the tag means the pin decides the puzzle. Its "does it matter" test needs tightening.
5. **Combination rule**:
   * hint-then-verify (report only when both fire) raises precision for every pattern that has a detector, for example back-rank 0.41 → 0.96, hanging piece 0.32 → 0.52 and pin 0.22 → 0.56. It costs recall.
   * Following the decision rule, the model is used as a **precision filter** for back-rank mate and hanging piece. That gives the best F1 on both test2 and validation. Elsewhere the detector stays alone.
   * Each of these choices still has to be confirmed on a new fresh sample before it goes into the product.

## Caveats

* The labels come from the Lichess tagger, which is itself rule-based. "Agreement with ground truth" therefore means agreement with another set of rules, not with a human coach.
* The test2 counts are small: skewer has 3 positives and deflection 10. The validation sample is used for the comparison table because it is 8× larger.
* A model that recognises a pattern does not explain it. The explanation layer only speaks when a detector or the engine line confirms the pattern.
