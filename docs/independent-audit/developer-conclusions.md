# Developer conclusions (written before the independent audit)

Written 2026-12-07 ~17:55 UTC by the developing agent, kept outside the repository until the auditor's report
existed, then committed unchanged (except this header line about when it was added).

1. **Goal.** Translate engine analysis into human chess explanations whose every claim is checkable; not to predict
   engine moves.
2. **Architecture.** Sound in its separation: engine facts (node-limited, cached) → board-rule concept detectors and
   counterfactual tests (contrast, move order, pass test) → text that only uses facts. The LLM must only rephrase.
3. **Chess concepts.** The knowledge base (101 concepts) is correct as established knowledge to the best of my
   ability; endgame claims ≤ 4 pieces are tablebase-verified, others engine-checked. The *detectors* implement only a
   subset (≈ 20 tactical, a few structural) and several are too permissive.
4. **PCA.** Not useful as an explanation mechanism (E02 negative; Phase 5: PCA loses information, no component isolates
   a tactical motif, NNUE activations add almost nothing for puzzle themes). Defensible only for retrieval/visualisation
   and as a research track; a supervised "motif hint" classifier is a better candidate.
5. **Engine results.** Interpreted correctly for move classification (Lichess formulas), with the caveat that
   inaccuracy/mistake labels are unstable near thresholds (26–46% agreement with a 3M-node reference). Material claims
   require settled lines.
6. **Ideas.** The system identifies *tactical* ideas well at low/medium difficulty (understood ≈ 0.92–0.96 up to 1600,
   automatic evaluator) and poorly at high difficulty (0.31 at 2400+). The automatic evaluator is generous: a blind
   grader judged only 37% of rule-based explanations fully correct (60% when an LLM rephrased the same facts). In
   games, it finds some deep ideas (Kg2 → Rb7 move order; Rxc6 → queen instead of rook) but misses most positional
   plans and still produces noise in deep mode.
7. **Puzzle results.** Convincing for "finds the move and the goal" (trivial with an engine) and for simple motifs; not
   convincing as "understanding" above ~1800 or for quiet/defensive ideas. Precision (~0.55) is the main weakness.
8. **Biggest weaknesses.** Over-claiming detectors; target selection from the engine line; critical-moment selection
   in games (misses instructive good moves unless deep mode is used, and deep mode is noisy); no strategic evaluation
   set; ground truth is rule-based; single machine, small samples; only one game with human annotations.
9. **What I would change next.** Stricter "does it matter" tests per motif; target = what the puzzle's own moves win;
   "hint then verify" classifier; strategic label set; more annotated games scored by the user; port the proven
   pieces (fast analysis, contrast, move order, square counts) into the app with the LLM as rephraser only.
10. N/A (this is the developer's side).
