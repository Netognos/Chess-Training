# LLM ↔ engine bridge

Code: `research/lab/bridge.py` (tools and fact store), `research/lab/checker.py` (grounding checker),
`research/lab/scripts/investigate.py` (CLI that any LLM or agent can drive),
`research/lab/scripts/gemini_investigator.py` (Gemini function-calling loop; not run here because there is no API key).
Prompt: `docs/llm/investigator_prompt.md`. Experiment: `benchmarks/llm_bridge/`.

## Roles

| Part | Does | Never does |
|---|---|---|
| Engine and rules (`cu/`) | answer questions with **facts**: id, one canonical sentence, SAN lines, squares, tags | write prose |
| LLM (investigator) | ask the questions a strong human would ask; choose what matters; write the note with `[F#]` citations | judge a position, invent a line, read the FEN for itself |
| Checker | reject any sentence that is not supported by the facts it cites | — |

## Tools (budget: 8 questions per position)

* `overview`: who is better (in words), the candidate moves, an "only move" flag, the moves that are about equally
  good, boxed-in units and recurring moves.
* `pass_turn`: the threat or the opponent's initiative if the side to move does nothing.
* `try_move X`: the engine line, how it compares with the best move, what the reply attacks at once, the material
  outcome in pieces, and the motifs.
* `compare X Y`: two moves side by side.
* `remove_piece sq`: how much a unit matters, and whether the best move changes without it.
* `piece_squares sq`: where a unit can go and which of those squares are safe.
* `after_moves ...`: test a hypothetical plan.
* `structure`: named pawn structure(s) and each side's standard plans (knowledge, not engine-verified).
* `plans_now`: middlegame plan check (static profile + every structural plan for both sides with the engine's verdict).
* `piece_values`: contextual piece values, pairs that work together, wanted equal trades (slow).
* `plan_fit MOVE`: which structural plan a move serves, which opponent levers it stops, what it changes.

## Checker rules

| Rule | Checks |
|---|---|
| R1 | every sentence cites a fact |
| R2 | every cited fact exists |
| R3 | moves come from the cited facts |
| R4 | squares come from the cited facts |
| R5 | tactical words (fork, pin, skewer, ...) come from the cited facts |
| R6 | no numeric evaluations, centipawns or points |
| R7 | "mate", "winning" and "lost" need a supporting fact |
| R8 | strategic words (file, initiative, outpost, space, ...) come from the cited facts |

If a note fails, the LLM gets one rewrite. If it fails again, the rule-based note is shown instead.

Unit tests are in `research/lab/tests/test_checker.py`. Each rule has a planted violation, and the tests also check that a
correct note passes.

## Limits found in the first run

* An evaluative sentence without checkable words passes the checker. Example: "worse in practice", where the facts
  say the move is about as good. The blind grader is the second line of defence.
* R8 was added after the first run. On the first run it would have rejected one sentence in P5: "opens the h-file"
  was the investigator's own inference.

## First experiment: P1–P6, investigator vs. rule-based notes (blind)

* **Setup.**
  * A separate agent played the LLM. It used only the CLI and asked 5–7 questions per position.
  * A second agent graded the notes blind, with citations stripped and A/B order randomised. It checked every claim
    with Stockfish 17 at depth 20–28 against three expected points per position.
  * Files are in `benchmarks/llm_bridge/` (`grading/key.json` unblinds A/B).

| | LLM investigator | Rule-based v5 |
|---|---|---|
| Expected points covered (of 18) | **17** | 11.5 |
| Wrong or unsupported claims | 8 | **4** |
| Readability (sum of 6, max 30) | **28** | 15 |
| Overall (sum of 6, max 30) | **23** | 16 |
| Preferred by the grader | **6 of 6** | 0 |
| Checker passed on the first try | 6 of 6 (5 of 6 with R8) | — |

**What the investigator found that the rules did not:**

* P2: Nf7 at once loses the knight to ...Kxf7, so Qa4 comes first and the knight gets out after ...Kd7.
* P5: hxg4 cannot be recaptured because of ...Qxh1.
* P4: the position is lost anyway.

It found these by asking questions: `try_move Nf7`, `after_moves`, `piece_squares`.

**Where the 8 errors came from:**

* **4 were wrong facts from the bridge.** They are fixed in this commit.
  * P1: the wording thresholds were too mild ("slightly worse" at about −1.4).
  * P4: the safe-square test ignored a defended square where only an even trade is possible.
  * P5: a material claim was made on a line that stopped in the middle of an exchange.
  * P6: a "best move would change" claim at low depth was not confirmed.
* **4 were the LLM over-reading correct facts.**
  * P2: it gave Qf3 a plan, "aiming for Ng6 and Ne5".
  * P3: it said "usually leads to a queen trade".
  * P3: it called "Be3 runs into Bc5" when the engine answers ...Qe4 first.
  * P6: it said the pawn "promotes with check".

  The checker passed these because the moves do appear in the cited facts. The checker verifies the words, not the
  logic between them.

**Conclusions:**

1. The bridge works. Letting the LLM ask the questions gives clearly better explanations than fixed rules: more of
   the real points, and human prose.
2. Fact quality is the bottleneck. Half of the LLM's errors were faithful repetitions of wrong facts. Every fact
   generator needs its own tests, as `test_review_positions.py` does for the rule pipeline.
3. The checker catches invented moves, squares, motifs and numbers. It does not catch a wrong *relation* between
   true facts. Next step: a check that each claimed plan ("Qf3 aims for Ng6") is backed by a single fact line that
   contains both moves in that order, plus the blind grader as a standing second check.
4. Caveats: one run, six positions, an agent standing in for Gemini. Repeat with Gemini (`gemini_investigator.py`)
   and on the user's own game.
