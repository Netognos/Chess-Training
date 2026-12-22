# Review any game: setup and steps

## Once
1. Python 3.11+; `pip install python-chess numpy onnxruntime` (see also `requirements.txt`).
2. Stockfish 17 or newer: download it from stockfishchess.org and set `STOCKFISH` to the program file.
3. Human-move percentages (optional): `pip install maia2 torch onnx`. The first review writes `data/maia2_rapid.onnx`; after that
   only `onnxruntime` is needed. Without it the review simply has no percentages.
4. The opening book (`knowledge/openings/masters.bin`, over-the-board games by players rated 2200+) is in the repo.

## Every game
    python3 scripts/analyse.py game.pgn --depth fast --me YourName      # about 10 s on 2 cores, less on more cores
    python3 scripts/analyse.py game.pgn --depth deep --me YourName      # one to two minutes
    python3 scripts/analyse.py game.pgn --depth max --me YourName       # several minutes, every candidate searched on its own

You get an interactive `.html`, a plain `.md` and the `.json`. A Lichess export with clock times also gives "Use of time".
The same input gives the same report on the same Stockfish program file: searches are fixed by node count, not by time.

## How the report is made (cu/)
engine.py (search) -> review.py (marks, lines) -> plan_windows.py (plans that several engine lines share, each tested) ->
coach_view.py (story, key moments, lessons) -> line_notes.py (what each move of a line does) -> long_view.py (what a trade or
square changed later) -> gates.py (drops what the board, evaluation or game contradicts) -> aspects.py (summary, good/bad).

## Testing without fooling yourself
* `scripts/own_games.py --pool tune|test`: fixed split of real games; only `tune` may be looked at while building.
* `scripts/claims_check.py`, `scripts/reason_check.py`: independent checks of statements and reasons (no code shared with cu/).
* `scripts/depth_check.py DEEP FAST`: what a faster setting loses.
* `scripts/endgame_types_check.py`: endgame advice on random positions.
* `scripts/rebuild_coach.py`: new wording on old analyses, about one second per game.
