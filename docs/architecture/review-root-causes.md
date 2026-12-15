# Coach review: where the wrong statements come from

Two rounds of three independent testers (a 1500 club player, a 2300 coach, a fact-checker with python-chess and
Stockfish) replayed Netognos - SFJ1987 with the review: 123 findings. Every engine verdict they checked held
(Bxh7 +2.1, 22...f4+ -2.3, 42...h6 +3.2 ...). **None of the errors came from the engine.** They came from the layers
that turn engine output into words.

| Stage where it goes wrong | Findings | Example |
|---|---|---|
| D. A claim is computed on a different position than the one shown (after the exchange, the null-move board, material in the middle of an exchange, another search's line) | ~29 | "White is 10 points down" during a recapture; card read "after 16.cxd3 Qb4+ 17.Ke2" shown at move 15; "Rd8 [blue arrow 2]" when blue arrow 2 is Qa3 |
| E. A knowledge template fires without checking its conditions on the board | ~22 | "castle" after the king moved; queen advice with no queens; knight blockade with no knight; Lucena with two pawns; "fortress" for a bare king |
| H. No module produces the real reason | ~18 | 42...h6 (the g6 pawn loses its defender, the king walks in); 22...f4+ (king hunt); the 5.Qe2 Nd6# trap; K+Q v K technique |
| B. A detector labels the board wrongly | ~17 | g7 "passed"; recaptures called "forks"; every king move "tucks the king away"; "takes the open c-file" for a rook already on it |
| C. Something late in the engine line is credited to the move itself | ~12 | "Be7 trades bishops and knights"; "Qe2 strips pawns from the enemy king" |
| F. Sections decide independently and contradict each other | ~9 | verdict "fine" / coach "inaccuracy"; card "keep queens" / step "trade queens" / coach "trade" |
| G. Thresholds and conventions | ~8 | ?! in a won pawn ending; eval signs switching between White's and the mover's view |
| I. Presentation | ~8 | the same card for 40 plies; empty fields; "d5 and d5" |
| A. Engine data | ~2 | lines cut to 1-2 plies by the engine's PV |

## How the pipeline works now

1. **Engine** (Stockfish 17.1, 150k nodes, MultiPV 5) on every position of the game. For middlegame positions also:
   a null-move search (what the opponent would do if it were their move: the threat), a search after every candidate
   plan move of both sides (is the plan ready, premature, refuted), searches of trade positions (a pair of pieces
   removed), and the natural capture after a move that seems to hang a piece.
2. **Evaluation**: centipawns -> win% (Lichess formula); the win% a move gives away -> best / good / ?! / ? / ??;
   master book -> theory.
3. **Plans**: (a) knowledge: 35 named pawn structures + generic rules propose plans with target squares; (b) the engine
   checks each plan move (ready / premature / refuted); (c) the main plan = the plan kind most of the engine's top
   lines start with; (d) long-term steps = template plans ranked by how many engine lines carry them out; (e) the
   "how to play" card = rules scored on the board (zones, weaknesses, majorities), **no engine**.
4. **Words**: compare two positions (now / after the forced part / end of the line) and name the differences
   (material, trades, passed pawns, weaknesses, king shelter); label moves with detectors (plan kind, purpose); find
   tactic motifs; fill text templates.

The engine part (1-2) is reliable. Steps 3e and 4 are where statements are invented: each module picks its own board
and its own line, and the rules and detectors print without being checked.

## What changes so it does not depend on one game

1. **One fact base per position.** Everything said about a move is read from one record: the board shown, the
   engine's lines for it, the forced part of the best line, the position after it. Every claim keeps which board it
   is about; when that is not the board shown, the text says so ("after the exchange ...").
2. **Claims before words.** Each sentence is built from a structured claim (type, side, squares, pieces, the moves it
   is about) and a **validator checks the claim on its board before it is printed** (the piece exists, the pawn is
   passed, the trade happens in the forced part of this move, the queens are on the board, castling is still
   possible, an arrow number points at that move). A claim that fails is dropped, never rewritten.
3. **One decision per question.** One verdict per move; one trade decision per piece type (the engine-checked one);
   the steps are filtered against the blue line; cards are recomputed only when the board's facts change.
4. **Measured on many games, not one.** The validator runs over a set of games the testers never saw and reports the
   failure rate of every check; a change counts only when it lowers the rates there. Testers then replay a new game.

## What the loop taught (rounds 1-3)

| Round | Game the testers replayed | Overall score (club / coach / checker) | Severity-3 findings |
|---|---|---|---|
| 1 | Netognos - SFJ1987 | 4 / 3 / 3 | 17 |
| 2 | the same game, after fixes | 5 / 4 / 5 | 10 |
| 3 | **a new game** (alvieupnext - Netognos) | 4 / 4 / 4 | 13 |

Round 3 is the honest number. Part of round 2's gain was fitted to one game: the fixed error classes (statements
about another board, impossible advice, verdict vs coach) did not come back on the new game, but **new classes
appeared** that the first game happened not to show:

* material named by its value instead of by its pieces ("wins two pawns" for a rook taken against a knight);
* "forks" that win nothing (both pieces can take back);
* a new sentence added in round 2 ("X instead trades ..., and that helps the opponent") that was false in a dozen
  places: a fix that was itself a new source of errors;
* missed mate in one not pointed out; a mate called "only faster";
* the reason a pawn falls (a pinned defender) never named;
* advice whose condition fails on the board (a file "cut off" through the side's own pawn; "trade pawns, not pieces"
  for a side with no pieces).

So the rule for the loop is: **every new error class becomes a general check in the linter
(`research/scripts/review_lint.py`) before it is fixed**, the fix is measured on a dev set of 10 unseen games, and the
result is confirmed on a separate **holdout set of 10 other games** (`benchmarks/review_qa/hold10.pgn`) that no fix was
tuned on. Testers always replay a game they have not seen. A new kind of sentence counts as a new claim and needs its
own check before it ships.
