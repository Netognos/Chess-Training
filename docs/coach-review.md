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

**End of the opening** (the first middlegame position, or later if theory goes on): a card with plans for **both
sides**: each side's next moves in the engine's line as numbered arrows (blue White, green Black), the named pawn
structure and its plans from the structure knowledge (outposts, breaks, files; plans the engine's line carries out
first), and each side's line to step through.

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
