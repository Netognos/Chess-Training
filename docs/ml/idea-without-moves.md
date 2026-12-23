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

---

# Round 2: relational descriptions, a stricter rule and feedback rounds

## Changes

* **Relational structure describer** (`relations()` in `ml/chessml/hint.py`). The structure now writes sentences
  about the *opponent's* position, computed from the board and the solution line:
  * "X is defended only by Y" / "X has no defender";
  * "Y has to guard both A and B";
  * "the king has no or only one flight square";
  * "Z blocks W from protecting X";
  * "X is pinned to its king";
  * "in the end the enemy queen cannot be saved".
* **A loophole closed (strict level 2).** The round-1 LLM idea-only hints named the solver's own pieces by colour
  ("White's queen") or by square ("the bishop on d2"). This happened in **23 of 40** hints, so their 35/40 was partly
  leakage. The checker now forbids any reference to the solver's own units (the solver's king excepted). Every
  condition below obeys it. The structure's relational hints were already clean.
* **Feedback rounds.** For every puzzle a solver missed, the describer learns the wrong move and rewrites its
  description. A **fresh** solver, who never saw the earlier text, then tries again.
  * The structure's rewrite adds an engine-computed sentence on why that try fails, in idea terms.
  * The LLM rewrites freely, with the bridge available.

## Results (first move; 40 puzzles; solver without an engine)

| Describer | First try | After feedback 1 | After feedback 2 |
|---|---|---|---|
| No description | 26 (65%) | — | — |
| Structure, label + targets (round 1) | 27 (68%) | — | — |
| **Structure, relational** | **31 (78%)** | **35 (88%)**: 4 of 9 recovered | 35: 0 of 5 recovered |
| **LLM via bridge, strict** | **36 (90%)** | **39 (98%)**: 3 of 4 recovered | — |

## Reading

1. **Relations are what carry the idea.** The same structure went from 27 to 31 by stating relations ("the bishop
   on d5 blocks the rook on d8 from protecting the queen on d4") instead of a label ("pin").
2. **Feedback helps, once.**
   * The structure recovers 4 of its 9 misses after one rewrite.
   * Its second rewrite recovers nothing, because the structure's feedback is formulaic ("the obvious capture fails;
     the opponent takes on d5"). It rules out one try but adds no new information.
   * The LLM's rewrites explain *why* the tempting idea fails and *which* condition the right one needs. They
     recover 3 of 4.
3. **The LLM's feedback rewrites get very close to pointing at the square.** Examples: "of the squares on that
   diagonal, only the nearest is out of the knight's reach", or "the king must leave the rank going forward, right
   beside the pawn's path". They pass the checker; whether they are still "idea only" is a judgement call. The
   first-try number (36/40) is the clean comparison.
4. **What remains hard for both: quiet moves in slow positions.** Q34 is a quiet clearance pawn move (both picked
   the wrong pawn step). Q33 and Q29 are pawn and king endings decided by tempo. In these, the idea ("clear the
   seventh rank", "win the tempo battle") admits several moves that fit it.
5. **Gain over no description**, for the user's question:
   * first try: +5 puzzles (structure) and +10 (LLM), out of 14 the solver could not find alone;
   * after one feedback round: +9 and +13.

## Limits and next step

* These are mostly one-decision puzzles: grading is on the first move. The written "full line" check is unfair:
  a solver who predicts a different (reasonable) reply, or stops one move early, counts as wrong. A real
  multi-move test needs an **interactive** version, in which the solver gets the opponent's actual reply after each
  move and the description has to carry the plan through the whole line.
* 40 puzzles, one solver run per cell. The feedback rounds are small (9, 5 and 4 puzzles).

---

# Round 3: optimizing the bridge, and an interactive multi-move test

## Bridge upgrades (`research/lab/bridge.py`, available to any LLM through `lab/scripts/investigate.py`)

* **`relations`**: relational facts about the opponent's position along the engine's best line. These are
  under-defended units, overloaded defenders, flight squares, pins and blocked defences. On defensive positions (P1)
  it finds nothing, because it is built for attacking ideas.
* **`idea`**: the idea network's motif estimate for the engine's best line, labelled "likely" or "possible". It is a
  learned estimate, not engine-verified. It uses `encode_from_start` because the opponent's last move is unknown in
  the bridge.
* **`why_not <move>`**: what the right idea needs that a tempting move lacks: tempo, a square out of reach of the
  capturer, covering an escape square, hitting two targets, quiet against forcing, the opponent's own threat, or
  another unit or square. Example on P1: "`why_not Bc7`: do not forget the opponent's own threat; the right unit,
  but another square".

## Informative structure feedback (same 9 single-move misses as before)

The structure's rewrite now uses `why_not` conditions instead of the plain "the obvious try fails".

* Result: **3 of 9 recovered**, against 4 of 9 with the plain sentence. That is no improvement; with 9 puzzles the two
  are equal.
* It helped on Q33 ("the right square is out of the pawn's reach").
* It **misled** on Q20: "don't forget the opponent's threat on e2" made the solver cover e2 instead of capturing.
* Rule-derived conditions are true but not always *relevant*. Choosing the condition that matters is what the LLM
  does better.

## Interactive multi-move test (`ml/chessml/referee.py`, `ml/chessml/plan_test.py`)

* **Puzzles.** 30 from the held-out split with 3–5 solver moves, 6 per rating band.
* **Descriptions.** One per puzzle, for the whole plan, under a stricter rule: no square of *any* solver move, plus
  the strict level-2 rules.
* **Referee.** A local server holds the solutions in memory only, with the key file locked away. Each solver plays
  move by move and gets the opponent's real reply. A wrong move ends the puzzle, and on the last move any mate is
  accepted.
* **Solvers.** Separate agents with random condition tokens, no engine, and engines and keys out of reach.

| Condition | Fully solved | First move right | Moves right | By band (solved, out of 6: ≤1200 / 1200–1600 / 1600–2000 / 2000–2400 / 2400+) |
|---|---|---|---|---|
| No description | 14/30 (47%) | 20 | 51/103 | 5 / 4 / 4 / 0 / 1 |
| Structure plan | 19/30 (63%) | 24 | 70/103 | 6 / 5 / 3 / 3 / 2 |
| LLM plan (bridge) | **28/30 (93%)** | 30 | **99/103** | 5 / 6 / 6 / 5 / 6 |

## Reading

1. **Over a whole line, the plan helps more than on one move.** Without a description the solver loses half of the
   puzzles, often in the middle of the line (7 of its 16 failures came after correct moves). The structure's plan
   adds 5 full solutions, and the LLM's plan adds 14.
2. **The structure's plan is a skeleton.** "Stage 1: a check. Stage 2: a check that wins the rook. The king has to go
   to h2." It is very effective on forcing lines, and weak on quiet stages ("a quiet preparing idea" does not say
   what it prepares). Almost all of its 11 failures were on a quiet stage or an ambiguous capture (two pieces can
   take).
3. **The LLM's plans are partly a recipe.** They obey the word rules, but read like instructions: "first check the
   king from the kingside", "check down the open g-file", "take back", "keep going toward the first rank". They do
   not name squares, but they come close to dictating the moves. The 28/30 therefore measures "a coach talking you
   through the line" more than "an idea that lets you find it".
   A fairer comparison needs a **semantic judge** (a separate agent that rejects instruction-style sentences) on top
   of the word filter. That is the next rule to add.
4. **What both lack** is the same as in the single-move test: what a **quiet** move prepares or prevents. That is the
   one stage the structure cannot yet describe, and where the solver without a description fails most.

## Next steps

* A semantic rule check by a separate agent, so the LLM and the structure are held to the same idea-only standard.
* Quiet-move purpose for the structure: compute what the quiet move threatens (null-move test after it) or prevents
  (the opponent's best reply before against after it), and say that in words.
* Relations for defensive positions.

Files: `benchmarks/ml/plan_test/` (puzzles, both plan sets, answer key, referee log, summary).
