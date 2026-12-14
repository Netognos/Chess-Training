# Self-improving game analysis

Code: `research/cu/dossier.py` (engine facts), `research/cu/decide.py` (claims, verification, long-term plans, text),
`research/scripts/selfimprove.py` (the loop), `research/scripts/analyse_game.py` (production),
`research/cu/coach_config.json` (the tuned settings). Records: `benchmarks/selfimprove/`.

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

## What "error almost gone" means here

* For everything the engine can check, the error is already small: 0-2.4 % on the holdout, 6.5 % for move verdicts
  (borderline classes). Further gains there need more search, not more rules.
* For long-term plans judged by what champions actually played, the error cannot go to zero: a position usually
  has several good plans and the player follows one. The loop lowered it (main plan 64 % -> 44 % wrong) and makes the
  coach say less where the support is thin.

## Running it again

```
python research/scripts/selfimprove.py sample                 # once
python research/scripts/selfimprove.py collect A 120          # and B, H (resumable)
python research/scripts/selfimprove.py round NAME CFG.json    # score A and B, append to the registry
python research/scripts/selfimprove.py tune CFG.json          # A tunes, B confirms
python research/scripts/selfimprove.py render A 12 OUT.md CFG # reports for a new swarm round
python research/scripts/selfimprove.py final CFG0 CFG1        # holdout: only at the end of a cycle
python research/scripts/analyse_game.py GAME.pgn OUT.md       # a game with the tuned settings
```
A new cycle needs fresh positions for its holdout (`sample` with a new seed, from games not used before).
