# ML project: a network that learns the idea behind a puzzle

Code: `ml/chessml/`. Lab notebook (every generation, every hypothesis and why): [lab-notebook.md](lab-notebook.md).
Models: `ml/models/idea_net_g10.pt` (current best, v3), `idea_net_g8.pt` (v2), `idea_net_g5.pt` (v1). Results: `benchmarks/ml/`.

## The task

The network gets a puzzle **with its solution**: the board, the opponent's last move and the solution moves. It has to
say what the idea is, using the Lichess motif themes (fork, pin, deflection, quiet move, ...). It does not search and
it does not find moves. Understanding is the task, as the user asked.

## Data

* **Source.** 4,012,193 Lichess puzzles (CC0). The file came from a GitHub LFS mirror and its SHA-256 matches the LFS
  pointer.
* **Splits.** 1.2M for training, 20k for validation (used for every choice) and 20k held out (used once).
* **Exclusions.** Every puzzle id in the earlier research sets (test, test2, dev, research, recognizer training) was
  removed, so `test2` stays untouched and the old numbers remain comparable.
* **Leakage.** No validation or held-out puzzle shares a game with a training puzzle.

## Rules and bridge as guidelines

Two auxiliary targets come from our own rule detectors (`research/lab/concepts.py`), run on each solution line:

* the detectors' concept names;
* the **evidence squares** (where the tactic happens).

The network is not asked to copy them. They are side tasks with a small weight.

## Generations (24 runs)

| Gen | Question | Answer |
|---|---|---|
| 0 | architecture, input, do guidelines help? | a residual CNN works; the transformer is too slow on 2 CPUs; guidelines help |
| 1 | training speed | a higher learning rate; big batches hurt; CPU-speed noise → switched to fixed sample budgets |
| 2 | fair re-test of guidance; capacity | guidance helps at both sizes (+0.026 to +0.035); moderate beats strong; capacity helps |
| 3 | which guideline matters; more capacity; boards along the line | **squares matter more than names**; d128 L8 is best; the bigger net can use every board |
| 4 | batch size, guidance balance, augmentation | batch 128 helps (+0.017); squares-heavy guidance helps a little; mirroring is neutral |
| 5 | final: all winners, 1M puzzles | validation AP 0.777, top-1 93% |
| 6 | rare themes, pooling, a material guideline | attention pooling +0.026; re-weighting and focal help rare themes; **the material guideline hurts** |
| 7 | do the gains stack? | attention + mild re-weighting 0.685, the best proxy |
| 8 | final v2 | validation AP **0.825**, top-1 94%; test2 top guess 89.8% / non-mate 82.5% |
| 9 | oversampling, the network's own concepts as rules, position-only | mild oversampling + re-weighting +0.023; its own concepts as guidelines add nothing (it already had them); **position only: 59% (non-mate 37%)** |
| 10 | final v3 | validation AP **0.831**, held-out AP 0.840; rare themes +0.03 to +0.05; top-1 unchanged |

## Results on the untouched test2 set (300 puzzles, same ground truth as the earlier research)

| | Idea right (any claim / top guess) | Non-mate | Precision of claims | Claims per puzzle |
|---|---|---|---|---|
| Rule detectors (`lab/concepts.py`) | 74% | 55% | 58% | 1.4 |
| **Network v2, top guess** | **90%** | **83%** | **90%** | 1.0 |
| Network v1, top guess | 89% | 81% | 89% | 1.0 |
| Network, all claims above threshold | 83% | 72% | 87% | 1.1 |
| Network AND detectors agree | 67% | 44% | **95%** | 0.8 |
| Detectors, else the network's guess | 88% | 79% | 60% | 1.6 |

By rating band (top guess vs detectors): 0–1200 99% vs 97%; 1200–1600 94% vs 89%; 1600–2000 81% vs 59%;
2000–2400 80% vs 56%; 2400+ 71% vs 24%.

The old `test` set gives the same picture: 91% vs 76%, non-mate 86% vs 62%. The held-out 20k split uses Lichess's
own tags: top-1 94%, non-mate 90%, macro AP 0.79.

## Attention maps (v2)

The 4 learned pooling maps took on roles by themselves:

* the enemy king (69% of top squares next to it, random 10%);
* two maps that follow the tactic (about 60% on the solution line, 33–36% on the detector evidence squares, random
  3%);
* a mixed map (the line plus the own king zone).

## Did it build its own understanding? (`benchmarks/ml/analysis_*.json`)

1. **Without being told, it learns our concepts.**
   * Model trained **without** guidelines (`g2_wide_noguide`): a linear readout of its internal summary recovers all
     16 rule concepts with AUC 0.82–1.00. For example: fork 0.97, skewer 0.97, sacrifice 0.97, intermezzo 0.96,
     quiet move 0.89, pin 0.83.
   * The same readout on the raw board reaches only 0.59–0.94.
   * Caveat: the training labels (Lichess themes) overlap with these concepts, so this shows it learned them *from
     the themes*, not out of nothing.
2. **It looks where the rules look.**
   * The three squares that matter most for its decision are one of the detectors' evidence squares 24% of the time
     (unguided model) or 43% (final model). Random choice gives 3%.
   * Its top squares are on the solution line 50–66% of the time.
3. **It forms its own features.** A sparse dictionary of its representation gives 32 features, most stable across
   halves of the data (|cos| ≥ 0.85).
   * **Known concepts, rediscovered.** Most features match one concept: fork, pin, skewer, discovered attack,
     deflection, intermezzo, attraction plus sacrifice, back-rank mate, promotion, pawn endgame plus zugzwang.
   * **Features with no Lichess tag.** Their top puzzles were inspected by hand (`chessml/inspect_features.py`):
     * **#13, "the protected decoy":** a piece steps onto a square where the queen can take it, but a battery behind
       recaptures (Ng5 Qxg5 Qxg5). Lichess tags these puzzles only "crushing / middlegame", with no motif.
     * **#27, "counting on one square":** we capture on a square where we have one more attacker than they have
       defenders (Nde7+ Qxe7 Nxe7+; Ne2+ Qxe2 fxe2; Rxf1+ Qxf1 Rxf1#). Lichess tags vary: fork, none, crushing.
     * **#14, "queen sacrifice to open the back rank, then a rook ladder to mate"**
       (Qxf7+ Rxf7 Rb8+ Rd8 Rxd8+ Rf8 Rdxf8#). It spans the sacrifice, mate-in-4 and back-rank tags.
     * **#15, "mate of the uncastled king in the opening"** (Qxf2#, Qh4#, Nc7#). This is broader than Lichess's
       "attackingF2F7".
4. **As a representation.** 63% of its 10 nearest neighbours share the main theme (random 18%). The Phase 5 PCA
   reached 41% and the engine features 48%.

## What this means for the project

* **For understanding puzzles, the network now beats the rules clearly**, most of all above 1600 (71% vs 24% at
  2400+). The rules keep two jobs:
  * they are the best *teacher signal*: the evidence squares;
  * they are the *evidence* the explanation shows ("the knight on e5 attacks the king and the rook").
* **Combined use.** When the network and the detectors agree, 95% of claims are right. Proposed bridge tool: the
  network proposes the idea, then the detectors and the engine confirm it with squares and lines. Without
  confirmation, the note says "likely" and names no evidence.
* **New detector candidates.** Features #13 and #27 are mechanisms the hand-written rules did not have. Writing them
  as rules would close a gap the network found.

## Limits

* One seed per configuration, and differences under about 0.01 AP are noise.
* The model needs the solution line. It explains the idea; it does not find the move.
* The ground truth is still a rule-based tagger (Lichess's). Agreement with a human coach was not measured here.
* CPU only (2 cores). The transformer, which would give inspectable attention, was too slow to compete.

## Reproduce

```
cd ml
python -m chessml.build_data --csv lichess_db_puzzle.csv --out data       # ~10 min
python -m chessml.train --cfg '{"name":"final","arch":"cnn","d":128,"layers":8,"slots":10,"batch":128,"lr":0.0015,"w_det":0.25,"w_sq":0.75}' --samples 1000000
python -m chessml.evaluate --run runs/final --out ../benchmarks/ml/eval_final.json
python -m chessml.analyse  --run runs/final --out ../benchmarks/ml/analysis_final.json
./run_gen.sh <gen> <samples>   # one generation from ml/hypotheses/gen_<k>.json (resumable)
```
