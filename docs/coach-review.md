# Coach review: a game explained by phase, plan and move

A PGN goes in; a review comes out that the app shows under **Analyse → Coach review**, and that also works as one
`.html` file in any browser, without internet. In the app a review can be made for any loaded game (**My games**, open a
game, *Coach review*): the same Python code runs there on the phone, see *In the app* below. Setup and commands: `research/REVIEW_SETUP.md`.

## What the reader sees

* **Start page.** A short summary (who won, what decided it, the thread of the game, which plan did not work out); the
  game phase by phase: what the position asked of both sides, what came of it, which moves changed the evaluation, how
  the phase ended; key moments with a question to ask yourself, some as a puzzle; what went well and what to improve per
  part of the game (opening, tactics, plans, endgame, winning and saving, use of time); lessons; the opening in general.
* **Move by move.** *Next* plays the move first; the text then explains it, on the position it leads to. Arrows: green =
  what was better, orange = what the opponent threatens now, blue = what the player who just moved wants next. The blue
  arrows are only drawn together with a card that gives the reason of each step and the goal.
* **The big lines**, on a card where the middlegame and the endgame start, for both sides: who is better and why (with the
  winning line when there is one), what the places of the kings mean, the pawn structure, on which
  wing to play and why, the key pawn break and what has to come first, outposts and who can reach them, what the side
  wants to play, its strongest piece, its weakest piece and how to improve it or for what to trade it. Tap a line to see
  it on the board. When the pawns get another well-known structure later in the middlegame (hanging pawns, an isolated
  pawn, a closed chain …), a small card says what both sides usually do there.
* **One piece and its moves.** Tap a man, pawns and king too: what it is worth now (measured: what the position loses without it), why, and why that changed;
  the king gets a grade for safety. The board shows only moves that can really be played: a tick costs nothing, a number is what the move loses elsewhere, with
  the reply that proves it. Always for both sides (`cu/worth.py`, tested by `scripts/worth_check.py`). *Piece values* puts the numbers on the board.
* **One square.** Tap a piece, then a square: what the move costs, the answer, what it lets go elsewhere, what is better and why; *Play it on the board* steps through
  the line. `swing` in `piece_story.js` compares the whole board before and after the move. *Who can move* puts a green dot on pieces with a move that costs nothing and a gold
  frame when only one piece has a good move; the card also names pieces that aim at the same target. Weak pawns are marked "weak".
* **Why this order?** For a marked move: what if the same answer comes after the better move, and does the better move still work one move later? Both roads are searched
  (`cu/move_order.py`) and can be stepped through. Nothing is said when there is no difference.
* **Lines to step through**: the better move, why the move fails, the threat, the engine's other choices. Every move of a
  line says what it does. *Engine details* shows the numbers and the engine's own reasons.
* Three levels (beginner, club, advanced), and exercises from the game for the app's puzzle trainer.

## Rules it follows

* **Phases** start where Lichess lets them start (`cu/divide.py`, a port of scalachess `Divider`, tested on its own test
  games and equal to the app's `analysis.js`). No move numbers. The big lines are given at the first quiet position of the
  phase, not in the middle of an exchange.
* **Worth of a piece** = what the position loses when the piece is taken off, with the opponent to move, on the usual
  3-3-5-9 scale (an average piece on this board has the usual value). The map puts the piece on every other square and
  asks again; captures are played out, so a square where it is simply taken scores low. All texts use this one measure
  (`cu/square_map.py`, checked by `scripts/map_check.py`).
* **Plans and breaks are played out.** Every step of a plan, a break or a way to an outpost is played against the best replies
  (`cu/playout.py`); a step that costs something is left out, or named as a longer plan when only the moment is wrong. A break is
  "ready" only if playing it at once costs nothing.
* **Reasons can be checked on the board.** `scripts/briefing_check.py`, `claims_check.py` and `reason_check.py` take the
  statements out of the text again and test them without the code that wrote them.
* A mistake is judged by a deeper search of the positions before and after it, so a mark is never the noise of a short one.
* **The story of a piece** (`piece_story.js`, tap a piece): what it does, what holds it back (with the enemy men that cost it
  most, measured by taking them off the board: `cu/piece_story.py`), squares where it would be worth more or less and why, and
  its worth through the game. Tapping another square explains that square. With the layer "Piece values" on, a card shows the
  best and worst piece of both sides and what the last move changed. Only measurements that agree with real searches are told.
* **The pattern behind a mistake** (`cu/patterns.py`): double attack, pin, removing the guard, loose piece, back rank, tension between
  pawns, wrong order and so on, with the squares on this board and how to see it next time (advice once per game).
  The app uses the same rules in `patterns.js` for the player's own games (`patternsview.js`, Train → Patterns); `tests/test_patterns_js.py` keeps both alike.
* **The story of the game** (`cu/main_story.py`): one paragraph, then at most three moments that decided the game (the others are folded); the lessons come from the pattern that cost each player most.
* **Every recommended move is searched itself** (`cu/review.py`): advice that fails a deeper search is replaced.
* **The opening compared** (`cu/opening_depth.py`): next to every move of theory the main move, the second one and a rarer one that
  scored well: how often, how they scored, what each does, the usual next moves and pawn structure, the engine's number.
* **Opening theory**: a move is theory when masters played it at least five times (`knowledge/openings/masters.bin`,
  over-the-board games of players rated 2200+; looked up for the first 30 half-moves), or when it is a named line. The first move out of theory says how often
  it was played and what strong players choose.
* **Human moves** (optional): the Maia-3 model (ratings 600 to 2600) says how many players of that rating would play the move.

## The main reason

A mistake often has several true reasons. `cu/main_reason.py` measures, in winning chances, how much of the loss goes away
without the opponent's best answer (*answer*), and how much the second best move would have lost as well (*missed*). At 70%
or more the comment says "X was the one good move"; when one hidden answer makes at least 60% of the loss (and 9% winning
chances), it says "Only X punishes it". The same numbers choose which pattern is named. `scripts/reason_side_check.py` searches
every such sentence again.

## In the app

`coachworker.js` starts Python (Pyodide) and Stockfish in one worker; `cu/web.py` replaces the engine pool. Stockfish answers
without waiting (`tools/build_sync_engine.py`: the search never pauses), so the Python code is the same as on a computer.
**The review comes in steps**, so nobody waits for the last one: a *first look* (evaluations, marks and lines from 20,000 nodes per position; made while the game page is
open, so it is there at the tap), then the full text, then the squares of the pieces (`web.first`, `web.text`, `web.squares`). The position on the screen goes first, also in the
middle of the text. Searches are spread over several engines (`engineworker.js`, one per processor core) where the browser can let Python wait (WebAssembly stack switching, Chrome
137 or newer); elsewhere one engine in the same worker does everything. Unfinished squares are finished when the review is opened again. Measured on two cores (24 December, Normal, 56
to 66 half-moves): first look 0.07 s with the game page open and about 9 s from a cold start, full text 40 to 55 s; the version before needed 132 s for everything. Marks of the first look against the final
ones in 1094 moves: 99 of 109 serious mistakes found, no blunder missed, 37 marks too many; the page says that marks can still change.

**What is prepared beforehand** (nothing here changes a result; the text is compared letter by letter with the version before):

* *An image of the started coach.* After the first normal start `coachworker.js` saves Python's memory with everything loaded (39 MB in the cache `cc-coach-1`); later starts load
  it in under a second instead of about four. It belongs to one version (`coach/id.js`, made by `tools/build_coach.py`) and one browser, is checked with SHA-256, and is thrown away when a
  start with it did not finish.
* *Searches in advance.* The threats, the worth of the pieces and the first look at every square are needed whatever the review finds (`web.beforehand`). Idle engines do them
  while Python thinks.
* *Boards that are remembered* (`cu/fast_board.py`): the same position is read from its text once.
* *The review itself.* It starts when a game is opened, before anybody asks (`prepare` in `coachreview.js`; a switch on the game page; not below 20% battery). Leaving the game stops it.
  Reviews that were never opened are not listed, and only the newest ten are kept.

Not done: a table of calculated opening positions. 4000 positions of the master book cover 5 of the 79 positions of an average game of 3000 checked online games, so about 6% could be saved.

*Normal* is the setting `fast`, *Quick* is `instant`. Differences: Stockfish 19 lite instead of a full Stockfish, no human-move
model, no remarks about the clock (the app does not keep the clock times). Reviews are kept in IndexedDB per player.
After a change in `cu/`: `python3 tools/build_coach.py`.

## The first page

`cu/teacher.py` writes what the reader sees first: the story with cause and effect, the opening of this game, at most three moments in three steps (what goes
wrong, what happened, better), one aim per side and one habit per player. It searches nothing: every step is a line that the engine gave or that was played.
Before that `review.py` looks for the most stubborn defence in every punishing line (`_stubborn`), so that "loses a rook" is true after the best defence too.
`scripts/teacher_check.py` checks the page. Everything else is behind *More detail*. The level it aims at: `what-a-70-looks-like.md`.

## Files

| File | What |
|---|---|
| `research/scripts/analyse.py` | one command: PGN in, `.html`, `.md` and `.json` out |
| `research/cu/review.py` | the engine passes, marks and lines (`review_pgn`) |
| `research/cu/teacher.py` | the first page |
| `research/cu/main_reason.py` | which of the true reasons counts most |
| `research/cu/web.py`, `coach/`, `coachreview.js`, `coachworker.js`, `engineworker.js`, `coachengine.js` | the review inside the app |
| `research/cu/divide.py` | where the middlegame and the endgame start |
| `research/cu/patterns.py`, `main_story.py`, `opening_ideas.py` | the pattern behind a mistake; one story; what an opening move aims at |
| `research/cu/piece_story.py`, `opening_depth.py`, `piece_story.js` | why a piece is worth that much; the opening move next to the others |
| `research/cu/square_map.py`, `journey.py` | worth of the pieces on every square; where a piece is going |
| `research/cu/playout.py` | does a plan hold against the best replies? |
| `research/cu/briefing.py`, `structures.py` | the big lines at the start of a phase; pawn structures and their plans |
| `research/cu/how.py` | how a plan is carried out: target, what is needed, first moves, how the other side holds it; key squares in pawn endings |
| `rating.js`, `humanworker.js`, `human.js`, `humanview.js`, `maia/` | what players of this level find (Maia-3, GPL-3.0, 46 MB, asked once and then kept): ratings of every site to the Lichess rapid scale, the labels "You could find this", "Normal to miss", "Hard to punish", and the order of the training |
| `research/cu/plan_windows.py`, `follow.py` | plans several engine lines share; the plan after each move (blue arrows) |
| `research/cu/coach_view.py`, `line_notes.py`, `long_view.py`, `consequence.py` | key moments, the words for a move, long-term effects |
| `research/cu/story.py`, `aspects.py` | the game by phase; summary, good and bad per part |
| `research/cu/basics.py` | names, values and small board questions for all modules |
| `research/cu/reasons.py` | simple reasons, checked on the board: not taking back, a piece left hanging, an offered piece, the moment that was missed, why the better move is better |
| `research/cu/gates.py` | drops or corrects what the board, the evaluation or the game contradicts |
| `research/cu/endgame_types.py`, `endgame_types_more.py`, `technique.py` | 107 types of endings with their plans; standard methods |
| `research/cu/maia.py` | the human-move model |
| `knowledge/openings/profiles.yaml`, `families.yaml` | the idea and the usual plans of an opening, by ECO range and by name |
| `review.js`, `review.css`, `review.bundle.js` | the viewer; the bundle is made with `sh tools/build_review.sh` |
| `.github/workflows/review-games.yml` | reviews every PGN uploaded into `games/` |
| `reviews/` | the reviews the app lists |

## Review file (version 5)

`headers`, `result`, `orientation`, `summary`, `opening`, `opening_summary`, `phase_start` (index of the first position of
the middlegame and of the endgame), `phase_why`, `briefing[]` (the cards), `coach_view` (`summary`, `phases[]`, `moments[]`,
`aspects`, `lessons`, `technique`, `endgame_types`, `exercises`, and the same per level), `plies[]`: `num`, `san`, `uci`, `fen`,
`phase`, `eval`, `eval_after` (White's view), `loss`, `cls`, `symbol`, `short` (the comment), `text`, `why`, `idea` (engine
details), `lines[]`, `alternatives[]`, `plan_now`, `human`, `arrows[]`, `map` (`v`: worth per piece; `m`: 64 characters per piece,
one per square from a1 to h8, `.` = not possible, otherwise the change in steps of 0.1 from -3.0 to +3.0 in the alphabet
0-9A-Za-z). The raw engine tests (`briefing_tests`, `journeys`, `plan_tests`, `castle_tests`) stay in the file, so
`scripts/rebuild_coach.py` can write new texts without analysing the moves again (it asks Stockfish only for quick evaluations).
