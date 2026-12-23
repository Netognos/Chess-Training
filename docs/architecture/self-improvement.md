# Self-improving game analysis

Code: `research/lab/dossier.py` (engine facts), `research/lab/decide.py` (claims, verification, long-term plans, text),
`research/lab/scripts/selfimprove.py` (the loop), `research/lab/scripts/analyse_game.py` (production),
`research/lab/coach_config.json` (the tuned settings). Records: `benchmarks/selfimprove/`.

## The problem

No new games and no new annotations: how can the analysis improve without fitting itself to the few test positions
it has?

## The design

1. **The engine is the referee.** Every claim the coach makes from a normal search (150k nodes) is checked against a
   search ten times deeper (1.5M nodes). The referee's definitions (`decide.REFEREE`) were fixed before tuning and
   never changed: a plan is ready if the deep search loses at most 4 win%, premature if it loses at least 8, a tactic
   stands out if the deep gap is at least 8 with a concrete line; in between counts as unclear, not as an error.
2. **The game is the referee for long-term plans.** A plan or setup step is confirmed when the World Championship-level
   player actually carried it out within the next 10 own moves (piece on the named square, rook on the named file,
   the named break played, or the plan kind for the main plan). This is independent of the engine.
3. **Measure once, decide many times.** Each position gets a dossier with all raw engine numbers at both depths.
   All decisions (thresholds, which plan to present, abstaining) are replayed offline, so tuning costs no engine time.
4. **Three game-disjoint sets from games the learned model never saw:** A (120 positions) for tuning, B (90) for
   confirmation, holdout H (90) scored once at the end. A change is accepted only if it improves A and does not get
   worse on B, at no less than 70 % of the coverage (exception below).
5. **Abstaining is allowed and counted.** Saying "unclear" or saying nothing lowers coverage, never the error; coverage
   is reported next to every error rate.
6. **A review swarm.** Independent reviewer agents with fixed roles (fact checker, chess strategist, clarity coach,
   adversarial skeptic) read rendered reports and the facts behind them; general fixes from their findings go into the
   code; the next round uses fresh agents on fresh positions; a final round scores holdout reports.

## What the loop changed

From the reviewers (rounds 1-3, about 330 findings): the evaluation and material balance come first; forcing facts
(pieces en prise, undefended pawns, pins, threats with their line and what they win); one number per move (the engine's
top-line value when a plan move is in the top list); plans read from the position after the exchanges; template plans
checked against the board (no outposts on own pawns, no breaks a pawn cannot reach, staged breaks allowed); Black's
template text mirrored; material words from the forced part of a line; "fails to X" only when X wins something;
king safety before plans (attack or defence, no queen trade for the attacker); passed pawns always in the plan; the
plan's preparation taken from the engine's own line ("prepare it with h3, then f4"); trade advice for the side to move
and in words, not internal units; captures are not prophylaxis; file plans only for rooks.

From tuning (A, confirmed on B): the main plan is read from the plan kinds shared by the engine's top five lines
(wrong 63 % -> 29 % on A, 40 % -> 32 % on B); setup steps are ranked by engine support and stated only when supported.
Rejected: a tighter tactic threshold that improved A (1.6 % -> 0.5 % wrong) but worsened B (1.9 % -> 7.6 %): the
confirmation set caught it. Decision outside the coverage rule: setup steps are stated less often (placement steps in
about half the positions instead of all) because both A and B show they are then more often carried out.

## Holdout (90 positions, scored once)

| Claim (n final) | Start: wrong | Final: wrong |
|---|---|---|
| Threat (28) | 0 % | 0 % |
| Trade direction (68) | 0 % | 0 % |
| Plan ready (36) | 0 % | 0 % |
| Plan premature (153) | 2.2 % | 2.2 % |
| "Nothing forcing" (85) | 1.4 % | 1.4 % |
| Tactic stands out (5) | 0 % | 0 % |
| Move hands over a tactic: no (90) | 2.4 % | 2.4 % |
| Move verdict class (90) | 6.5 % | 6.5 % |
| Plan now, confirmed by the game (17, was 27) | 33 % | 24 % |
| Main plan, by the game (18, was 28) | 64 % | 44 % |
| Main plan, by the deep engine line | 43 % | 28 % |
| Piece placement step, by the game (57, was 135) | 62 % | 53 % |
| Break step, by the game (35, was 43) | 81 % | 74 % |

"Start" is the starting configuration on the final code; the code changes from the reviews apply to both columns
and are measured by the review scores below.

## Review scores (mean 0-10, 12 reports per round, new positions each round)

| Reviewer | Round 1 | Round 2 | Round 3 | Final (holdout) |
|---|---|---|---|---|
| Strategist | 2.6 | 3.5 | 4.3 | 4.7 |
| Skeptic / facts | 3.8 | 5.0 | 4.9 | 6.1 |
| Clarity | 3.4 | 4.0 | 3.3 | 4.1 |

Twelve reports per round on different positions make these scores noisy (roughly +-0.7). Severity-3 findings
(wrong and misleading) per round: about 10 in rounds 1-3, 2 in the final holdout round.

## Next cycle (from the final reviewers)

1. The long-term plan must go beyond the forced move: after "meet the threat with X", still give the plan (majorities,
   blockades) instead of stopping.
2. Always state the opponent's plan, checked against the engine line (no "prevent Rd6" when the engine plays Rd6).
3. Trade advice: material first, then king safety, then structure; no "clearly" at 50 % winning chances.
4. Concrete targets: the weakest enemy pawn, its defenders, and the move that removes a defender.
5. Structure labels from the position after the engine line's next two moves when pawns are about to be exchanged;
   piece-specific wording (no "knights on e5 and c5" with one knight, no "rooks" with one rook).

## Cycle 2: the long-term plans (fair referee, fresh holdout)

Cycle 1 judged long-term steps only by what the champion played. A strong position usually has several good plans,
so a sound plan the champion did not choose counted as wrong. Cycle 2 fixed a fair referee **before** any tuning:

* a step is **right** when the champion carries it out within 10 own moves, **or** when any near-equal deep engine
  line does (loss at most 2 win% **and** at most 30 cp against the deep best line, 1.5M nodes, each line extended to
  20 plies with further 1M-node searches); otherwise it is **wrong**;
* the old champion-only score is still reported ("strict"), because the fair score is not independent of the engine:
  a step read from the base engine lines is likely to appear in deeper lines. A change had to keep the strict score
  too;
* **chance**: the same referees applied to a guess (a random plan kind among the kinds of all legal moves; a random
  square / file / break among the structure-template candidates) show what a step is worth over guessing.

Data, with nothing new from outside: A + A2 = 219 tuning positions (A2: other moves of the A games), B + B2 = 160
confirmation positions, and a **fresh holdout H2 of 107 positions from 107 games the loop had never used** (the
planset validation games). H2 was scored once, at the end.

What changed in the coach:
* piece placements now also come from the engine's own close lines (a knight or bishop square, or a rook file, that
  the top lines head for), each with a reason read from the board ("no enemy pawn can drive it away", "pressing the
  pawn on f7", "to challenge the bishop on g7"), not only from the structure templates;
* a pawn break is part of the plan only when two of the engine's top three lines play it; otherwise it is shown as
  "an idea for later, not yet in the engine's plans" and scored apart;
* a "typical plan in this structure" fallback (template idea with no engine support) was tried and **rejected**: it
  was wrong about half the time on both A and B;
* bug fixes from the reviewers: no "prevent X" when the engine line lets X happen or X is the threat itself; no
  blockade square the opponent controls; "pawn majority" instead of "passed pawn" when there is no passer; trades are
  not advised when 2+ points behind (and keeping pieces not advised when 2+ ahead); a lost position (below 15 %)
  gets "concrete defence first" instead of a structural plan; the step the engine's best move carries out comes first.

Holdout H2 (107 positions, scored once; start = the cycle-1 settings on the same code):

| Long-term claim | n (start / final) | wrong, fair referee | wrong, champion only | chance (fair / strict) |
|---|---|---|---|---|
| Main plan | 25 / 25 | 0 % / 0 % | 44 % / 44 % | 46 % / 70 % |
| Plan for now | 22 / 22 | 0 % / 0 % | 27 % / 27 % | - |
| Piece placement | 44 / 42 | 27 % -> **12 %** | 59 % -> **29 %** | 32-47 % / 62-70 % |
| Break in the plan | 31 / 6 | 32 % -> **17 %** | 68 % -> 67 % | 22-49 % / 58-80 % |
| Break as "idea for later" | - / 22 | 36 % | 64 % | 53 % / 83 % |
| Push the passed pawn | 8 / 8 | 0 % | 50 % | - |
| Blockade | 3 / 3 | 67 % | 100 % | - |

Engine-checkable claims on H2 (unchanged by cycle 2): threats 0 %, plan ready 0 %, premature 0.6 %, opponent's plan
0 %, trades 2.5 %, tactics 0-2.2 %, moves handing over a tactic 1 %, move verdicts 2.1 %.

Reading it:
* **Main plan and plan-for-now are settled**: never wrong under the fair referee on the holdout, against 46 % for a
  guess. They are stated in about a quarter of the positions (only when two engine lines agree).
* **Piece placement more than halved its error** on fresh games under both referees, at the same coverage. The
  champion-only error fell from 59 % to 29 %, so this is not just the engine agreeing with itself.
* **Breaks remain the gamble.** A break the engine backs is right most of the time, but that is rare (6 of 107
  positions). Most breaks are structural ideas that neither the champion nor the engine plays within 10 moves; the
  coach now says so in the text instead of presenting them as the plan. They still beat guessing (36 % vs 53 %).
* Passed-pawn and blockade steps are too rare on the holdout (8 and 3) to say more.

Reviewer swarm (strategist, fact-checker, clarity; 12 reports each; mean 0-10):

| Reviewer | Cycle-2 start (A2 reports) | Final (holdout reports) |
|---|---|---|
| Strategist | 3.25 | 2.83 |
| Fact-checker | 7.75 | 7.42 |
| Clarity | 3.5 | 3.42 |

The reviewers did **not** see an improvement: the differences are inside the noise of 12 reports (about +-0.7).
Fewer statements are wrong, but the reviewers mostly mark what is *missing*: plans that are one step long or absent,
and reasons that only say "the engine's best lines aim for it". That is the price of the rule "say only what the
checks support"; the fallback that would fill the gaps was measured on A and B and was wrong half the time.

Fixed after the holdout was scored (text and consistency only; the holdout numbers above are from before these fixes,
and the fixes were checked on B+B2, not on the holdout): an empty plan now says why it is empty; "an idea for later" is
used only when the break is nowhere in the engine's lines (otherwise "later, the break ... (it comes further along the
engine's line)"); a break that an earlier step makes impossible is dropped; one rook is "the rook" and gets one job; a
"plan" that starts by winning a piece says "first win material with ..."; the king walk needs a real endgame or a king
move in the engine's lines; engine-sourced placements use only lines within 3 win% of the best. On B+B2 after these
fixes: placement 5 % wrong (fair) / 30 % (strict); breaks in the plan 27 % / 61 % (33 of them); ideas 6.

Open for a next cycle (from the final reviewers): a goal for every plan built from the imbalances (open files and
7th rank, outposts, the majority's lever, the weakest enemy pawn); a reason for every step in chess terms; after
winning material, a consolidation plan; a defensive set-up even in bad positions.

Tuning record: `benchmarks/selfimprove/cycle2/` (tune log, configurations, holdout result, reviews).

## What "error almost gone" means here

* For everything the engine can check, the error is already small: 0-2.4 % on the holdout, 6.5 % for move verdicts
  (borderline classes). Further gains there need more search, not more rules.
* For long-term plans judged by what champions actually played, the error cannot go to zero: a position usually
  has several good plans and the player follows one. The loop lowered it (main plan 64 % -> 44 % wrong) and makes the
  coach say less where the support is thin.

## Running it again

```
python research/lab/scripts/selfimprove.py sample                 # once
python research/lab/scripts/selfimprove.py collect A 120          # and B, H (resumable)
python research/lab/scripts/selfimprove.py round NAME CFG.json    # score A and B, append to the registry
python research/lab/scripts/selfimprove.py tune CFG.json          # A tunes, B confirms
python research/lab/scripts/selfimprove.py render A 12 OUT.md CFG # reports for a new swarm round
python research/lab/scripts/selfimprove.py final CFG0 CFG1        # holdout: only at the end of a cycle
python research/lab/scripts/analyse_game.py GAME.pgn OUT.md       # a game with the tuned settings
```
A new cycle needs fresh positions for its holdout (`sample` with a new seed, from games not used before).

Cycle 2 commands:
```
python research/lab/scripts/selfimprove.py sample2                # more tuning positions + fresh holdout H2
python research/lab/scripts/selfimprove.py collect A2 100         # and B2, H2
python research/lab/scripts/selfimprove.py extend A B A2 B2 H2    # reference lines for the fair referee
python research/lab/scripts/selfimprove.py chance A,A2 CFG.json   # what a guess scores
python research/lab/scripts/selfimprove.py tune2 CFG.json         # A+A2 tunes, B+B2 confirms
python research/lab/scripts/selfimprove.py final2 CFG0 CFG1       # H2, once
```
All engine data of cycles 1 and 2 is now used. A cycle 3 needs new games (no unused championship games are left in
the collection) or a different kind of check.
