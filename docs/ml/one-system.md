# One system: idea in words for any position (puzzles and real games)

Code: `research/lab/idea_system.py` (`describe(pool, fen)`), bridge tools in `research/lab/bridge.py`
(overview, pass_turn, try_move, compare, remove_piece, piece_squares, after_moves, **relations, idea, why_not,
purpose, describe**). Experiment: `ml/chessml/multi_test.py`, data in `benchmarks/ml/multi_test/`.

## What is combined

| Component | Source | Answers |
|---|---|---|
| Engine MultiPV | Stockfish 17.1 | who is better; the set of **good** moves (within 5% win chance of the best) |
| Pass test | `understand.problem_before` | what the opponent threatens if we do nothing |
| Defensive relations | `idea_system.defensive_relations` (new) | our units attacked by something cheaper, loose, or pinned ("defends only on paper") |
| Attacking relations | `chessml.hint.relations` | under-defended or overloaded enemy units, flight squares, blocked defences |
| Idea network | `ml/models/idea_net_g10.pt` | motif estimate for the best line (learned, labelled "likely") |
| Purpose of a move | `idea_system.purpose` (new) | what a quiet move threatens next and what it takes away from the opponent |
| Shared plan | `describe()` | what the good moves have in common |
| Why-not | `chessml.hint.why_not` | why the most natural forcing move fails |
| LLM (optional) | any LLM through `lab/scripts/investigate.py` | chooses the questions and writes the prose |
| Rule checks | `check_multi` + a judge agent | no notation, no destination square of a good move, no dictated moves |

## Test: positions with several good moves

* **Positions.** 24 positions: the old review positions P1–P6, plus the 18 positions of the user's own game
  (alvieupnext – Netognos, 2026-12-06) right before each move the user annotated.
* **How many moves are good.** 3 positions have one good move; the rest have 3–8 (within 5% win chance of the best).
* **Describers.**
  * **The structure system** (`describe()`), with no LLM.
  * **An LLM through the bridge**, which saw the engine data but *not* the user's annotations.
* **Judge.** A blind agent removed every sentence that dictates a move (6 in the LLM texts, 0 in the structure
  texts) and rated, against the user's annotations, whether each description contains the user's point.
* **Solvers.** Three separate agents with no engine (none / structure / LLM description). Engines, keys, notes and
  the game files were locked away.
* **Grading.** A move is "good" if it is within 5% win chance of the best (Stockfish, 3M nodes).

### The descriptions (judge, blind)

| | Structure system | LLM via bridge |
|---|---|---|
| Contains the user's point (18 game positions): yes / partly / no | 0 / 5 / 13 | **6 / 9 / 3** |
| Usefulness for a club player (1–5) | 1.5 | **3.9** |
| Dictates a move (sentences removed before solving) | 0 | 6 |
| Factual error found | 4 | 3 |

### The moves chosen (engine-graded)

| Description | Good moves | Average win% given away | Big mistakes (≥ 15%) |
|---|---|---|---|
| None | 17/24 | 6.0 | 3 |
| Structure system | 21/24 | 2.8 | 1 |
| **LLM via bridge** | **23/24** | **1.3** | 1 |

User's game only (18 positions): none 12/18 (6.9% lost per move); structure 17/18 (1.8%); LLM 18/18 (0.9%).

## Reading

1. **On a real game, a description prevents the real mistakes.** Without help, the solver made exactly the
   mistakes the user had annotated as instructive:
   * 9.O-O, the missed tactic on d4;
   * 12...Nxf3+, instead of ...Qa5;
   * 28...Rxb7, played to show the idea where ...d2 was the real move;
   * 32...Na6, the practical choice.

   Plus 29...Nxd3 (32% lost) and 21.a5. With either description these disappear (structure 1 mistake left, LLM 0
   in the game).
2. **The structure system helps more than its text quality suggests.** The judge rates its descriptions low:
   template phrases, and 0 of 18 fully contain the user's point. Yet the solver lost less than half as much. Facts
   such as "the bishop is attacked by the pawn", "the opponent threatens…" and "the knight is pinned, so it defends
   only on paper" are enough to avoid blunders. They are not enough to understand the plan.
3. **The LLM through the bridge explains like the user does.** It catches the user's point in 15 of 18 positions
   (fully or partly), with good moves in 23 of 24. It sometimes over-explains: 6 sentences dictated a move and were
   removed. In P3 the removed sentence was the key one (the king has to castle to the queenside), and the solver
   then went wrong there.
4. **Many good moves change the question.** With several good moves, the value of a description is avoiding the bad
   ones and knowing *why*. It is not finding the one move. That is where the structure system already works, and
   where the LLM adds the plan.

## What the system is now

* **Fast mode (no LLM).** `describe()` gives facts plus template prose: reliable for safety ("what is attacked, what
  is threatened, what fails"). Template noise remains, for example irrelevant flight-square sentences in quiet
  positions and "cannot be saved" taken from long engine lines.
* **Coach mode (LLM).** The LLM asks the bridge questions and writes the prose. Every sentence is checked by the rule
  filter, and the judge pass removes dictated moves.
* **Remaining gaps.** Quiet-move purpose is in the bridge, but the structure's wording of it is generic ("creates a
  threat against…"). The judge found 3–4 factual errors per 24 for both describers. The checker still verifies
  words, not chess logic.
