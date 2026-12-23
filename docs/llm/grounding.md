# The LLM's role and the grounding rules

## Principle

The engine provides chess facts; the knowledge base provides established concepts; the LLM only **translates**
verified facts into language. It never evaluates positions, invents lines or adds tactical claims.

This was the founding requirement of the project ("How would you know if the description is correct? You are an
LLM"), and it is already the design of the app's `ai.js`: Gemini grades the player's written reasoning against
an engine-built rubric and is told *not to add variations or claims beyond these facts*.

## Inputs an LLM may receive

* `facts` from `lab.understand.explain_move` or `lab.solver.Solution` (lines in SAN, motifs with evidence
  squares, outcome comparisons, the opponent's good replies, square counts).
* The matching knowledge-base entries (definition, explanation, decision) for the motifs in `facts`.
* The player's level (for wording only).

## Checker (design — **not implemented in code yet**)

1. Every SAN move in the text must occur in a line of `facts`.
2. Every square name must occur in `facts` (evidence squares, lines).
3. Every motif word (fork, pin, skewer, deflection, …) must be one of the `facts` motifs or a definition quoted
   from the knowledge-base entry of such a motif.
4. Numbers (pawns, centipawns) must equal a number in `facts`.
5. No evaluation words stronger than the facts allow ("winning" only if the eval is ≥ +3, "decisive" only with mate
   or a material gain ≥ 3).

A note that fails the checker would be replaced by the rule-based text. The independent audit noted that the
explainer agent in the puzzle test did make claims beyond its facts (e.g. P03, P25), which is exactly what this checker
must catch; implementing it is a priority before any LLM text reaches users.

## What was tested in this branch

No LLM API key is available in this environment, so Gemini was not called. Instead, separate Claude agents were
used in two isolated roles in the puzzle benchmark (see `docs/puzzles/benchmark.md`):

* **explainer**: receives only the solver's facts packet (no solution, no themes) and writes a short explanation;
* **grader**: receives the puzzle, the true solution, the ground-truth themes and an explanation, and judges
  whether the explanation names the real idea and whether it contains unsupported claims.

The app's Gemini path stays as it is; connecting it to `facts` is listed as future work.
