# Developer vs independent auditor: comparison

Inputs: `developer-conclusions.md` (written before the audit, kept outside the repository during it) and
`audit-report.md` (written by a separate agent with no access to the developer's conclusions or result
interpretations; unedited). This file is written by the developer after reading both.

## Agreement

| Topic | Developer | Auditor |
|---|---|---|
| What the system is | engine facts → rule detectors/counterfactuals → text | "a fast, well-layered rule-based annotator of tactics and material on top of Stockfish" |
| PCA | not an explanation mechanism; research track only; negative result | "defensible exploratory purpose but a negative result"; engine features beat every PCA variant |
| Puzzle results | convincing for simple motifs, not as understanding above ~1800; automatic evaluator generous | not evidence of understanding; evaluator lenient; strict rate 65% on non-mate puzzles with a motif |
| Strategic understanding | missing; plans and quiet moves missed | missing; all 8 strategic human points missed; 16 strategic detectors do not exist |
| Detectors | several too permissive | over-firing (clearance, removing-the-defender 0/15, quiet move on check evasions) |
| Game evidence | one annotated game, small sample | one in-sample game; KB even cited its moves |
| Move classification | unstable near thresholds | 41% agreement at default, critical-move selection noisy |

## Disagreement or things the developer missed

| # | Auditor finding | Developer's position before the audit | Assessment |
|---|---|---|---|
| 1 | **Analysis not reproducible**: 44/95 evals change between 1 and 2 workers; deeper cached results silently reused | claimed determinism from node limits (ADR-001) | auditor right; developer's claim was false |
| 2 | **Objective score is circular** (eval-threshold baseline 0.990 vs 0.987) and most of the dev-tuning gain came from it | presented objective 0.99 and "understood" 0.83 as headline | auditor right |
| 3 | **Test-set protocol breached**: detectors changed after reviews that used test puzzles; test re-scored without logging | not recognised as a breach (changes were motivated by the game review) | auditor right: the rule was "no change after looking at test results", and test puzzles had been looked at |
| 4 | **Convergence on the tagger**: dev changes reproduce cook.py thresholds; same engine for GT cp | developer had stated independence "enforced" | auditor right; independence is import-level only |
| 5 | **Knowledge base not used by the explainer**; schema claims detectors that do not exist | architecture diagram showed KB → understanding | auditor right |
| 6 | **False material claims** from settled lines that stop with a piece still loose (12...Qa5 "wins 4", 14...Nd7 "wins 3") | developer believed settled lines were sufficient (E07) | auditor right; E07's fix was incomplete |
| 7 | **Integration tests failing** in the audited snapshot; one vacuous assertion | tests had been fixed in a later commit than the audit copy | partly a snapshot-timing issue; the vacuous assertion was real |
| 8 | KB factual errors (distant-opposition square count, a non-existent "outside passer") and 87/101 empty `sources` | not noticed | auditor right on the errors; empty sources reflect own-words content, now documented |
| 9 | LLM layer and grounding checker exist only on paper | the docs said "designed"; one sentence implied replacement behaviour | auditor right; wording corrected |

No point of the audit was found to be wrong on checking. One nuance: the pin change (pawn along its own file) was
triggered by the game grader's finding at 24...Rca7, not only by a test puzzle; this does not change the breach.

## Corrections made (Phase 9)

| Finding | Correction | Where |
|---|---|---|
| 1 Reproducibility | `deterministic=True` default (cleared hash per position, exact cache matches); new test across worker counts | `cu/engine.py`, `tests/test_engine.py` |
| 2, 3 Metrics + breach | strict metric (non-mate puzzles with a motif); objective reported next to its eval baseline; breach documented; **fresh test sample `test2` run once with the frozen post-audit code** | `lab/scripts/strict_metrics.py`, `lab/scripts/make_fresh_test.py`, `docs/puzzles/*` |
| 4 Independence | wording corrected; limitation stated | `docs/puzzles/benchmark.md`, ADR-005 |
| 5 KB unused / dangling detectors | detected motifs now carry their KB definition and decision rule in `facts`; non-existent detectors set to `null` + `detector_planned`; test that every named detector exists | `lab/understand.py`, `knowledge/concepts/*`, `tests/test_knowledge.py` |
| 6 False material claims | settle until no loose piece can be taken; material claims must agree with the engine score difference | `lab/solver.py`, `lab/understand.py` |
| Null-move nonsense | threat skipped if the same move was already possible; move-order claims need a forcing move or a material loss | `lab/understand.py` |
| Over-firing detectors | removing-the-defender and clearance moved to `EXPERIMENTAL` (not used in output); no quiet move out of check; detector exceptions recorded | `lab/concepts.py` |
| Inverted 37.Rxc6 sentence | fixed (also found by the second game grader) | `lab/understand.py` |
| 7 Tests | vacuous assertion removed; 43 tests pass | `tests/` |
| 8 KB errors, game references | notes corrected; references to the project's game removed (test added); sources policy documented; identify rules aligned with detectors | `knowledge/` |
| 9 LLM checker | docs state "not implemented"; listed as a priority | `docs/llm/grounding.md` |
| Cached timing shown as speed | review Markdown now prints searched vs cached positions | `scripts/review_game.py` |

## Unresolved

* Strategic detectors (outposts, weak squares, bad bishop, open files, majorities, king safety, space) and their use in
  explanations: not implemented.
* A held-out set of annotated games (strategic notes, several levels): not available; needs the user's or public-domain
  annotations.
* Human (not agent) grading of 100+ explanations.
* "Several moves, same plan" (directive §3/§6): only the earlier `coach.py` "shared idea" check exists; not evaluated.
* The LLM grounding checker in code.
* PCA on strategic labels.
