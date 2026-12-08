# Experiment: describe the idea without naming a move, and let someone else find it

Question (from the user): can the structure we built put the *plan* of a puzzle into words, without mentioning a
single move, so that a third party with only the position and that description finds the solution?

Code: `ml/chessml/hint.py` (describers and checkers), `ml/chessml/hint_grade.py`.
Data: `benchmarks/ml/hint_test/` (puzzles, all hints, all answers, grades and the answer key).

## Setup

* **Puzzles.** 40 puzzles from the held-out split, which the network never saw: 8 per rating band, mate-in-1
  excluded.
* **Describers.** Each one may use everything, including the engine and the solution.
  * **Structure:** written by code only, from the idea network (motif), the solution line (goal: mate or what is
    won), the targets attacked along the line and the rule detectors.
  * **LLM:** an agent using the bridge (engine questions) and the solution.
* **Two rule levels, each enforced by a checker.**
  * **Level 1:** no move notation, and neither the from- nor the to-square of the first move.
  * **Level 2, "idea only":** level 1, plus no own piece type ("your rook ..."), no instruction or move description
    (put, push, jump, sacrifice your, with check, first move, two squares, ...). "Your king" is allowed.
* **Solvers.** A separate agent per condition: a third party with **no engine** (python-chess as a board only) and
  no access to the files of the experiment. During solving, every engine (binary, WASM, source), the puzzle database,
  the answer key and the describers' notes were moved out of reach.
* **Grading.** Correct means the solution's first move, or a move the engine rates as equally decisive.

## Results

| Condition | Solved | 0–1200 | 1200–1600 | 1600–2000 | 2000–2400 | 2400+ |
|---|---|---|---|---|---|---|
| No description | 26/40 (65%) | 100% | 88% | 38% | 75% | 25% |
| Level 1, structure | 35/40 (88%) | 100% | 100% | 100% | 63% | 75% |
| Level 1, LLM | 40/40 (100%) | 100% | 100% | 100% | 100% | 100% |
| **Level 2 (idea only), structure** | **27/40 (68%)** | 75% | 88% | 88% | 38% | 50% |
| **Level 2 (idea only), LLM via bridge** | **35/40 (88%)** | 100% | 100% | 88% | 75% | 75% |

Per puzzle, against no description:

* structure L2 helped on 8 puzzles and misled on 7;
* LLM L2 helped on 10 and misled on 1.

## Reading

1. **Level 1 is not a test of understanding.**
   * The level-1 LLM hints obey the letter of the rule but describe the move in words ("push that pawn two squares",
     "your knight jumps forward with check attacking the rook on e5"); 39 of 40 break level 2.
   * The structure's level-1 hints name the piece type and the kind of first move. That leaves a median of 2
     candidate moves (out of 33.5 legal ones).
   * The 88% and 100% are therefore mostly "the move, paraphrased".
2. **Idea only: the structure's words do not transfer the idea.**
   * 27/40 against 26/40 without any description is no gain. It helps as often as it misleads.
   * The motif is usually right (the network is right ~90% of the time), but a label plus targets ("pin; targets:
     the king on g8 and the queen on f8; goal: win the queen") does not say *which* relation matters.
   * The solver then picks a natural move that fits the label but is not the solution. Examples:
     * Q03 Rd8+ instead of Qc8+;
     * Q11 Nf7+ instead of Ng6+;
     * Q01, where "advanced pawn" sent the solver to the wrong part of the board.
3. **Idea only: the LLM's words do transfer the idea**: 35/40, +9 puzzles over no description and +8 over the
   structure, with only one puzzle where it misled. Its descriptions name the **specific relation** in the position.
   Examples:
   * "the black queen on d4 stands in front of its own bishop on d5; the rook on d8 does not protect the queen because
     the bishop blocks it";
   * "the rook on d4 is defended only by the queen on b6 along the diagonal".

   That relation is exactly what our structure has as facts (detector evidence, bridge answers) but does not yet
   put into words.
4. **Where both still fail.** Quiet pawn-ending tempo puzzles (Q28, Q33) and quiet clearance moves (Q34): the idea
   ("win the tempo battle", "clear the seventh rank") leaves several plausible moves.

## Conclusion

* The project's structure **identifies** the idea well: the motif, the targets and the goal.
* Telling another player the idea well enough to find the move needs the **relation between pieces specific to
  this position**: what is overloaded, what blocks what, what is defended only once and by whom.
* Through the bridge, an LLM gets that relation from engine facts and puts it into words. That combination (structure
  plus engine facts plus LLM) passed the test: 88% with the idea alone, against 65% without help.
* Next step for the structure itself: generate those relational sentences from the detectors' evidence ("X is
  defended only by Y", "Z blocks the line from A to B"). The template can then be scored on the same 40 puzzles.

## Caveats

* 40 puzzles and one solver run per condition: roughly ±7 percentage points.
* The solvers are LLM agents, not humans, and their strength without an engine is about club level: 65% unaided.
* The level-2 checker is a word filter. A determined describer could still hint at the move indirectly. The LLM
  describer reported a few borderline cases itself (Q07, Q18, Q34: "a line blocked by your own unit").
