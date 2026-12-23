# Final report: chess-understanding system (branch `dev/chess-understanding`)

Date 2026-12-07. Everything below is backed by files in this repository; numbers come from `benchmarks/`.
Status words: **works** (tested), **pilot** (small evidence), **negative** (tested and failed), **missing**.

## A. What existed before

* **Chess Coach app** (browser, JavaScript, v46): game import and analysis with Stockfish 19 lite WASM (7–12 s per
  game), reports, training, tests with 2,441 Lichess puzzles, endgame drills with the Lichess tablebase, opening book,
  rule-based "why is this move good" (`explain.js`), and Gemini grading of the player's written reasoning (`ai.js`).
  Unchanged on this branch.
* **Research code** (`nnue-explain`, outside the repository): NNUE activation dumps, probes, PCA, piece-value
  experiments, `why_not`, teaching layers v2/v3 for game notes (15–40 minutes per game, ideas often wrong per the
  user's review). No tests. Experiments E01–E11 are documented in `docs/experiments/previous-experiments.md`.

## B. What was built

| Component | Where | Status |
|---|---|---|
| Repository audit | `docs/audit/repository-audit.md` | done |
| Research code imported, Lichess tagger vendored (AGPL, ground truth only) | `research/`, `third_party/` | done |
| Knowledge base: 101 concepts (25 tactics, 36 strategy/calculation, 29 endgame, 11 opening structures), 3,865 Lichess opening lines (CC0), 36 opening profiles, relations, 60 CC0 puzzle examples | `knowledge/`, `docs/chess-knowledge/` | works; 18 endgame claims tablebase-verified, 7 engine-checked; strategic detectors missing |
| Fast engine pipeline: Stockfish pool, node limits, deterministic mode, SQLite cache, dedupe, two passes, Lichess formulas | `research/cu/engine.py`, `gameanalysis.py` | works |
| Concept detectors (≈ 16 tactical in output, structure facts) | `research/lab/concepts.py` | works for clear tactics, over-reports others |
| Understanding layer: triage, threat test, contrast, move order, opponent's task, mistake analysis, KB definitions in facts | `research/lab/understand.py`, `scripts/review_game.py` | pilot |
| Blind puzzle solver + independent evaluator + ground truth | `research/lab/solver.py`, `evaluator.py`, `groundtruth.py` | works; metrics corrected after audit |
| Representation research (PCA, NNUE-PCA, autoencoder, UMAP) | `research/lab/features.py`, `lab/scripts/representation_experiments.py` | negative result |
| Tests: 43 (scoring, engine, knowledge, concepts, ground truth, independence, integration) | `research/tests/` | pass |
| Independent audit by a separate agent + comparison + corrections | `docs/independent-audit/` | done |
| Documentation | `docs/` (index `docs/README.md`) | done |

The app was not modified (ADR-009). Porting proven parts (fast analysis, square counts with pinned defenders,
contrast with "promote now", move-order test) into `explain.js` is the next integration step.

## C. Research findings

* **PCA** (`docs/pca-research/results.md`): on 3,000 puzzles with Lichess themes, every PCA variant predicts themes
  worse than the raw features it is computed from (motif AUC 0.74–0.78 vs raw 0.79); 20 engine features alone are best
  (0.81); NNUE activations are no better than hand-written board features (0.69 vs 0.70). Components mean "material
  left" and "the engine sees a win", not tactical or strategic concepts. **Not useful for explanations**; possibly for
  retrieval (41–48% of nearest neighbours share the theme vs 18% random). The strategic questions were not testable with
  tactical labels.
* **Earlier hypothesis** (concept changes along the engine line explain moves): **negative** (57% vs 50% chance, E02).
* **What works for explanations**: engine-verified counterfactuals with board rules: square counts with pinned
  defenders ("defends only on paper"), contrast of how two lines end ("promoting at once ends with a rook"), swapped
  move order ("without Kg2, ...Rxa1 comes with check").
* **What fails**: material counts from lines cut too early, null-move "threats" without relevance, and any strategic
  explanation (no detectors).
* **Engine**: classification labels near the 5/10/15% thresholds are unstable at any node count; eval error at the
  default 300k nodes is ~21 cp vs a 3M-node reference.

## D. Performance

| | Before | After |
|---|---|---|
| Game review (research, 95 plies) | ≈ 16–27 min (measured on 23–33 plies) | ≈ 1 min fast mode; 2.5–5 min deep mode (see `docs/benchmarks/engine.md`) |
| Engine pass, 8 games / 719 positions, 2 cores | — | 36 s per game at 300k nodes; ×1.97 from 1 to 2 workers; re-run from cache < 1 s |
| Puzzles, fresh test sample, strict | — | **0.54** (non-mate puzzles with a motif); by band 0.86 (400–800) → 0.24 (2400+) |
| Puzzles, lenient "understood" | — | 0.80 (inflated: mates and motif-free puzzles credited) |
| Explanation quality, 30 puzzles, blind grader | — | rule text 37% fully correct; LLM rephrasing of the same facts 60% |
| Game notes vs the user's 19 points (one in-sample game) | v2/v3: user judged mostly wrong | round 2: 3 match, 7 partial, 9 missed, 8 wrong statements in 48 notes |

## E. Independent audit

A separate agent audited the code, ran the tests, recomputed the numbers and answered the directive's ten questions
without seeing the developer's conclusions (`docs/independent-audit/audit-report.md`, unedited). Comparison in
`comparison.md`.

* **Agreement**: rule-based tactical annotator, not yet an explainer of chess ideas; PCA negative; strategy missing.
* **Auditor found what the developer had not**: engine results depended on worker count (determinism claim false);
  objective metric circular; test-set protocol breached; independence only at import level; false material claims;
  KB unused by the explainer and 16 dangling detector names; KB factual slips.
* **Corrections made**: deterministic mode by default (+ test); strict metrics and a fresh, once-run test sample;
  settled lines until nothing loose; engine-confirmed material claims; null-move relevance tests; experimental
  detectors removed from output; KB errors and project-game references removed; KB definitions attached to facts;
  docs corrected (23 claims listed by the auditor).
* **Disagreements**: none of substance; one nuance on what triggered the pin fix.

## F. Remaining limitations

* No strategic understanding: plans, prophylaxis, structures, piece quality are not explained (all 8 strategic human
  points missed).
* Puzzle understanding drops sharply above ~1600; motif precision ≈ 0.53 (says too much).
* One annotated game, used during development: there is no held-out human-annotated evaluation.
* Graders are separate instances of the same model family; no human grading beyond the user's own review.
* LLM grounding checker not implemented; Gemini path not connected to the facts.
* Small samples (50 puzzles per band, ±13 points per band); one seed for the PCA split.
* 5–7 piece tablebases not available here; engine checks are weaker for those endgames.

## G. Next steps (prioritised by the findings)

1. **Evaluation first**: a frozen held-out set of annotated games with strategic notes (the user's games annotated
   blind, public-domain annotated classics), human grading of 100+ explanations, strict metrics only.
2. **Correctness**: keep the post-audit safeguards; add regression tests for every false statement found by graders.
3. **Strategic detectors wired to the knowledge base** (outposts, weak squares, bad bishop, open files, majorities and
   levers, king safety, space), each with hand-checked positions, and "several moves, same plan" on MultiPV lines.
4. **LLM rephrasing with the grounding checker in code**; the blind test showed the LLM helps (60% vs 37%) when it
   only rephrases.
5. **App integration**: fast analysis + contrast + move order + square counts in `explain.js`; Lichess tablebase and
   opening explorer (already in the app) as sources of truth.
6. **PCA**: park, or test on strategic labels against the engine-feature baseline with several seeds.
