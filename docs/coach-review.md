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

Opening and endgame moves get the engine part; the app's opening book and endgame tablebase cover those phases.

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
(`~/.cache/chess-coach/engine.sqlite`). Measured on 2 cores at 150k nodes, cold cache: 42 s for a 65-move game,
52 s for a 48-move game; a second run of the same game takes about 1 s. On a 4-8 core laptop or a GitHub runner it is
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
