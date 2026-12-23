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
(`research/scripts/claims_check.py` and `lint_text.py` now) before it is fixed**, the fix is measured on a dev set of 10 unseen games, and the
result is confirmed on a separate **holdout set of 10 other games** (`benchmarks/review_qa/hold10.pgn`) that no fix was
tuned on. Testers always replay a game they have not seen. A new kind of sentence counts as a new claim and needs its
own check before it ships.

## Round 4: a fourth game, and a second holdout

| Round | Game | Overall (club / coach / checker) | Severity-3 findings |
|---|---|---|---|
| 4 | **a new game** (Madl - Klimova 1990, Ruy Lopez Chigorin) | 4 / 4 / 4 | 11 |

The engine was again never wrong (all 164 lines legal, every threat and verdict the testers checked held up). The
errors were again in the layer that turns engine output into words. New classes, each traced to its cause:

| What the testers saw | Where it came from | General rule now |
|---|---|---|
| "Bc6 pushes the passed pawn to d3" (a bishop move) | passed pawns compared per file; doubled d-pawns made the far one look "pushed" | a push is credited only if the side's own pawn actually moved in the line |
| 39.Qxg5 "trades a bishop for a knight; trades queens" | the move's window ran through every capture that followed, on any square | a capture's window ends when its own exchange ends; a capture elsewhere is "what follows" |
| "wins a bishop and a pawn for a knight" | minor pieces of different kinds were not cancelled | knight for bishop is a swap; the net result is named ("a pawn", "the exchange and a pawn") |
| "meet the threat Bxc1 with Nxe3" (a recapture); "threatens Kh2" | the null-move test asks "what if you passed?", which mid-exchange is just "the exchange is not finished" | a threat must win material or mate, and is not reported when the best move is itself a capture; a capturing step says "first take on e3" |
| "meet the threat Nd3 with Ng3", while the line lets ...Nd3 happen | the step only looked at the first move | if the engine's line plays the "threat", the step says the engine allows it |
| "Black's rook on g2 is en prise" (defended by a knight) | "attacked by something cheaper or undefended", with the king as attacker | en prise = the static exchange wins material |
| "Isolated queen's pawn" for doubled d-pawns; "Botvinnik system" in a Ruy Lopez; "...c6 and ...d5" with no c-pawn | structure patterns did not require a single pawn; a White system was matched on Black's mirror image; break plans did not check their pawns exist | `single:` pawn rule; `owner: white` systems; a break plan needs a pawn on every file it uses |
| "Develop the bishop on b1 / knight on f1" for 20 moves | "on a home square" was any minor-piece home square | undeveloped = on its **own** starting square |
| White's win condition "attack on the king" while clearly worse; "trade queens" for the side a pawn down | the card scored pawn counts per wing without the evaluation | the win condition follows the evaluation band (clearly worse: defend first); a side down material is never told to trade unless the engine's line does |
| Queen-trade advice flipping every move; cards repeated word for word | each card computed alone | advice holds steady while material and evaluation (±1 pawn) are unchanged; a card shows only what changed since the last one, or folds |
| 33.Qe3?? explained by "a backward pawn on f2"; 31.Be3 blamed on b2 | the refutation's idea was the whole line's facts; "the problem" was any lost defender | the problem must be what the refutation goes after; new check "takes e3 away from the knight on g4: after ...h5 its only safe square is h2" |
| "a quiet pawn move", "tucks the king away" | label fallbacks | a pawn move names the lever it makes or the square it frees ("makes room for the bishop on a2"); a king move names the checks it steps out of |
| no endgame section after the queens came off; no result | the phase was the material count only; no game summary | queenless with ≤ 2 rooks + 2 minors each = endgame; the story lists material stretches (who was down, with or without compensation) and how the game ended |

Every class got a linter check (N1-N11) before it was fixed. Because the round-4 game came from the first holdout,
**a second holdout of 10 fresh games** (`benchmarks/review_qa/hold3.pgn`) was drawn before measuring. It exposed two
older classes the earlier sets had not shown (a rook "taking the open file" already held by the other rook; the king
as a blockader with the queens still on), which were fixed the same way.

Statements failing the linter (all checks):

| Set | Round-3 code | Round-4 code |
|---|---|---|
| dev (wc10) | - | 0.0% |
| holdout 1 (hold10, includes the round-4 game) | 1.3% | 0.1% |
| **holdout 2 (hold3, fresh)** | 1.1% | 0.0% |

The tester score stayed at 4/4/4 on a new game, which is the honest reading: each new game still shows new kinds of
wrong sentences, but fewer severe ones (17 -> 10 -> 13 -> 11), and none of the earlier classes came back.

## Round 5: a game with a mating attack and a long endgame

| Round | Game | Overall (club / coach / checker) | Severity-3 findings |
|---|---|---|---|
| 5 | **a new game** (Ramseier - Jahn 1991, Dutch defence, ends in a rook endgame) | 4 / 4 / 4 | see `testers/r5` |

None of the round-4 classes came back. New classes, by cause:

| What the testers saw | Cause | General rule now |
|---|---|---|
| 31...Nh5 "wins a rook" when it is mate in 8; 32...Nxf1 "as good as the best move" | the first pass (150k nodes) is too short where a run of checks decides | **sharp positions get a second, deeper search** (>= 2 checks in the first 6 plies of the best line, or a decisive evaluation; up to 16 positions at 900k nodes); a forced mate is said as "forces mate in N" in the verdict and "starts a forced mate in N" in the Why |
| "Qh4+ forks the king and the pawn on h2" | any two attacked targets were a fork | a fork is named on pieces only, and only if the line then wins one of the forked pieces |
| "Nxf1 wins two pawns" (it wins the exchange) | the Why counted material by value | material in every sentence is named by the pieces, through one function |
| "strips pawns from in front of the king" for knight checks | shelter counted around the king's *new* square after it moved | only when a shelter pawn is actually captured in the line |
| "the knight on g3 is en prise" when the capture is illegal (pin, check) | "en prise" did not ask whether the capture can be played | the capture must be legal for the side that would make it |
| 26.Qxc7?? explained only by what it gains | the blunder reason looked for loose pieces, not loose squares | "Qxc7 no longer guards c3: Nc3 lands there and hits the rook on d1 and the bishop on e2" |
| "d6 defends f8" (it blocks) | defend = the exchange on the square improves | if the move lands between attacker and target, it "blocks the attack" |
| "a5 makes room for the rook on a7" | any piece that could step onto the vacated square | only a minor piece that gains real scope there |
| the d-file advice swapping sides every half-move | the open-file tie-break used the sign of the evaluation | near equality both sides read "fight for the open file" |
| "+0.0 against -2.0" in a card | internal score leaked into text | removed; and a "better / worse pawn structure" reason is dropped when the listed weak pawns disagree |
| the same two endgame paragraphs on 30 half-moves | no folding for endgame ideas | folded like the cards ("unchanged since ...") |
| card at a recapture read the board before it | the exchange was only followed along the engine's line | when the game's own recapture is as good, the card is read after it |

Statements failing the linter (all checks, including the new N12-N18):

| Set | Round-4 code | Round-5 code |
|---|---|---|
| dev (wc10) | 0.9% | 0.0% |
| holdout 1 (hold10) | 1.0% | 0.1% |
| holdout 2 (hold3) | 1.1% | 0.0% |
| **holdout 3 (hold4, fresh)** | 1.3% | 0.0% |

The deeper search makes a cold review slower (about +15 s per game on two cores); reruns stay cached.

## Round 6: the explanation layer, tested on a new game (Serrano Aspa - Panelo 2003, Exchange Slav)

Scores 4 / 4 / 3. The new sections were judged directly; what they got wrong, and the rule now:

| Finding | Rule now |
|---|---|
| Opening plans for other variations (Meran, ...dxc4 and ...b5 in an Exchange Slav); ECO D10 instead of the PGN's D13 | a plan or idea sentence is kept only if every pawn move it names is still possible on the board at the end of the opening; sentences about other named variations are dropped; the PGN's ECO wins; the game's own first ideas are added ("13.a3 prepares b4; 18...h5 storms the enemy king") |
| 21...Nxd4 "creates a passed pawn" (a knight sacrifice) | a move whose window gives up a piece while the engine still likes the position is named a sacrifice, with what it is for (attack on the king, measured by checks and attackers near the king, or material coming back) |
| "11...Nxg3 wins a bishop", "7...Nxe4 wins a knight" (exchanges follow elsewhere) | material is counted over the whole forced sequence (captures and checks anywhere); trades credited to the move still use its own window |
| "25.Nxg3 wins the queen" (a recapture) | the played-move idea is counted from before the opponent's capture; a recapture reads "takes back the queen" |
| "23...g3 defends the bishop" (it threatens mate); "18...h5 luft" (a pawn storm); "13.a3 a waiting move" (prepares b4) | mate threats come first among purposes; pawn storms and supported advances are recognised |
| "30.Nxd5: leaves an isolated pawn" (it loses a knight) | a line that ends material down says "it gives up a knight over the line" first |
| Cards at 21...Nxd4 "+4, convert the extra material" | a card is read after an exchange only if the side to move did not give material (a sacrifice in progress keeps the board shown, and is marked so) |
| "Black's king is exposed" while White's king is the one attacked | a king counts as exposed for queen-trade advice only if the enemy pieces aim at it at least as much as at the other king |
| "Colle/London triangle (c3, d4, e3)" for Black's mirrored structure; "minority attack" with 2 against 2 | structure names are mirrored with the structure; a minority attack needs a minority |
| Lesson "forcing move won material (23.Ne2)" | the lesson names the move that was better and what it won ("instead of 23.Ne2, Bxd7 wins a bishop for a pawn") |

Linter after the round (all checks, including X1-X4 for the new layer): dev 0.0%, holdout 1 0.1%, holdout 2 0.0%,
holdout 3 0.0%, the round-6 game 0.0%, your games 0.0%.

## Rounds 7-11: explanation layer under test (five new games)

| Round | Game | Overall (club / coach / checker) | Severity-3 findings |
|---|---|---|---|
| 7 | Van der Plas - Novikov 2000 (Semi-Slav Moscow) | 4 / 4 / 4 | 4 / 5 / 8 |
| 8 | Mokal - Padmini 2008 (Najdorf) | 4 / 4 / 4 | 4 / 4 / 6 |
| 9 | Ascoy - Matsuura 2007 (Maroczy Bind) | 4 / 4 / 4 | 5 / 4 / 5 |
| 10 | Mackle - Wheeler 2011 (QGD Exchange) | 4 / 4 / 4 | 4 / 3 / 5 |
| 11 | Wang Yue - Bacrot 2015 (King's Indian) | 4 / 4 / 4 | 3 / 3 / 1 |

Rules added in these rounds (each found on one game, fixed for all):

- **Marks are verified**: every move that would get ?!, ? or ?? is re-searched (before and after, 900k nodes) before
  it is marked; "best" only for the engine's own first choice; "??" only if the mover is no longer clearly better;
  a turning point is a move after which the side that was level or better is worse.
- **Material** is counted over the forced sequence (captures and checks on any square, to the first quiet point) and
  only claimed if the end of the quoted line agrees; exchanges are finished before counting; "wins back" when it only
  restores the balance; a gain that comes later reads "it starts a sequence in which Nxe4 wins a pawn"; a refutation's
  material is only blamed on a move if the better move does not lose the same.
- **Threats**: "it threatens Bxf5, winning material", "threatens f5, trapping the bishop on g6" (only if no escape,
  including escapes with tempo), "threatens Qh2 mate"; a refutation names the opponent's threat along its line.
- **What changes** at every ?/??: the opponent's plan after the refutation (pawn runs, king routes) against ours after
  the better move.
- **Purposes checked against the line**: "prepares b4" only if b4 comes; "improves the rook" replaced by the route the
  line gives it; "a waiting move" dropped; "stops b4"; pawn storms after levers; forks and pins only from the move
  itself; sacrifices for promotion; no false "keeps the queens on" for a move that loses material.
- **Plan cards**: one evaluation language (the first look and the cards use the same bands and the review's verified
  evaluation); goals follow the wing where the engine line plays and hold only while pawns and material hold;
  "Mate: the engine mates in N" when a mate is on the board (no endgame slogans then); material warnings only when
  the evaluation supports them; routes printed without loops; castling shown as such.
- **Opening**: plans and sentences only if their pawn moves, castling and named systems fit the board and the
  variation; the structure's own plans for both sides; White systems (Colle, Botvinnik) never named for Black.
- **Lessons**: forcing-move lessons only for forcing moves; concrete plan and endgame lessons ("at 44.f4+, the
  engine's Rh8 and then 3 checks keep the enemy king busy"); a "keep doing" manoeuvre only for one piece on
  consecutive turns with a real gain.

The linter stays at 0.0-0.1% on all four holdouts. The testers' severe findings fell to 3 / 3 / 1 in round 11, but
the overall score stayed at 4: what is left is not false sentences but missing chess judgement (the plan a coach would
name, the long-term story), which a rule-based text layer reaches slowly.

## Round 12 and phase 1 (new scale: accuracy, readability, improvement, usability)

Round 12 scored 4/10 overall with six testers (two fact-checkers, two club players, two coaches). Every engine
verdict was right; about a third of the sentences built on them were false. Causes and the general rules added:

| Error class (round 12 example) | Root cause | Rule now | Check |
| --- | --- | --- | --- |
| "Kxd4 wins the queen for a pawn" for an even queen trade (22...Qxd4+) | Material counted from before the opponent's previous capture (a borrowed base), and each module counted material its own way | One module, `cu/material.py`: net balance from the position before the move to the line's quiet end, also counted from now when a base is given (the smaller wins), and the gain must still hold at the last position shown | P1, `test_material.py` |
| "f6 wins the queen for a pawn" (a promotion) | Promotion counted as a captured queen | Promotions are tracked separately and phrased "the pawn promotes on f8" | P1 |
| "Full compensation" while being mated | Average centipawns with mate scored as 0 | Winning chances (mate = 0 or 100), and "was getting mated" when a mate score is on the board | P6 |
| ?! in a won pawn ending; 64.Kc6 graded below the equally fast mate | Win% thresholds only; mate distances not compared | No marks when both evaluations are beyond 4 pawns or mate for the same side; a mate one move faster than before counts as best; a missed mate in one that stays available is a note, not a mark | P2 |
| "saves the knight" for Nc6 when Nb5 (played) saved it too | Reason not compared with the move played | Difference test: purpose, rescue and parried-threat reasons are dropped when the played move has them too | lessons |
| Endgame tips about an h3 pawn not on the board | Ideas built from the end of the engine line | Ideas are built from the board in front of the player | P5 |
| "Stay in the centre and hope for stalemate" in K vs K+P | Bare-king text did not look at what the opponent has | Against pawns only: stand in front, inside the square, take the opposition | |
| "...Bf5 / gets out to f5" with the bishop shut in by e6 | Plan feasibility checked pawns and castling only | Named piece moves must be reachable in two moves; "gets out to" judges the bishop still at home | `test_material.py` |
| "Trap: if O-O?" under White's move | Trap text did not name the side | "Trap for Black: if ...O-O??"; natural knight moves tried first (5...Nbd7?? 6.Nd6#) and the trap goes into the opening summary | P4 |
| "8.Bxe7 threatens Bxd8" | A capture that is simply taken back was read as a threat | No threat statement for a capture the opponent can take back | |
| 38.Rb3 "sends the rook b6-b7-h7" | Loop-free route dropped the move's own square | A route is credited only if it passes the square the move goes to | |
| 13...Nb4 "a piece to a strong square" (a3 chases it) | Outpost wording without the pawn test | "Strong square" only if no enemy pawn can still attack it | |
| "5 moves" with 4 listed | List cut at 4 | Lists show up to 6 and "and N more" | P7 |
| "Black wins material (21...cxd4+)" in the phase summary | Phase themes read from engine-line text | Material themes need a real gain in the game after the reply; captures are not "pushing a passed pawn" | |
| 16...Qb4+ "can no longer castle" | Line-based, ignored the block 17.Nd2 | Only when every legal reply gives up the right | |

Linter on the four hold-out sets after phase 1: 0.0% (1-3 failures per 13,000-16,000 statements), both user games 0
failures; the new P checks found 2-6 errors per set on the round-11 code and 0 after.

### Round 13 (phase 1 gate, four fact-checkers on the user's game and a fresh 1992 game)

Accuracy 6 from all four checkers (round 12: 5); true claims 72%/76% (user game) and 73%/66% (fresh game), round 12
55-62%. New error classes found and the general rules added:

| Error class | Rule now | Check |
| --- | --- | --- |
| "Stays lost whatever is played" for the winning side | The decided-position text follows the sign of the evaluation | P8 |
| "Stops Qb4+ (a check that wins the queen)" when the queen was already en prise | A check only counts for what it adds: a capture possible without it is its own threat | |
| "Kc7 stops f8=Q+" when the pawn still promotes | A threat is stopped only if no move of that piece to that square (any promotion) still works | |
| Rook-ending advice while the rooks are traded | No ending-type ideas on a move that takes a piece | P10 |
| "Full compensation" while the evaluation runs against the side | Compensation is judged by the worst point of the stretch, not the average | P6 |
| "Activates the king" for a retreat; "closer to the action" for Ke8 | Only for king moves toward the centre or forward | |
| "An attack where the enemy king is" with the king on d1 | Only when the king is on that wing (a-c or f-h) | P13 |
| "The passed a-pawn runs" while the enemy has an a-pawn | "Passed" only if passed now; otherwise "becomes passed" | |
| "Rooks on the c-file after the c5 break" with no c-pawns | A named break needs a pawn on that file | |
| Kingside storm plans after White castled long | Wing-attack plans need the enemy king on that wing | |
| "Rf2 defends b2" through a blocking rook | "Defends" only for a direct defence; otherwise "blocks the attack" or nothing | |
| "...fxe4 trades knights" | A pawn capture "leads to a trade" | |
| "Wins back the exchange" when one pawn down | "Back" only if the gain does not exceed the deficit | |
| "X is 0.4 pawns better" within noise | Queenless verdicts get the deeper search; numbers only from a full pawn, "a little more precise" below | |
| Middlegame turning point handed straight back (13...Nb4, then 14.Be4??) | A turning point must still hold 2-6 plies later | |
| "Nb5 fail to a6" | Plural only for different moves | |
