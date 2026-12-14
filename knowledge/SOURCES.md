# Sources and licences

| Resource | Used for | Licence | Origin / version | Copied? |
|---|---|---|---|---|
| Lichess chess-openings | `openings/lichess_openings.tsv` (ECO, name, moves) | CC0 1.0 | github.com/lichess-org/chess-openings, commit 48a8c0e | yes, unchanged (a–e files concatenated) |
| Lichess puzzle database (via `FeXd/puzzle-chess` mirror) | example positions attached to tactical concepts; puzzle benchmark | CC0 1.0 (Lichess open database) | github.com/FeXd/puzzle-chess `puzzles/offline/puzzles.csv` (24,595 puzzles: id, FEN, solution, rating; no themes) | subsets only, with puzzle ids |
| Lichess puzzle tagger (`cook.py`) | recomputing Lichess themes from known solutions (ground truth) | AGPL-3.0 | github.com/ornicar/lichess-puzzler, commit 8e24b6d | yes, in `third_party/lichess_tagger/` |
| Syzygy tablebases (3–4 pieces) | verifying endgame claims | free to use (generated data) | python-chess test data, github.com/niklasf/python-chess `data/syzygy/regular` | no: downloaded by `research/scripts/fetch_data.sh` |
| Stockfish 17.1 | engine checks | GPL-3.0 | official-stockfish/Stockfish tag sf_17.1 (+ research patch) | no (binary built locally) |
| Chess Coach `openings.js`, `data.js` ENDGAMES | opening profiles, endgame positions | project content, GPL-3.0 | this repository | exported |
| Pawn-structure literature | `structures/structures.yaml` (names, grouping, standard plans) | project content, GPL-3.0 | Soltis *Pawn Structure Chess* 1976; Kmoch *Pawn Power in Chess* 1959; Flores Rios *Chess Structures* 2015; Nimzowitsch *My System* 1925 | **no text copied**; plans written in our own words |
| Classical literature | origin of named ideas (cited per concept) | public domain where stated | Philidor 1749/1777, Steinitz 1889, Capablanca 1921, Nimzowitsch 1925 (English 1929), Salvio 1634, Réti 1921 study, Vančura 1924 | **no text copied** |

## What was attempted and not possible here

* **Public-domain book texts** (Capablanca's *Chess Fundamentals*, Philidor, Steinitz on Project Gutenberg):
  Project Gutenberg is not reachable from this build environment. Concepts are written in our own words and
  cite these works as the origin of the idea. Importing the texts as a searchable reference corpus is listed
  as future work (they would need a check of the exact edition's copyright status per country).
* **Lichess studies**: study content is user-generated with mixed licences; not imported.
* **Full Syzygy 5–7 piece tables**: too large (5-piece ~1 GB, 7-piece ~17 TB). Positions with 5+ pieces are
  checked with Stockfish instead and marked `engine_checked`. The app itself uses the Lichess tablebase API.
* **Lichess opening explorer statistics**: need network access to explorer.lichess.ovh (not reachable here) and
  a token; the app already supports it with the user's own token.

## Quotes and maxims

Short maxims attributed to players ("loose pieces drop off", "all rook endings are drawn") are paraphrased
and attributed, not quoted from a book.
