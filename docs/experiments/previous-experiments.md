# Experiments before this branch (reconstructed record)

These experiments were run during the research phase in `nnue-explain` (now `research/`), mostly on
**1,192 Stockfish self-play positions** (150 games, split per game) and one human game. Small data:
treat every number as a pilot result, not a finding. Raw outputs are kept in `docs/experiments/data/`.

Status labels: **established** (replicated / large data), **pilot** (small data, direction only),
**negative** (the hypothesis failed), **superseded** (replaced by a later design).

| # | Experiment | Status | One-line result |
|---|---|---|---|
| E01 | NNUE concept probes | pilot | some human concepts are linearly readable from NNUE activations (space R² 0.79 on complicated positions) |
| E02 | Correlation-based move explanations | **negative** | agreed with counterfactual tests 57% of the time (chance 50%) |
| E03 | NNUE per-piece values as "key piece" predictor | negative / weak | 0.68 vs random 0.60 vs board proximity 0.74 |
| E04 | Static vs dynamic piece value ("surprise") | pilot | the most "surprising" piece is the key piece 32–50% of the time (base 23–36%) |
| E05 | Piece-value balance sheet vs evaluation | **negative** | sums of dynamic values follow the eval poorly (r 0.33) vs nominal material (r 0.84) |
| E06 | Pass-cost calibration (null move) | pilot | normal cost of passing: endgame 69, middlegame 107, opening 117 cp |
| E07 | "Why is my move bad" stress test | pilot | settled lines fixed false "hangs" claims (12/12 verified); missed-chance claims 8/12 in the stored run |
| E08 | Wall squares (Fairy-Stockfish) vs removal | pilot | 17% of removal values are off by ≥ 1 pawn because the emptied square matters |
| E09 | Material-dependent piece value curves | pilot | typical engine values per piece type by material left |
| E10 | Game review v2/v3 vs the user's notes | **negative** (user review) | feature lists were read as reasons; ideas often wrong (37.Rxc6) |
| E11 | Outcome contrast + move-order prototype | pilot, promising | reproduced the user's explanations of 36.Rc8/37.Rxc6 and 27.Kg2 |

---

## E01 NNUE concept probes

1. **Question.** Do NNUE first-layer activations contain directions that correspond to human concepts (space, mobility, king pressure, passed pawns)?
2. **Why.** The original proposal assumed that PCA of the network's internal state would reveal concepts the engine "uses", which could then be named in explanations.
3. **Hypothesis.** A ridge probe from the 3,072 accumulator values predicts each concept on unseen games (R² ≥ 0.5) beyond what material alone predicts.
4. **Data.** 1,192 self-play positions, game-level train/test split; concepts from our own feature calculator and Stockfish 15.1 classical terms.
5. **Method.** Ridge regression with CV-chosen α; R² on test games; 95% CI by cluster bootstrap over games; control model (material, piece count only); shuffled-label check; counterfactual agreement for edits (MATH.md §5).
6. **Results.** All positions: space 0.76, mobility 0.77, king-zone pressure 0.69, passed pawns 0.55, SF15 king safety 0.25 (wide CI), SF15 threats −0.15. On 89 *complicated* test positions: space 0.79 [0.74, 0.83], passed pawns 0.61 [0.35, 0.75], mobility 0.52 [0.12, 0.70]. Mobility probe counterfactual agreement 0.85.
7. **Conclusions.** Several concepts are linearly decodable. This shows the information is *present*, not that the engine *uses* it for a given move.
8. **Limitations.** Self-play positions, small test set, wide CIs; concepts defined by our own calculator.
9. **Next.** Repeat on 100k+ human positions; this branch instead tests representations against an external label set (puzzle themes, Phase 5).

## E02 Correlation-based move explanations

1. **Question.** Can the change in probe scores along the engine line explain why a move is chosen?
2. **Why.** It was the core mechanism of the original NNUE-PCA idea.
3. **Hypothesis.** The concept whose probe score changes most along the best line is the one that, when edited counterfactually, changes the move choice.
4. **Data.** Same positions; best vs second-best lines.
5. **Method.** Compare the "most changed concept" with the concept whose counterfactual edit flips/affects the best move.
6. **Results.** Agreement 57%, chance level 50%. The correlation of feature changes with the search gap between best and second-best move was about −0.05 to −0.07 for every feature family.
7. **Conclusions.** **Negative.** Probe deltas do not explain move choice. This is why the project moved to engine-verified counterfactuals (remove a piece, pass, try the alternative).
8. **Limitations.** Small data; one definition of "explain".
9. **Next.** Not pursued; PCA stays a representation-research track (Phase 5).

## E03 NNUE per-piece values as key-piece predictor

1. **Question.** Does the network's own per-piece value (`eval` output) identify the piece that matters for the best move?
2. **Why.** It would be a cheap, search-free importance signal.
3. **Hypothesis.** Top-1 hit rate clearly above a random piece.
4. **Data.** 69 positions, 1,194 piece removals; importance = drop of the best-vs-second gap when the piece is removed (≥ 30 cp).
5. **Method.** Precision@1, top-3, Spearman for several predictors.
6. **Results.** p@1: NNUE-based 0.68, material 0.69, proximity to the move 0.74, random 0.60.
7. **Conclusions.** Weak: proximity to the move does better. Not used as an explanation signal.
8. **Limitations.** 69 positions.
9. **Next.** Superseded by search-based removal values (E04, E08).

## E04 Static vs dynamic piece value ("surprise")

1. **Question.** Does the difference between a piece's static value and its searched (dynamic) value point at the piece the plan is about?
2. **Why.** The user's "reverse psychology" observation: a low-valued piece can be the key to the plan (the f8 bishop in position 3).
3. **Hypothesis.** The piece with the largest |static − dynamic| is involved in the best line more often than a random piece.
4. **Data.** 111 positions (v1), 84 positions (v2).
5. **Method.** Involvement rate of the selected piece vs base rate.
6. **Results.** v1: top |surprise| 0.32 vs base 0.23 vs random 0.21; v2: 0.50 vs base 0.36 vs random 0.37. Highest static value: 0.41 / 0.70.
7. **Conclusions.** A modest signal. The roadmap uses it only as a hidden search guide (which alternatives to test), never as text.
8. **Limitations.** Small; "involved" is a loose criterion.
9. **Next.** Evaluate as a candidate-generator for the contrast step on games with human notes.

## E05 Balance sheet of dynamic piece values

1. **Question.** Do per-side sums of dynamic piece values reproduce the evaluation, and can they choose moves?
2. **Why.** The user asked to sum piece worth per side and compare with the eval.
3. **Hypothesis.** Sum difference correlates with eval better than nominal material.
4. **Data.** Self-play positions; 40 positions for move choice.
5. **Method.** Pearson/Spearman with the eval; move choice by maximising the balance.
6. **Results.** Nominal material r 0.84; static NNUE values 0.63; dynamic (stm) 0.33; robust 0.34. Move choice top-1 0.23 vs random 0.20.
7. **Conclusions.** **Negative** for evaluation; dynamic values compare pieces, they do not add up to the position.
8. **Limitations.** Removal values double-count interactions; small sample.
9. **Next.** None planned.

## E06 Pass-cost calibration

1. **Question.** How much does passing (null move) normally cost, so that "this move defends against a threat" is not claimed for every move?
2. **Why.** The old rule fired on 48–70% of moves.
3. **Hypothesis.** A phase-specific baseline reduces false "prevents threat" claims.
4. **Data.** 288 positions by phase.
5. **Method.** Median and MAD of eval(best) − eval(pass); threshold = median + 2·MAD.
6. **Results.** Median pass cost: endgame 69, middlegame 107, opening 117 cp; firing rate 48–70% → 24–29%.
7. **Conclusions.** Used in `research/nnue_explain/coach.py` and the v4 "what does the move want" step.
8. **Limitations.** Null move is invalid in check and misleading in zugzwang positions.
9. **Next.** Recalibrate on human games.

## E07 "Why is my move bad" stress test

1. **Question.** Are the automatic claims in `why_not` (hanging piece, missed chance, threat share) correct?
2. **Why.** Wrong claims teach wrong chess.
3. **Hypothesis.** Claims verified by a deeper search (2M nodes) hold.
4. **Data.** 40 human-like mistakes.
5. **Method.** Each claim checked by a separate deeper search.
6. **Results.** Truncated engine lines made "wins material" claims wrong in about half of the cases; with *settled lines* (extend until quiet) hanging claims were 12/12 correct. Missed-chance claims: 8/12 correct in the stored run (`data/why_not_stress_v3.csv`); a later fix (our side must make the first capture) was reported as 11/12, but that run's data was not preserved, so we count it as unverified.
7. **Conclusions.** Settled lines are mandatory for any material claim. Adopted everywhere (`lab/solver.py: settle`).
8. **Limitations.** 40 positions.
9. **Next.** Re-run the stress test on the new pipeline.

## E08 Wall squares vs removal

1. **Question.** Is "remove the piece" a fair way to measure its value, given that the emptied square can help either side?
2. **Why.** The user noted that replacing a piece is not neutral.
3. **Hypothesis.** A wall square (Fairy-Stockfish `*`, cannot be entered or passed) separates the piece's own worth from the effect of the empty square.
4. **Data.** 657 units in self-play positions.
5. **Method.** removal value vs wall value; empty-square worth = wall − removal.
6. **Results.** FSF and SF17 removal values agree (rank correlation 0.91). 17% of units have |empty-square worth| ≥ 1 pawn; the weakest-piece verdict changes in about 30% of positions.
7. **Conclusions.** Removal values are biased for a sizeable minority; the "cover vs in its own way" reading was added.
8. **Limitations.** FSF runs on its classical eval (its NNUE nets were not reachable).
9. **Next.** Hidden key-piece step only.

## E09 Material-dependent piece values

1. **Question.** What is a "normal" engine value for each piece type, by material left?
2. **Why.** To replace 1/3/3/5/9 when saying a piece is worth more or less than usual.
3. **Method / data.** Median removal values in undecided positions (|eval| < 300) by material band (`data/piece_value_curve.csv`).
4. **Results.** Medians used as "typical" values (e.g. B 608, N 542, P 153, Q 1284, R 732 cp in FSF units).
5. **Conclusions / limitations.** Self-play only; values are in engine cp (winning chances), not material.

## E10 Game review v2/v3 compared with the user's annotations

1. **Question.** Do the automatic move notes reproduce what a strong human annotator says about a game?
2. **Why.** The final product is a coach.
3. **Hypothesis.** The teaching layer v2/v3 captures most of the user's 14 points.
4. **Data.** One game (alvieupnext – Netognos, 2026-12-06) with the user's own notes.
5. **Method.** Per commented move: match / partial / miss; then the user read all notes.
6. **Results.** Self-scored: 9/18 match, 6 partial, 3 miss. The user's review was much harsher: most stated ideas were superficial or wrong (37.Rxc6 described as "the rook on c8 is attacked by the king" instead of "the rook is given for the knight that guards b8, so the pawn promotes to a queen").
7. **Conclusions.** **Negative.** Self-scoring was too generous; features are not reasons. Root cause: no comparison with what the natural alternative would lead to.
8. **Limitations.** One game, one annotator.
9. **Next.** E11 and the v4 pipeline; scoring by the annotator, with wrong claims counted separately.

## E11 Outcome contrast and move-order test (prototype)

1. **Question.** Does comparing how the best move and the natural alternatives *end* recover the human explanation?
2. **Hypothesis.** The difference in final material by piece type (queen vs rook) or a failing swapped move order names the idea.
3. **Data.** The same game; moves 27.Kg2, 36.Rc8, 37.Rxc6, 32...Na6.
4. **Method.** `research/nnue_explain/contrast.py`, `teach3.enables_next`.
5. **Results.** 37.Rxc6: "Why not b8=Q? b8=Q Nxb8 Rxb8 … with Rxc6 we end with a queen instead of a rook" (the user's explanation). 27.Kg2: "without Kg2, axb7 would be 955 cp worse because of 29...Rxa1+". 32...Na6: "only one good reply for White (Nxb8) vs four after Rh8".
6. **Conclusions.** Promising, but four hand-picked moves are not an evaluation.
7. **Limitations.** Picked after the user explained them (selection bias).
8. **Next.** Implemented as `lab/understand.py`; evaluated in Phase 7 on whole games.
