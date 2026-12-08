# ML lab notebook: learning the idea behind a puzzle

Every generation lists the hypotheses (why each run exists), the result, and what was decided.
Fitness = macro average precision over the motif themes on the validation split (20k Lichess puzzles).
"top-1" = the single most likely motif is one of the puzzle's true motifs. Raw data: `ml/runs/registry.jsonl`,
`ml/runs/gen_<k>.json`, hypotheses: `ml/hypotheses/gen_<k>.json`.

## Generation 0 (5 minutes per run)

| Run | Hypothesis | Fitness | Top-1 | Top-1 non-mate | Puzzles seen |
|---|---|---|---|---|---|
| cnn_base | baseline CNN, all boards, guidelines on | 0.539 | 0.830 | 0.744 | 457k |
| cnn_wide | more capacity | 0.467 | 0.784 | 0.675 | 182k |
| cnn_noguide | no rule guidelines | 0.511 | 0.818 | 0.726 | 453k |
| **cnn_2slots** | only the board before and at the start, plus move squares | **0.552** | 0.833 | 0.753 | 502k |
| tf_small | square-token transformer | 0.283 | 0.647 | 0.477 | 207k |

What the results show:

* The rule guidelines help: −0.028 without them, at the same number of puzzles seen.
* The network does not need the board after every ply. The start position plus where each move went is enough, and
  it is faster.
* The transformer is too slow on 2 CPUs. It was dropped; saliency on the CNN is used for "where does it look".
* In a fixed time, a bigger network loses because it sees fewer puzzles.

## Generation 1 (5 minutes per run)

| Run | Hypothesis | Fitness | Top-1 non-mate | Puzzles seen |
|---|---|---|---|---|
| random mutation (2 layers, lr 6e-4) | — | 0.527 | 0.723 | 664k |
| stronger guidance (1.0) | does more guidance help more? | 0.509 | 0.718 | 370k |
| **lr 2e-3** | converge further in a short budget | **0.563** | 0.756 | 361k |
| 4 board slots | is the board after the first reply worth it? | 0.510 | 0.718 | 331k |
| batch 512 | better CPU use | 0.453 | 0.666 | 351k |

What the results show:

* The higher learning rate wins, even with fewer puzzles seen.
* Batch 512 means too few updates.
* Problem found: CPU speed on this machine varies (331k to 664k puzzles in 5 minutes). Part of the cause was an
  environment restart that started a second copy of the run, which was killed and the run repeated. Comparisons at
  equal time are noisy.

Decision: from generation 2 on, every run gets a **fixed number of puzzles** (400k) instead of a fixed time.

## Generation 2 (fixed budget: 400k puzzles per run)

| Run | Hypothesis | Fitness | Top-1 | Top-1 non-mate |
|---|---|---|---|---|
| ref (gen-1 winner) | control at equal samples | 0.572 | 0.840 | 0.764 |
| noguide | no rule guidelines | 0.537 | 0.828 | 0.745 |
| guide1 | stronger guidelines (1.0) | 0.560 | 0.837 | 0.758 |
| **random mutation: d96, 6 layers** | (it matched the planned "wide" run, which was dropped) | **0.610** | 0.863 | 0.797 |
| wide_noguide | does capacity replace the guidelines? | 0.584 | 0.851 | — |

What the results show:

* **The rules help as guidelines, at both sizes.** At equal samples, removing them costs 0.035 (small net) and 0.026
  (wide net). Moderate guidance (0.5) beats strong guidance (1.0). The network should learn *from* the rules, not
  *copy* them.
* **Capacity pays off once runs see the same number of puzzles:** 0.572 → 0.610.

Operations: a second environment restart killed the run. The search is now resumable (finished runs are skipped,
and a lock prevents a second copy).

## Generation 3 (400k puzzles per run, base = wide net d96 L6, 0.610)

| Run | Hypothesis | Fitness | Top-1 | Top-1 non-mate |
|---|---|---|---|---|
| random mutation (batch 512, lr 1e-3) | — | 0.511 | 0.812 | 0.721 |
| detonly | concept-name guideline only | 0.597 | 0.855 | 0.785 |
| sqonly | evidence-square guideline only | 0.608 | 0.865 | 0.800 |
| allslots | all boards along the line, now with more capacity | 0.617 | 0.866 | 0.799 |
| **big (d128, L8)** | does capacity keep paying off? | **0.639** | 0.876 | 0.817 |

What the results show:

* **Where the guideline gain comes from.** Most of it comes from the *evidence squares*: telling the network where
  the tactic happens helps more than telling it what the tactic is called. The concept names add a little on top
  (0.608 → 0.610).
* **Capacity keeps helping** (0.610 → 0.639). It costs time, though: 215 puzzles per second against 440.
* **Boards along the line.** The larger net can now use the board after every ply (+0.007). The small net could not.
* **Large batches lost again.** At a fixed number of puzzles, the number of updates matters.

Decision: test the training settings in generation 4 on the cheaper d96 proxy, then do one long final run of the
large model with the winning settings.

## Generation 4 (400k puzzles, proxy = d96 L6 with all boards, 0.617)

| Run | Hypothesis | Fitness | Top-1 | Top-1 non-mate |
|---|---|---|---|---|
| **b128** | twice as many updates | **0.634** | 0.878 | 0.819 |
| sqheavy | guidance weighted to squares (0.25 / 0.75) | 0.621 | 0.872 | 0.807 |
| nomirror | is the left-right mirror augmentation hurting? | 0.617 | 0.869 | 0.803 |

What the results show:

* Smaller batches give a clear gain (+0.017): the run was update-limited.
* Weighting the guidance towards squares is a small gain (+0.004, within noise).
* The mirror augmentation is neutral, so it was kept.

## Generation 5: final run

Large net (d128, L8) with all boards, batch 128, lr 1.5e-3, guidance 0.25 / 0.75, mirror on. Trained on 1M puzzles.

Result (91 minutes of training, 2.56M parameters): fitness **0.777** (was 0.639), top-1 0.934, top-1 non-mate 0.901.
The jump from training longer was large enough to check for leakage. No validation or held-out puzzle comes from a
game that also appears in training. The held-out split (0.791 AP, top-1 0.936) and the untouched `test2` set (below)
confirm the result.

## Generation 6 (400k puzzles, proxy = d96 L6, all boards, batch 128; reference g4_b128 = 0.634)

| Run | Hypothesis | Fitness | Top-1 | Top-1 non-mate |
|---|---|---|---|---|
| focal | focal loss for rare motifs | 0.641 | 0.874 | 0.813 |
| posw | re-weight positives by sqrt(inverse frequency) | 0.650 | 0.867 | 0.804 |
| **attnpool** | 4 learned "where to look" maps for pooling | **0.660** | **0.888** | **0.832** |
| matguide | new guideline: material won along the line | 0.612 | 0.865 | 0.799 |

What the results show:

* **Attention pooling is the clearest gain** (+0.026, and better top-1 too). Summarising the squares the network
  chooses beats a flat average or maximum over the board.
* **Re-weighting and focal loss help the rare themes** (macro AP) but cost a little top-1 accuracy: a trade-off,
  not a free gain.
* **The material guideline hurts (−0.022).** Material says *what* is won, not *how*: a fork and a deflection can win
  the same material, so this target pulls the representation away from the mechanism. This fits gen 3, where the
  evidence squares (*where* the mechanism happens) were the useful guideline.

## Generation 7 (400k puzzles, base = attnpool 0.660)

| Run | Hypothesis | Fitness | Top-1 | Top-1 non-mate | F1 |
|---|---|---|---|---|---|
| attn_posw | do attention pooling and re-weighting (0.5) stack? | 0.671 | 0.876 | 0.821 | 0.656 |
| **attn_posw25** | milder re-weighting (0.25): keep the gain without the top-1 cost | 0.685 | **0.891** | **0.840** | **0.669** |
| attn_focal | focal loss instead | **0.687** | 0.890 | 0.836 | 0.658 |

What the results show:

* The gains stack. Mild re-weighting gives the rare-theme gain without hurting top-1, while 0.5 still costs a little.
* Focal loss and mild re-weighting tie within noise. Re-weighting was kept because it is simpler and has better
  non-mate top-1 and F1.

## Generation 8: final v2

g5_final plus attention pooling plus mild re-weighting (0.25), 1M puzzles.

Result: validation fitness **0.825** (v1 0.777), top-1 0.942, non-mate 0.914. Held-out split: macro AP 0.831 (v1 0.791),
top-1 0.941.

**test2 (untouched)**

* Top guess: right in 89.8% of puzzles, 82.5% non-mate (v1: 88.9% / 81.0%; detectors: 73.6% / 54.8%).
* By band, model vs detectors: 99/97 · 91/89 · 91/59 · 92/56 · 62/24.
* The 2400+ band (about 17 puzzles with a motif) dropped from 71% to 62%. That is within the noise for that sample
  size.
* Weakest themes on the held-out split (AP): interference 0.46, capturing defender 0.56, clearance 0.66, trapped
  piece 0.70, defensive move 0.71, quiet move 0.72, pin 0.77.

**Attention maps (final v2)**

* The network split its 4 learned maps into roles by itself:
  * map 0 is the **enemy king**: 69% of its top squares are next to the enemy king (random: 10%), and 31% are the
    king itself;
  * maps 2 and 3 follow **the tactic**: 57–67% on the solution line, and 33–36% on detector evidence squares
    (random: 3%);
  * map 1 is **mixed**: the line plus the own king's surroundings.
* In the smaller gen-7 model, one map watched the **own king zone and empty squares off the line**, a kind of
  "counter-chance check".

**Own features that recur across both final models**

* **"Counting on one square / take again with the second piece"**: v1 #27, v2 #31 (Bxf7+ Rxf7 Qxf7+, Ne7+ Rxe7 Rxe7).
* **"Take the guard, then take what it guarded"**: v2 #24 (Nxd5 cxd5 Qxc7, Bxf3 Qxf3 Bxg5). This is what our
  *experimental* `det_remove_defender` tries to catch. Lichess tags these puzzles inconsistently.
* **"Queen check that picks up a loose piece"**: v2 #13 (Qa5+ Bd2 Qxe5).

## Generation 9 (400k puzzles, base = attn + mild re-weighting, 0.685)

Two new rules were written first, from the network's recurring features (`ml/chessml/newdet.py`):

* **second recapture**: three captures on one square, the last by a second solver unit. It fires on 6.8% of
  puzzles, and **62% of those carry no Lichess motif tag at all**.
* **guard then target**: take the guard, then take what it guarded. It fires on 2.6%; Lichess's
  "capturingDefender" is 33× more likely on these puzzles, but tags only 26% of them.

| Run | Hypothesis | Fitness | Top-1 | Top-1 non-mate |
|---|---|---|---|---|
| oversample (0.5, no re-weighting) | show rare themes more often instead of weighting the loss | 0.690 | 0.885 | 0.827 |
| **oversample_mild (0.3 + re-weighting 0.25)** | do both rare-theme fixes combine? | **0.708** | 0.888 | 0.834 |
| newdet | teach it its own discoveries as guidelines | 0.687 | 0.889 | 0.836 |
| position_only | name the idea WITHOUT the solution | 0.305 | 0.614 | 0.468 |

What the results show:

* **Mild oversampling plus mild re-weighting stack (+0.023).** Strong oversampling alone moves gains between rare
  themes (x-ray +0.10, clearance −0.10); these rare themes have few validation examples, so that part is noisy.
* **Teaching it its own concepts adds nothing**, which is consistent: it had already found them. The two rules are
  still useful to us, as evidence the explanation layer can show.
* **Without the solution the idea is much harder to name.**
  * On test2 its top guess is right in 59% of puzzles (non-mate 37%). By rating band: 86% → 51% → 41% → 36% → 32%.
  * Easy puzzles show their idea on the board; hard ones hide it until the line is seen.
  * This is the "finding" side, and the gap is where the engine stays necessary.

## Generation 10: final v3

Final v2 plus mild oversampling (0.3), 1M puzzles.

Result: validation fitness **0.831** (v2 0.825), held-out macro AP **0.840** (v2 0.831).

* **Rare themes improved** (held-out AP, v2 → v3): interference 0.46 → 0.49, capturing defender 0.56 → 0.61,
  clearance 0.66 → 0.70, quiet move 0.72 → 0.75. Pin, trapped piece, defensive move and x-ray are unchanged.
* **Top-1 is unchanged** within noise:
  * held-out: 94.0% / non-mate 91.1%;
  * test2: 89.4% / 81.7% (v2: 89.8% / 82.5%, one puzzle apart);
  * test2 by band: 99 · 91 · 91 · 80 · 68.
* **Verdict:** v3 is the current best for *coverage* of ideas, and v2 and v3 tie on the single best guess.
* **Diminishing returns at 1M puzzles.** The next real lever is more training (the full 1.2M and more epochs) or a
  bigger model, which is CPU-bound here: about 2 hours per 1M puzzles.

## Summary of the search so far (10 generations, 37 runs)

| Step | Validation AP | test2 top-1 (non-mate) |
|---|---|---|
| gen 0 baseline (small CNN, 5 min) | 0.539 | — |
| gen 5 final v1 | 0.777 | 88.9% (81.0%) |
| gen 8 final v2 (+ attention pooling, re-weighting) | 0.825 | 89.8% (82.5%) |
| gen 10 final v3 (+ mild oversampling) | **0.831** | 89.4% (81.7%) |
| rule detectors | — | 73.6% (54.8%) |
| position only (no solution), proxy | 0.305 | 59.3% (37.3%) |
