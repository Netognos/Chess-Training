# Coach review: every move of a game, explained on the board

A PGN goes in; a review comes out that the app shows under **Analyse → Coach review**:

* the board at every move (the position *before* the move, so you see the decision), with arrows: the move played
  (coloured by verdict), the better move (green), the opponent's threat (orange, dashed), the plan (blue, numbered)
  and the long-term steps (purple);
* the verdict (best / good / inaccuracy ?! / mistake ? / blunder ??), the evaluation before → after, and in words
  what was better and **why the move fails**: what the punishing answer wins, or the mate it allows;
* lines to **step through with Next / Back** on the board: the better move, why the move fails, the plan, the threat,
  and each of the engine's top 3 moves;
* in the middlegame the full coach: first look, structure, the opponent's idea, which plans are ready or premature,
  the long-term plan step by step (tap a step to see it on the board), trades;
* accuracy and error counts per side, an evaluation graph (click to jump) and the turning points.

**Opening.** While the game follows theory, moves are marked *Theory* (no "better move"): a move is theory when
masters played it at least 5 times in that position, or when it is on a named line of the Lichess opening list. The
master book (`knowledge/openings/masters.bin`, Polyglot format) was built from KingBase 2017 games where both players
are rated 2200+, first 30 plies (`research/scripts/build_master_book.py`). The first move out of theory says how
often masters played it and what they chose instead.

**Plans after the opening**: a card for **both sides**: win condition, how to play, stronger / weaker, what to avoid,
the next moves with what each does (numbered arrows, blue White, green Black), the named pawn structure and its
plans (outposts, breaks, files; those the engine's line carries out first), and each side's line to step through.

**Why the engine's move.** Every move gets a "Why" line: what the engine's line accomplishes, read from the position
at the end of the line (after the exchanges) compared with now: material won, which pieces are traded and what ending
that leaves (with its evaluation), passed pawns created or pushed, new weaknesses for the opponent, the enemy king's
shelter, rooks on open files, knights on outposts, activity. It is contrasted with the move played or the next-best
move, e.g. "Why Rxd6+ (51. Rxd6+ Kxd6 52. Kf6 ...): it trades rooks; it goes into a king-and-pawn ending that is
winning (+6.8). Re3 keeps the rooks on (+2.7 instead of +6.8)." (`research/cu/line_effect.py`)

**How to play the position.** For both sides: the win condition (convert extra material, push the passed pawn, the
majority, a weak enemy pawn as target, an attack where the king is, the bishop pair, a development lead, or defend),
where each side is stronger and weaker on the board (queenside / centre / kingside: pawn majorities, space, pieces
aimed there, the enemy king and its shelter; switch on *Strong / weak zones* to tint them and ring the weak pawns),
how to play (development, rooks to files, what to trade or keep and why, blockades) and what to avoid
(`research/cu/assess.py`). When the move is part of an exchange, it is read after the exchange.

**One plan, two colours.** Blue numbered arrows are the engine's next moves for the side to move; the plan card lists
them with what each does (develops, castles, takes back, rook to the open file ...). Purple dashed arrows are the
long-term steps, drawn as routes over several moves (a knight's path to its square, the rook to its file, the
opponent's move a *prevent* step stops); each step says whether the blue moves already do it ("blue arrow 2") or
comes later.

**End of the opening** is now when development is over: both sides have at most one minor piece at home and have
castled (or can no longer castle), or the queens are off; never before theory ends, at most four moves into the
middlegame, not in the middle of an exchange.

**Tactics in words.** When the best move (or the move played) looks like it hangs a piece, the review searches the
natural capture and names the tactic that punishes it, e.g. "Bxh7 looks like it gives away the bishop, but if Rxh7,
then Qg6+ forks the king and the rook on h7", with a line to step through. Punishing lines get their motif too
(fork, pin, discovered attack or check, double check, mate), and a capture that looks free but loses says so.

**Endgame.** A better move is only shown when it is at least `--endgame-min-cp` (default 10) centipawns better, with
the reason in endgame terms (rook behind the passed pawn, king to the pawn, blockade, cut the king off ...) and the
best line as numbered blue arrows. Every endgame position gets an *Endgame ideas* card for both sides, by the type of
ending and the evaluation (winning / better / equal / worse / losing): Do and Don't, with arrows and marked squares
where the rule names one (king next to and in front of the passed pawn, rook behind passed pawns, blockade squares,
key squares and opposition in pawn endings, Lucena / Philidor with rook and pawn against rook, wrong bishop with a rook
pawn, pawns on the other colour than the bishop, opposite-coloured bishops, perpetual check in queen endings, and
which material to trade when ahead or behind).

## Three ways to make a review

1. **From GitHub (also from a phone).** Upload a PGN into `games/` (Add file → Upload files). The *Review games*
   workflow reviews every new game and commits the result to `reviews/`; a few minutes later it is in the app.
   Set the repository variable `CHESS_ME` to your username(s) so the board is shown from your side.
2. **On your computer.**
   ```
   pip install chess pyyaml                      # Stockfish on PATH, or STOCKFISH=/path/to/stockfish
   python research/scripts/review_game.py my_game.pgn --html --me YourName
   ```
   This writes `reviews/<date>_<white>_vs_<black>.json` (for the app), updates `reviews/index.json`, and with
   `--html` a single self-contained `.html` that opens in any browser, offline, and can be sent to anyone.
3. **Open a review file** in the app (Coach review → Open a review file).

Options: `--nodes` (engine nodes per position, default 150k), `--coach middlegame|all|none` (where the full coach
runs), `--side white|black` (full coach for one side only), `--workers` (Stockfish processes, default one per core),
`--skip-existing`.

## Speed

All engine work of a game is collected first and searched in a few large batches over every core (one single-threaded
Stockfish per core); the coach's own per-position calls are then answered from the SQLite cache
(`~/.cache/chess-coach/engine.sqlite`). Measured on 2 cores at 150k nodes, cold cache: about 55 s for a 65-move game
(including the theory lookups and the tactic checks); a second run of the same game takes about 1 s. On a 4-8 core laptop or a GitHub runner it is
roughly 2-4 times faster. Lower `--nodes` (e.g. 80k) halves the time at some cost in depth.

## Steps per game

1. Read the PGN; build every position.
2. Engine: MultiPV 5 for every position (one batch) → evaluation, verdict, better move, punishing line.
3. Middlegame positions: collect what the coach needs for all of them in batches (null move for the threat, the
   plan candidate moves for both sides, the trade positions), then run the coach per position: dossier → claims
   (tactics, threats, plans ready / premature, the move played) → text sections → long-term plan
   (`decide.setup_plan`, tuned in self-improvement cycles 1-2) → arrows and marked squares.
4. Write JSON (and HTML).

## Files

| File | What |
|---|---|
| `research/cu/review.py` | the pipeline (`review_pgn`, `review_game`) |
| `research/cu/book.py` | theory: master book + named openings |
| `research/cu/tactic_words.py` | static exchange and tactic motifs in words |
| `research/cu/endgame_ideas.py` | endgame rules for both sides |
| `research/cu/assess.py` | how to play a position: win condition, strong and weak zones |
| `research/cu/line_effect.py` | why the engine's move: what its line accomplishes |
| `knowledge/openings/masters.bin` | master opening book (Polyglot) |
| `research/scripts/review_game.py` | command line; index; self-contained HTML |
| `review.js`, `review.css` | the viewer (app page and the HTML files) |
| `review.bundle.js` | `review.js` + `board.js` + `chess.js` in one script for the HTML files (`sh tools/build_review.sh`) |
| `.github/workflows/review-games.yml` | reviews new PGNs in `games/` |
| `reviews/` | the reviews the app lists |

## Review file format (version 1)

`headers`, `result`, `orientation`, `summary.{white,black}.{accuracy,inaccuracies,mistakes,blunders}`,
`key_moments` (plies), `phase_start`, and `plies[]`, each with `num`, `san`, `uci`, `fen` (before), `fen_after`,
`phase`, `eval` / `eval_after` (White's view: `wp`, `cp`, `mate`), `loss`, `cls`, `symbol`, `text`,
`arrows[]` (`from`, `to`, `color`, `layer`), `marks`, `lines[]` (`name`, `kind`, `start`, `moves[]` with
`san`, `uci`, `fen`), `alternatives[]`, and in the middlegame `coach[]` (`title`, `text`) and `steps[]` (`text`,
`arrows`, `marks`).

## The explanation layer

On top of the engine's verdicts the review now says what a coach would add. Every sentence is built from something
that can be checked on a board, and the linter checks it (X1-X4).

| Section | What it says | Built from |
|---|---|---|
| **The opening** (game start) | name and ECO (the PGN's ECO when given); the idea of the opening from the opening profiles, keeping only sentences and plans whose pawn moves are still possible on the board at the end of the opening, and dropping sentences about other variations; the structure reached; who left the master games and with which move; "In this game": the first concrete ideas after theory | `knowledge/openings/profiles.yaml`, the structure detector, the master book |
| **Lessons** (game start and end) | 2-3 per player, grouped by the cause of their mistakes (a forcing reply missed, a square or piece no longer guarded, a trapped piece, a loose piece, a forcing win missed, a pinned defender, quiet moves without a plan, endgame tempo), each with the moves; plus a "keep doing" line for engine moves found in the critical phase (recaptures and check evasions excluded) | the verdict of each mistake |
| **Idea of the move played** (each move that was not the engine's first choice) | what the move actually does: its purpose, its line's effect (wins, gives up, sacrifices, trades), and what comes next | the engine's best line *after* the move |
| **Concrete plan** (endgame moves) | for each side, what its pawns, king and pieces do along a 16-ply engine line: "the passed a-pawn runs a4-a7", "the king goes e6-b7 to stop the a-pawn", "the rook goes a1-a5 behind its passed a-pawn", material won; arrows on the board on demand | replaying the engine line |

New purposes for single moves: "threatens mate (Qh2#)", "storms the enemy king with the pawn", "prepares b4 (the pawn
will be supported there)", "takes back the queen", "it sacrifices a knight for two pawns for an attack on the king
(3 checks follow in the line)" / "and the line wins it back", "it gives up a knight over the line".
