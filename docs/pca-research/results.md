# Phase 5 results: PCA and alternative representations

Script: `research/lab/scripts/representation_experiments.py`. Raw output: `benchmarks/representations.json`.
Data: 3,000 Lichess puzzles from the *research* split (disjoint from the benchmark test set); 2,400 to fit, 600
held out. Labels: Lichess themes recomputed from the known solution (19 themes with ≥ 60 examples).

## 1. Theme prediction on held-out positions (logistic regression, ROC-AUC)

| Representation | Dims | Macro AUC (all 19) | Macro AUC (8 motif themes*) | Macro F1 | kNN-10 same primary theme |
|---|---|---|---|---|---|
| board features | 101 | 0.757 | 0.700 | 0.33 | 0.24 |
| **engine features** | **20** | 0.874 | **0.809** | 0.42 | **0.48** |
| raw (board + engine) | 121 | 0.878 | 0.788 | 0.48 | 0.41 |
| PCA 10 of raw | 10 | 0.815 | 0.743 | 0.37 | 0.42 |
| PCA 20 of raw | 20 | 0.840 | 0.769 | 0.39 | 0.41 |
| PCA 90% variance | 46 | 0.858 | 0.783 | 0.45 | 0.41 |
| NNUE activations, PCA 32 | 32 | 0.765 | 0.694 | 0.33 | 0.25 |
| raw + NNUE-PCA | 153 | **0.881** | 0.791 | **0.50** | 0.31 |
| autoencoder (16) | 16 | 0.827 | 0.763 | 0.38 | 0.44 |
| UMAP (10) | 10 | 0.796 | 0.720 | 0.33 | 0.43 |

\* fork, pin, deflection, discovered attack, hanging piece, quiet move, sacrifice, defensive move.
Random kNN baseline for "same primary theme": 0.18.

## 2. Clustering (KMeans, 12 clusters, held-out part)

NMI with the primary theme: engine 0.34, autoencoder 0.29, UMAP 0.29, PCA 0.25–0.26, raw 0.24, board 0.12,
NNUE-PCA 0.13. Silhouette: engine 0.33, UMAP 0.29, others ≤ 0.12. Clusters are weakly aligned with themes at best.

## 3. Redundancy and dimensionality

121 raw dimensions need 32 / 46 / 56 principal components for 80 / 90 / 95% of the variance: the features are not
very redundant. Only 7 pairs have |r| > 0.9 (material us/them/piece count; eval vs mate flag; the two MultiPV gaps;
two features that appear in both families). PC1 explains 13.5%.

## 4. What the first components "mean" (held-out correlations)

| PC | Variance | Top loadings | Strongest theme correlation |
|---|---|---|---|
| 1 | 13.5% | material, piece count, squares controlled | pawn endgame −0.32, rook endgame −0.26 |
| 2 | 5.8% | control of the enemy half, mobility difference | equality −0.26 |
| 3 | 5.3% | eval, MultiPV gaps, mate flag, best move is check | mate +0.67 |
| 4 | 4.5% | king open files, pawn shield, holes | mate-in-2 +0.18 |
| 5 | 4.0% | passed pawns, MultiPV gaps | mate +0.45 |

PC1 is "how much material is left" (game phase), PC3 is "the engine sees a forcing win". These are real but
obvious axes; no component isolates a tactical motif such as a pin or a fork.

## 5. Cost

Board features 1 ms per position, NNUE activations 1.2 ms, engine features 168 ms (two searches), autoencoder
training 5 s, UMAP fit about a minute on 2,400 positions.

## 6. Comparison with the rule-based detectors (puzzle test set)

| Motif | Rule detector precision / recall (test set) | Best representation AUC (held-out research set) |
|---|---|---|
| fork | 0.73 / 0.80 | 0.82 (raw + NNUE) |
| discovered attack | 0.73 / 0.58 | 0.76 |
| hanging piece | 0.34 / 1.00 | 0.93 (raw + NNUE) |
| quiet move | 0.44 / 0.47 | 0.86 |
| sacrifice | 0.38 / 0.50 | 0.80 |
| deflection | 0.28 / 0.45 | 0.74 |
| pin | 0.17 / 0.38 | 0.78 |
| defensive move | 0.14 / 0.07 | 0.86 |

The two columns are not the same metric (a detector gives a yes/no with evidence; a classifier gives a probability
without evidence), so this only shows where a learned signal could help: pins, deflections and defensive moves are
weak spots of the rules where a classifier ranks positions reasonably well.

## Conclusions (what the evidence supports)

1. **PCA does not find tactical concepts.** It compresses well-known axes (material/phase, "engine sees a win") and
   loses information: every PCA variant predicts themes worse than the raw features it was computed from.
2. **NNUE activations add little** for these labels: alone they are no better than hand-written board features
   (motif AUC 0.69 vs 0.70); combined with raw features they add +0.003 macro AUC.
3. **Most of the signal comes from the engine features** (eval, gaps, character of the best move). That is partly
   circular: the themes describe the solution, and the engine features describe the engine's first move.
   Board-only features are the honest "static" baseline (0.70 motif AUC).
4. **Similar-position retrieval works modestly**: 41–48% of nearest neighbours share the primary theme (vs 18%
   random). Useful as a hint generator ("positions like this were about forks"), not as an explanation.
5. **Keep PCA as a research track, not in the explanation path.** The defensible uses are dimensionality reduction for
   retrieval/visualisation and a sanity check of feature redundancy. A supervised classifier on raw + engine features
   is the better candidate for a "motif hint" that the rule detectors then confirm with evidence.

## Limitations

Puzzle positions are tactical by construction; strategic themes (outposts, minority attack) are not labelled, so this
experiment cannot say whether PCA captures strategic structure. A strategic label set (e.g. annotated games or the
neilgd positional puzzles already in the app, MIT) is the next test. One random 80/20 split; no repeated CV.

## Next

* Same experiment with strategic labels.
* "Hint then verify": use the classifier's top motif as a candidate and accept it only if a detector finds evidence;
  measure on the dev set first.

---

# Phase 5b: PCA of Stockfish 15.1's handcrafted evaluation

Script: `research/lab/scripts/sf15_classical_pca.py`. Raw output: `benchmarks/sf15_classical_pca.json`. Same puzzles,
split (seed 7, 80/20) and labels as Phase 5. Features: the 13 classical terms of SF 15.1's `eval` trace, per side,
middlegame/endgame and net, from the side to move (78 numbers). 20% of positions have no trace (side to move in
check: SF15 refuses), filled with 0. Cost 0.6 ms per position.

## PCA of the classical terms

16 / 20 components for 80 / 90% of the variance. Split-half stability (|cos| of matched components): 0.98, 0.89,
0.70, 0.66, 0.63, 0.56, ... Only PC1 and PC2 are stable.

| PC | Var | Meaning (top loadings) | Strongest theme correlation |
|---|---|---|---|
| 1 | 12.9% | overall activity: mobility of both sides, opponent's threats | defensive move −0.21, pawn endgame −0.21 |
| 2 | 7.7% | opponent's rooks active, our king safety | equality −0.13, mate +0.12 |
| 3 | 7.1% | our rooks | (|r| ≤ 0.15) |
| 4–6 | 6% each | one piece type each (queens, knights, imbalance) | (|r| ≤ 0.18) |

PCA re-groups the terms by piece type and "how much is going on". It does not produce a new concept that the
named terms did not already have, and every component past PC2 is unstable.

## Theme prediction (held-out ROC-AUC, logistic regression)

| Representation | Macro AUC | Motif AUC |
|---|---|---|
| board features (101) | 0.757 | 0.700 |
| NNUE activations, PCA 32 | 0.765 | 0.694 |
| SF15 terms, static (78) | 0.734 | 0.656 |
| SF15 terms, PCA 10 | 0.707 | 0.657 |
| SF15 term **change** along the known solution | 0.692 | 0.658 (fork 0.75, pin 0.74, hanging 0.73) |
| board + SF15 static | 0.769 | 0.694 |

The handcrafted terms carry slightly *less* about tactical themes than simple board features or the NNUE.
Their changes along the solution do show forks, pins and hanging pieces, mostly through `Material`. In other
words, the terms register the *result* of a tactic, not the tactic itself.

## Term changes on the review positions (net, in pawns, start → 4 plies of each engine line)

* **P1** Bd4: Threats +0.39 (the bishop is no longer attacked). Bc7: Material −0.57. Bxb5: Material −2.07.
* **P2** Qa4: King safety +1.01 (the black king is driven to d7). Rf3, about as good: no term moves ≥ 0.1.

The terms do show useful consequences. "Threats" goes up when the attacked bishop is saved, and "king safety" goes up
when the king is driven out. But they cannot say *why* the equally good Rf3 is good, which is the same failure as E02.

## Conclusions

1. **The NNUE is feasible to probe, but PCA does not open it up.** Concepts can be read out (E01), but PCA components
   are variance, not meaning, and changes in them do not explain moves (E02, 57% vs 50% chance).
2. **SF15's handcrafted terms are more readable but not more informative.** They are already named concepts, so PCA
   adds nothing: it only mixes them back together, and only two components are stable. On puzzle themes they score
   below plain board features.
3. **Useful role:** the *change* in a few named terms (Threats, King safety, Mobility, Passed) along an engine line is
   a cheap, readable "consequence" signal. It can serve as a hint for the plan step (for example "this line mainly
   improves king safety"), always checked against the engine line. It is not a reason by itself.
4. **Untested:** strategic labels. Puzzles are tactical, while the classical terms are mostly positional. Positional
   puzzles or annotated games would be the fair test for the terms.
