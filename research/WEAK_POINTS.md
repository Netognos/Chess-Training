# Weak points of the coach, and what each one needs

State of 23 December 2026, after nine rounds with testers on games that were not used for building (the last four are in the table). The testers are AI agents with an
engine in different roles (chess trainer, club player, fact checker, code auditor). They were asked to be strict.

| Round | Trainer | Club player / checker | What was wrong most |
|---|---|---|---|
| x5 | 4 | 5 | 10 of 16 plans failed when played out |
| x6 | 5 and 4 | 5 and 6 | plans, the kings, structure changes, no single story |
| x7 | 4.5 and 4 | 5 and 4.5 | wrong turning point, stock sentences that did not fit the board |
| x8 (after the fixes above) | | 5.5 | six errors, all repaired by cause since; not scored again |

7 means "usable as my own analysis". The coach is not there yet by this measure. The automatic checks on 36 games: 3,181 statements about
single moves and 899 about plans and structures, none false; 92 to 100% of the marked moves have a reason that is more than the evaluation.
These checks only see what they can test on the board; they do not judge whether a reason is the main one.

## 1. The main reason, not just a true one (biggest gap)
- Now: about 5% of the marked moves have no reason at all. In round x7 the testers named 9 more, of 75 marked moves in four games, where the reason was
  true but not the main one.
- Do: take one thing away at a time (the threat, a guard, one enemy piece) and search again; what makes the advantage disappear is the reason.
- Needs: 5-10 extra searches for each key moment, only in the deep settings. No new data.

## 2. One long-term story per game
- Now: the big lines at each phase, structure changes, passed pawns, lost castling and the plan after a move are there and played out by the
  engine. They are still separate facts; the summary has one thread and one turning point.
- Do: follow the main feature (a weak pawn, a bad piece, an open file) from where it starts to where it decides, in four or five sentences.
- Needs: 100 to 200 games with comments by strong players to compare with, and a reader who plays at 2000 or better.

## 3. Structures and typical plans
- Now: 36 pawn structures and 42 opening families. A plan is left out when its pieces or pawns are not on the board.
- Do: test the typical plan with the engine as well, as is done for the big lines.
- Needs: 30 to 40 more structure descriptions; about 0.5 s of engine time each.

## 4. Certainty of the engine
- Now: a line shows one defence. In a few cases another defence loses less ("half right" in the tests).
- Do: give the reply its own second line for every loss that is claimed, as is done for plans.
- Needs: more computing time in the deep settings.

## 5. Lessons
- Now: a lesson comes from one game. "Look at checks and captures" fits two of three blitz games.
- Do: collect the same mistake over many games and train that.
- Needs: running the coach over some hundred of your own games (one night with `--depth fast`) and a small profile file.

## 6. Speed
- Measured on 2 slow server cores, games of 45 to 138 half-moves: instant 6 to 17 s, fast 13 to 30 s, deep 45 s to two minutes, max about eight
  minutes.
- About a third is text work on one core (3 to 4 s), the rest is the engine, which gets faster with every core.
- A couple of seconds needs 8 or more cores, and the text work spread over cores.

## 7. How it is tested
- AI testers differ by about one point from each other and find new things every round.
- Needs: 5 to 10 reports read by a real coach or by strong club players, with the same score sheet.
- Few usable games below 1200 (about 50).
