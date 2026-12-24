# Weak points of the coach, and what each one needs

State of 23 December 2026, after ten rounds with testers on games that were not used for building (the last six are in the table). The testers are AI agents with an
engine in different roles (chess trainer, club player, fact checker, code auditor). They were asked to be strict.

Scores are out of 100 (sheet: `docs/score-sheet.md`); the older rounds were given out of 10 and are multiplied by 10.

| Round | Trainer | Club player / checker | What was wrong most |
|---|---|---|---|
| x5 | 40 | 50 | 10 of 16 plans failed when played out |
| x6 | 50 and 40 | 50 and 60 | plans, the kings, structure changes, no single story |
| x7 | 45 and 40 | 50 and 45 | wrong turning point, stock sentences that did not fit the board |
| x8 | | 55 | six errors, repaired by cause |
| x9 (piece story, opening compared) | | 50 and 56 | too long, "won a knight" in an even trade, breaks that were none |
| x10 (after those repairs) | | 57 and 53 | the pattern behind a mistake not named, stock structure text, thin piece reasons |
| x11 (patterns, one story, opening ideas, guards) | 48 and 54 | | "wins a bishop" in a drawn line, a story that disagreed with the marks |
| x12 | | 51 and 41 | one recommended move ran into the same mate; roles in a gambit swapped |
| x13 (after a deeper check of every recommendation) | 61* and 50 | | pattern taken from a side line, wrong "best chance", five pawns called four |
| x14 (main reason, made in the app with the browser engine) | | 57 and 53 | hanging pieces passed over in silence, wrong "best chance", "only move" without a reason |
| x15 (first page by a teacher, generation 1) | | 60 and 46 | a recapture called "wins the bishop" at a key moment |
| x16 (generation 2: fitting lessons, plans in words) | | 56 and 48 | material counted along a line where the loser helps |
| x17, x18 (generation 3: most stubborn defence) | 65 and 58 | 63 and 56 | no theme over the whole game, event instead of consequence |
| x20, x21 (generation 4: themes, grouped lessons) | 55 and 63 | 56 and 60 | plan steps for another position, story skips the middle of the game |
| x24 (merged with v59; gains on the way, opening as played) | 61 and 65 | | plans still engine lines, better move without a reason |

\* this game had been used while building, so only the 50 is blind.

| Part of the sheet | Max | x9 | x10 |
|---|---|---|---|
| Correct | 25 | 15.5 | 16.5 |
| The reasons | 20 | 10.5 | 10.5 |
| The long view | 15 | 7 | 7 |
| The opening | 10 | 6 | 5.5 |
| The pieces | 10 | 5.5 | 4.5 |
| Easy to read | 10 | 3.5 | 5 |
| What to learn | 10 | 5 | 6 |

Per part in the three rounds after x10 (x11, x12, x13): correct 11.5, 9, 14.5 of 25; reasons 11.5, 10.5, 11.5 of 20; long view 7.5, 7.5, 7 of 15;
opening 4.5, 4.5, 6 of 10; pieces 5, 4.5, 6 of 10; easy to read 4.5, 5, 4.5 of 10; what to learn 6.5, 5, 6 of 10.

x14: correct 13.5, reasons 12, long view 7.5, opening 6, pieces 5, easy to read 5.5, what to learn 5.5. Its general causes were repaired afterwards (not scored again).

**x17 to x21 together: eight unseen games, four testers, average 59.5** (before: about 52). Per part: correct 16 of 25, reasons 12 of 20, long view 8 of 15,
opening 5.5 of 10, pieces 5.5 of 10, easy to read 5.5 of 10, what to learn 7 of 10. What 70 needs is on `docs/what-a-70-looks-like.md`; the largest gaps are now
the long view (the plan that decided the game, also between the big mistakes) and the opening (explain the moves that were played, not the system).
The errors named in x20 and x21 were repaired afterwards and not scored again.

One tester per round and two games: differences below about 10 points are noise. From x8 to x16 the score stayed between 46 and 56 (average per round): new
features made the review richer, not measurably better. What costs points every time: a sentence that is true on the board but is not the
main reason, the same moment told in several places, and one or two hard errors per game that only a stronger check finds.

70 means "usable as my own analysis". The coach is not there yet by this measure. The automatic checks on 36 games: 3,181 statements about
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


## The piece grid, tested on its own (0 to 10, five testers)

| Version | Overall | What was wrong |
|---|---|---|
| old: worth from a glance without calculation, squares as if the piece stood there already | (the user) | the best knight got 2.7, squares that cost a rook looked green, one side missing in check |
| 1: worth and moves from real searches | 6 and 5.5 | ticks checked too briefly, numbers in the middle of a trade |
| 2: longer check of playable moves, trades held still | 5.5 and 5 | trusted the first choice of the main search; "the position needs it more" |
| 3: a tick needs two searches that agree, numbers change only with a reason | 6 (time and squares 7.5, all 27 ticks right) | losses hidden in lost positions, king on the back rank "active" |

Repaired afterwards, not scored again: losses in lost positions, pins against the queen, kings on the back rank. Still open: a reason for every number that is
0.4 away from normal, the king judged after a trade is over. `scripts/worth_check.py` measures steadiness and tests ticks and costs with a longer search.

### The squares: why good, why bad, what is better (24 December, seven testers of 1000 to 2200, new games every round)

| Round | Scores | Main fault found | Repair |
|---|---|---|---|
| 1 | 5, 4, 5 | the best move of the review had a minus in the grid; a reason that also held for the better move | one truth for both; contrast with the better move |
| 2 | 5, 6 | "can be taken" while the engine line does something else | the reason must happen in the line |
| 3 | 5, 5 | "why better" scored 3; ticks of 0.6 to 1.0 | the review's own reason first; the scale of the short searches is compared too |
| 4 | 5.5 | "only one piece" 4 of 6 right; side effects before the main point | a clear margin is needed; ranking still open |

Verdicts in round 4: 9 of 9 ticks and 37 of 37 minus squares right. Still open: the opponent's threat should come first when the best move answers it, a reason that
stays true after the better move, a missed chance and a real loss are one number, isolated pawns that nobody attacks are not marked. Checker: `scripts/swing_check.py`.

**Round 5** (24 December, one teacher of 2000, two new games, everything checked with the engine): 6.5, before 5.5; move comment 7, highlights 8, true 7, why better 5. New: the threat that a
move ignores or answers comes first, "missed" and "lost" are separate, quiet answers say what they do, and the better move in the comment has a reason (`with_reason` in
`main_reason.py`; 51 of 124 marked moves before, about 95 now). Repaired afterwards, not scored again: side matters next to a known main point, a pin that only changes its target,
own pawns that shield, isolated pawns. Still open: a winning tick should say why the attacked piece cannot leave; an even trade is no reason for a loss; "a piece ahead" is sometimes
said one move too early; header, table and "chance" use slightly different numbers.

**From the owner, on his own game** (24 December): one green dot without the gold frame (the second move cost 0.5: now it gets a lighter dot, or the frame appears); a plan arrow that began on
an empty square (the capture at the end of a plan keeps its route); "Qh4 was better: defends d4" when the move played defended d4 too (`fits_both`), and the question "why not one move later?"
(`cu/move_order.py`: both roads are played and searched; 25 of 25 claims of the kind "better by" held in a search of 1.5 million nodes); pieces worth 0.0 (at least half while they can act,
and what they take when they are given up); a queen with the higher number although the other side wanted the trade (the cost of taking for both sides decides).

Also from the owner: a queen that takes a rook and allows a mate that starts with checks showed -8.5 (`cu/mates.py` follows only the checks: exact, about two milliseconds per move); the buttons
Beginner, Club and Advanced changed only the lists (now the story, the moments and the comment on every move: `say` and `deeper` in review.js).
