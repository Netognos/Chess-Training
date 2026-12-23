# Chess knowledge base

Structured chess concepts for the understanding layer. Every concept has the same fields
(see `schema.json`), and concepts link to each other (`related`, `leads_to`), so the system can follow
chains such as *pawn structure → minority attack → weak pawn → restricted pieces → endgame advantage*.

| File | Contents | Count |
|---|---|---|
| `concepts/tactics.yaml` | tactical motifs (pin, fork, skewer, deflection …) | see `build/stats.json` |
| `concepts/strategy.yaml` | positional and strategic concepts, calculation | |
| `concepts/endgames.yaml` | endgame theory: principles and named positions | |
| `concepts/openings.yaml` | pawn structures, opening principles, typical breaks | |
| `openings/profiles.yaml` | 36 opening profiles (idea, plans, strengths, weaknesses), from the app's `openings.js` | 36 |
| `openings/lichess_openings.tsv` | ECO / name / moves of 3,400+ named lines (Lichess chess-openings, CC0) | |
| `build/` | generated: validated JSON of everything above + examples attached from Lichess puzzles | |

## Rules for this folder

1. **Own words.** Definitions and explanations are written for this project. No text is copied from
   books, websites or courses. Classical works are cited as the origin of an idea (most are in the
   public domain, e.g. Philidor 1749, Steinitz 1889, Capablanca 1921), but their text is not reproduced.
2. **Every position is checked.** `lab/scripts/build_knowledge.py` verifies each FEN with python-chess
   (legal, side to move, piece counts); endgame claims with ≤ 4 pieces against Syzygy tablebases;
   larger endgames with Stockfish (recorded as "engine-checked", weaker than tablebase-proven).
   A position that fails its check makes the build fail.
3. **Sources and licences** are recorded per imported file (`SOURCES.md`) and, where an idea has a clear historical
   origin, per concept (`sources`). An empty `sources` list means general chess knowledge written in our own words
   (most concepts); it does not mean a source was hidden.
5. `identify` describes how the concept is recognised in chess terms; the `detector` (if any) implements a stated
   subset of it. `detector: null` + `detector_planned` marks concepts whose detector is designed but not implemented
   (most strategic concepts).
4. **Established knowledge only.** Research hypotheses from this project live in `docs/`, not here.

Licence of the hand-written content in this folder: GPL-3.0, like the rest of the repository.
