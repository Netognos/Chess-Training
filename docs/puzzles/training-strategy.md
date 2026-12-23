# Training strategy: a puzzle-pattern recognition model

Results of the first run: `recognizer-results.md`. Code: `research/lab/scripts/train_recognizer.py`.

## 1. Goal and role in the system

The rule-based detectors (`lab/concepts.py`) explain *with evidence* (squares, pieces, the line), but they miss many
patterns (recall 0.4–0.7 for pins, deflections, quiet and defensive moves) and over-report others (precision ≈ 0.53).
A learned recognizer has the opposite profile: it can rank positions by "this looks like a pin" without being able to
say why.

So the model gets one job: **propose** which pattern is probably present (a hint). A detector or an engine test must
then **confirm** it with evidence before anything is said to a user ("hint then verify"). The model never produces
text and never overrules a detector.

Questions this strategy answers:
1. Can a model learn the Lichess patterns from puzzles, and how well per pattern and per rating?
2. Does it recognise **the same** patterns as the detectors (agreement), or different ones (complementary)?
3. Does combining them (union, or hint-then-verify) beat either alone?

## 2. Data

| Item | Choice | Why |
|---|---|---|
| Source | Lichess puzzle database (CC0) via the GitHub mirror (24,595 puzzles here); the full database (≈ 5M, themes included) when `database.lichess.org` is reachable | real-game tactics, rated, open licence |
| Labels | Lichess themes recomputed from the known solution with Lichess's own tagger (`lab/groundtruth.py`) | external labels; the same ones Lichess shows |
| Targets | motif themes only (fork, pin, skewer, discovered attack, deflection, attraction, hanging piece, sacrifice, quiet move, defensive move, trapped piece, back-rank mate, mate, advanced pawn, intermezzo, capturing defender, double check, x-ray, clearance, interference) with ≥ 150 training examples | advantage/equality/length/endgame-type tags are not patterns |
| Evaluation placeholder | motif tags do not depend on the evaluation, so no engine is needed to label training data (the eval only decides advantage/equality) | labelling 21k puzzles takes ≈ 2 minutes |

## 3. Splits and leakage rules

* **Frozen test sets**: `test2` (fresh, 300, primary) and `test` (300, secondary). Never used for training, threshold
  choice or model selection. `dev` (120) is excluded from training too.
* **Training**: every other puzzle of the mirror (≈ 20,900). **Validation**: a random 10% of training, used for early
  stopping and for choosing one decision threshold per theme (max F1).
* Split by puzzle id. Lichess generates at most a few puzzles per game, so game-level leakage is small; with the full
  database, split by source game id.
* The model receives the **position and the first move of the solution**. At inference the solver gets that move from
  Stockfish (the engine finds the first move in 100% of the test puzzles), so this is not extra information. A
  "position only" variant is trained as an ablation.
* **Circularity warning**: the detectors were tuned on the dev set towards the same tagger rules; agreement between
  model and detectors is therefore partly agreement with the same labeller. The comparison is reported per pattern and
  read together with the human/agent reviews.

## 4. Inputs

| Variant | Features |
|---|---|
| position + move (main) | 12×64 piece planes before the move and after it (side-to-move view, board mirrored for Black), from/to squares, capture/check/promotion flags (1,667 binary) + 101 hand-written board features after the move |
| position only (ablation) | 12×64 planes before the move + 101 board features |

No engine features: Phase 5 showed that engine features mostly encode the solution itself (circular), and they cost
170 ms per position.

## 5. Models, in stages

1. **Linear** (logistic regression per theme, SGD): baseline, interpretable weights.
2. **MLP** (256–128, early stopping): this run (CPU only, 2 cores).
3. **CNN / small transformer on board planes** with multi-task heads: needs a GPU and the full Lichess database; the
   inputs above are already in plane form.
4. **Curriculum by rating** (train on easy puzzles first, then harder) only if stage 3 shows the hard bands lagging.

Class imbalance: balanced class weights (linear) and per-theme thresholds chosen on validation (both models).

## 6. Evaluation

Per theme on `test2` and `test`: ROC-AUC, F1, precision, recall (and by rating band once the sample is larger).
Against the detectors on the **same puzzles** (the solver's stored motifs):

* agreement and Cohen's κ (model vs detector), per pattern
* F1 against the ground truth of: model, detector, union (either fires), hint-then-verify (both fire)
* cases where only the model is right / only the detector is right

Decision rule for using the model in the product: a pattern is used as a hint only if hint-then-verify has higher
precision than the detector alone on `test2` **and** the gain is confirmed on a new fresh sample.

## 7. Iteration loop

train on the training split → choose thresholds on validation → evaluate once on `test2` → analyse disagreements on
the dev set (never on test) → change features/model → draw a new fresh test sample for the next evaluation. Every
change and every test use is logged in `recognizer-results.md`.

## 8. Risks

* Label noise: the tagger is rule-based (the audit showed genuine back-rank mates it misses).
* Small test samples: 300 puzzles, some patterns have < 15 positives (wide uncertainty).
* A model that recognises a pattern is not an explanation; without a verifying detector it must stay silent.
