# Review any game: setup and steps

## Once
1. Python 3.11+; `pip install python-chess pyyaml numpy onnxruntime` (see also `requirements.txt`).
2. Stockfish 17 or newer: download it from stockfishchess.org and set `STOCKFISH` to the program file.
3. Human-move percentages (optional): `pip install maia2 torch onnx`. The first review writes `data/maia2_rapid.onnx`; after that
   only `onnxruntime` is needed. Without it the review simply has no percentages.
4. The opening book (`knowledge/openings/masters.bin`, over-the-board games by players rated 2200+) is in the repo.

## Every game
    python3 scripts/analyse.py game.pgn --depth instant --me YourName   # 7 to 17 s
    python3 scripts/analyse.py game.pgn --depth fast --me YourName      # 13 to 30 s
    python3 scripts/analyse.py game.pgn --depth deep --me YourName      # 45 s to a little over two minutes
    python3 scripts/analyse.py game.pgn --depth max --me YourName       # about eight minutes; the most important marked moves get a search per candidate

Times: six games of 45 to 138 half-moves on 2 slow server cores. The engine part (about two thirds) gets shorter with every core.

You get an interactive `.html`, a plain `.md` and the `.json`. A Lichess export with clock times also gives "Use of time".
The same input gives the same report on the same Stockfish program file: searches are fixed by node count, not by time.

## How the report is made (cu/)
engine.py (search) -> review.py (marks, lines) -> divide.py (phases) -> square_map.py (worth of every piece on every square) ->
briefing.py (big lines at the start of a phase, each break, trade and square tested) -> journey.py (where a piece is going) ->
reasons.py (simple reasons: not taking back, a piece left hanging, the missed moment) -> playout.py (every plan is played out against the best replies; what does not hold is not shown) ->
plan_windows.py (plans that several engine lines share) -> coach_view.py (key moments, lessons) -> line_notes.py (what each move of a
line does) -> long_view.py (what a trade or square changed later) -> gates.py (drops what the board, evaluation or game contradicts) ->
story.py (the game by phase) -> aspects.py (summary, good/bad) -> follow.py (the plan after each move). More: `docs/coach-review.md`.

## Testing without fooling yourself
* `scripts/own_games.py --pool tune|test`: fixed split of real games; only `tune` may be looked at while building.
* `scripts/claims_check.py`, `scripts/reason_check.py`, `scripts/briefing_check.py`: independent checks of statements, reasons and the
  big lines (they share only the engine with cu/). `briefing_check.py --engine 2000000` also searches every tested claim much deeper.
* `scripts/lint_text.py`: broken sentences (loose punctuation, empty brackets) in finished reviews.
* `scripts/advice_check.py`: is the recommended move still good after a search of millions of nodes? (slow)
* `scripts/pattern_check.py`: the pattern behind a mistake (`cu/patterns.py`), checked on the board.
* `scripts/story_check.py`: what one enemy man costs a piece, against real searches (88% the same direction, 7% the opposite).
* `scripts/story_facts.py`: every sentence of the piece story (`piece_story.js`), checked again with python-chess.
* `scripts/opening_check.py`: every sentence and number of the opening comparison (`cu/opening_depth.py`).
* `scripts/map_check.py`: the piece-square map against a search a thousand times longer.
* `scripts/depth_check.py DEEP FAST`: what a faster setting loses.
* `scripts/endgame_types_check.py`: endgame advice on random positions.
* `scripts/rebuild_coach.py`: new wording on old analyses, about two seconds per game; `--tests fast` also repeats the piece map, the
  cards and the plan tests. Both need Stockfish, but not a new analysis of the moves.
