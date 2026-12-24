# ♞ Chess Coach

A personal chess trainer that runs entirely in your browser: on your laptop or your phone, with no server and no account. Stockfish 19 runs locally (WebAssembly).

- **Games**: import your games from Lichess or Chess.com (by username) or from a PGN file, and analyse them with Stockfish. Pick any mix of bullet, blitz, rapid, classical and correspondence, or only exact time controls (e.g. `3+0, 3+2`). Six analysis depths (12 to 22 half-moves, reached on every device), each with the rough engine strength (≈2400 to ≈3000 Elo); leave the game limit empty to load every game in the period. A running analysis can be paused, resumed or cancelled (finished games are kept). Positions shared between games are analysed once, and forced moves are skipped.
- **Phases and transitions** (Report): games are split into opening / middlegame / endgame exactly like Lichess does (its Divider rules). Start + opening + middlegame + endgame = your score: each phase shows how many points of win chance it adds or costs over all games, with a 95% range. A timeline shows when each phase starts and how many games end in it, and tables show what happens after you come out of the opening better, equal or worse. Your centipawn loss, accuracy and errors are compared with your opponents' in the same phase, so a phase is only called weak when you are outplayed there (not just because it has the most blunders). The Report can be filtered by time control.
- **What went wrong**: every mistake and blunder sorted by phase and cause (time trouble, tactical, endgame technique, positional), with what it cost per game and your costliest errors to open on the board. These show up as points to work on even in phases you win on balance.
- **Learn** (Train → Learn): 13 short lessons from zero (how each piece moves, capturing and piece values, check, checkmate, castling and en passant, reading moves, how to start a game), each with exercises on the board, then games against the computer at 6 easy-to-club levels with hints and take-backs.
- **Coach review** (Analyse → Coach review): every move of a game explained on the board. Arrows for the move played, the better move, the threat and the plan; step through why a move fails, the better line and the plan with Next / Back; in the middlegame the full coach (structure, plans ready or premature, the long-term plan step by step). Reviews are made with Stockfish + the coach's plan layer in Python: upload a PGN into `games/` on GitHub and a workflow reviews it, or run `python research/scripts/review_game.py game.pgn --html` (about a minute per game). See `docs/coach-review.md`. **Make one on your phone**: open a game in My games and tap *Normal* or *Quick* under "Coach review"; the first time 26 MB is downloaded, then it works offline.
- **My games** (Analyse → My games): every analysed game stays stored; filter by period, time control, colour, result or opponent, and replay a game move by move with the mistakes marked.
- **Period and progress**: one period choice (last 30 days … 12 months, or from–to) decides which games count in Report, Compare and Weak points; the Report shows rating, score, accuracy, centipawn loss and blunders per month (or week) as small charts.
- **Weak points in depth** (Train → Weak points): your mistakes grouped by kind (tactics, positional, opening, endgame technique, time trouble) and ranked by what they cost you. For each: the patterns in your own games with numbers, your 6 costliest positions with what went wrong, the principles and a before-every-move routine, links to the matching training, and books, YouTube and free Lichess material for your rating.
- **Patterns** (Train → Patterns): which pattern is behind each of your mistakes (loose piece, double attack, pin, wrong trade, a check you did not count on, …), ranked by what it costs you per game, with when it happens (move range, piece, opening, time control, clock), the numbers per month and whether it is getting better. Differences are only named when they are bigger than chance. **Train it** makes exercises from your own positions: first you punish your own mistake from the other side, a day later you find the better move yourself; they come back after 1, 3, 7, 21 and 60 days. Or practise the top 5 mixed, without the name of the pattern, or similar positions from other games around your rating. Home → Today gives three positions a day of the pattern that costs you most. A pattern only counts as **beaten** when it comes clearly less often in your new games than before you started training it (less than a 5% chance that it is luck). Compare shows the patterns of two players, or of yourself in two periods. Games you loaded earlier are completed once by Stockfish in your browser.
- **Compare players**: put two players side by side (another player in the app, or one read from a backup file): score, accuracy, centipawn loss, blunders, phases, style, openings and test results, with the clearly better side highlighted.
- **Openings**: a library of 36 openings with the idea, typical plans, strong and weaker sides, how sharp they are and which player type they suit; pick your own repertoire. **Opening book** for every position (on each opening page and on the Board): the named book moves (Lichess opening list, offline), master and Lichess 1800+ statistics (with a free Lichess token), and what you played yourself.
- **Report**: accuracy per phase (opening, middlegame, endgame); mistakes per 100 moves; the type of each error (missed tactic, hung piece, time trouble, endgame technique, positional); openings grouped by family (Sicilian, Queen's Gambit, …) and expandable to the variations you played, with wins/draws/losses and win chance after the opening; endgames reached; converting winning positions and saving lost ones. From that, it lists your **strengths and weak points** and builds a **weekly training plan**, based on GM Kuljasevic's study split and shifted toward your weak areas.
- **Puzzles**: your own biggest mistakes come back as puzzles, with spaced repetition (1, 3, 7, 21 and 60 days).
- **Endgames**: the theory positions you need to know (basic mates, square rule, opposition, Lucena, Philidor, K+B+N), played out against the engine. You can add your own positions.
- **Board**: analyse any position with the top 3 engine lines, play on against the engine, or copy the position as a "what's the plan here?" question for Claude.
- **Read the position**: a breakdown of any position without the engine (material and imbalances, loose and hanging pieces, the opponent's threats, your forcing moves, king safety, pawn structure, activity), plus what that means for your plan.
- **Think sheet**: the 5-question thinking routine and your candidate moves, each with the idea behind it. The engine checks the candidates only when you ask. Save it all to the **Notebook**.
- **How to evaluate**: a short guide to judging who is better and why, in the Board and Notebook tabs.
- **Log**: everything you do is logged per player, along with your next steps and repertoire notes. You can export it as Markdown, and back up or restore everything as JSON.

**Part 2: Test & profile**
- **Position test** (quick: 18 positions, full: 45, plus a 10-position Style test and a 5-line Deep calculation test): adaptive to your level. You put your line on the board (the pieces stay put) or type it, and write down *why*. Extra lines for other defences can be marked ✓/✗ and are checked by Stockfish. It measures your score per category, your calculation depth (how many moves of the solution you find), your time, and the character of your moves.
  - Tactical positions: 2,441 from the Lichess puzzle database (CC0), rated 600-3000, picked at random inside a rating window around your level and avoiding positions you saw in earlier tests, categorised by Chess Coach into attack & mate, defence, calculation, sacrifice, quiet move and endgame.
  - Positional positions: [neilgd/chess-position-analysis-results](https://github.com/neilgd/chess-position-analysis-results) (MIT): 2,204 positional puzzles selected and classified by WIM/FM Liwia Jarocka, WGM Michalina Rudzińska and WGM Margarita Voyska.
  - The approach follows IM Igor Khmelnitsky's *Chess Exam and Training Guide* (a rating per category instead of one overall number).
- **Player profile**: your player type following GM Lars Bo Hansen's model (activist, reflector, pragmatist, theoretician; as described by GM Karsten Müller and GM Luis Engel), based on the test, a questionnaire and the style statistics from your games (sacrifices, opposite-side castling, accuracy when ahead/equal/behind, …). It also shows the openings you play now, the ones you score worst against, the openings that fit your type, and your work points.
- **Training modules**: practise per category at your level.

Multiple players are supported: each one has their own profile, analysis, puzzles and log.

## Put it online with GitHub Pages (5 minutes)

1. Create a new repository on GitHub, e.g. `chess-coach` (**Public**: GitHub Pages is free for public repos).
2. Upload all files from this folder: **Add file → Upload files**, then drag in the whole contents, including the `vendor` folder. Commit.
3. Go to **Settings → Pages**. Under *Build and deployment*, set Source = **Deploy from a branch**, Branch = **main**, folder **/ (root)**. Save.
4. After about a minute, the app is live at `https://<your-username>.github.io/chess-coach/`. Open it on your phone and use "Add to Home Screen".

From the command line:

```bash
cd chess-coach
git init && git add . && git commit -m "Chess Coach"
git branch -M main
git remote add origin https://github.com/<your-username>/chess-coach.git
git push -u origin main
# then enable Pages as in step 3
```

## Run it locally

You need a small web server, because ES modules and Web Workers don't work from `file://`:

```bash
cd chess-coach
python -m http.server 8000
# open http://localhost:8000
```

## Good to know

- **Your data stays in your browser** (localStorage). Make a backup regularly via **Log → Backup**. Use the same backup to move to another device (laptop ↔ phone).
- **Analysis speed**: about 7–12 s per game on a laptop, slower on a phone. Lichess games that already have a server analysis are processed much faster, because their evaluations are reused.
- **Engine limits**: this Stockfish build has no endgame tablebases. For K+B+N vs K it shows only about +1.5, even though the position is a forced win, so that drill only checks whether you mate within 50 moves.
- **Coach reviews made in the app** stay on that device (IndexedDB) and are not in the backup; make them again with one tap. Keep the app open while one is being made.
- **Error tags** are rules of thumb, e.g. "the best move was a capture or check" counts as a missed tactic. They are good for spotting patterns across many games; for any single position, look at it yourself.
- **Downloading games**: the Lichess and Chess.com APIs allow requests from browsers. If it ever fails, export a PGN on the website and paste it in.

## Project structure

| File | Contents |
| --- | --- |
| `index.html`, `style.css` | Page and styling |
| `app.js` | UI: tabs, storage, training flows |
| `analysis.js` | PGN → per-game analysis → player profile |
| `coach.js` | Diagnosis, strengths/weak points, training plan |
| `test.js` | Test, results, player profile, training modules |
| `testbank.js` | Test positions (tactical + positional) |
| `reader.js` | "Read the position": rule-based position breakdown |
| `engine.js` | Stockfish (UCI) wrapper |
| `board.js` | Chessboard (tap or drag) |
| `coachreview.js`, `coachworker.js`, `engineworker.js`, `coachengine.js`, `coach/` | Coach reviews on the device: the Python coach of `research/cu` in WebAssembly, with one Stockfish per processor core |
| `data.js` | Endgame positions, training advice, starter repertoires |
| `vendor/` | chess.js (BSD-2), Stockfish 19 lite WASM (GPLv3) |

## Licence

GPL-3.0 (see `LICENSE`), because Stockfish is GPLv3. Piece images: Colin M.L. Burnett (cburnett), GPLv2+. chess.js: BSD-2-Clause (`vendor/chess.js.LICENSE`). Coach reviews in the app: Pyodide (MPL-2.0), python-chess (GPL-3.0), PyYAML (MIT), see `coach/README.md`.
