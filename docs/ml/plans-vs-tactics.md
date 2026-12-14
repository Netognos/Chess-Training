# Plans and tactics learned from World Championship games

Code: `ml/chessml/planset.py` (data), `plannet.py` (models), `relabel_kinds.py`, `moments_eval.py`.
Results: `benchmarks/ml/plannet/`. Model: `ml/models/plannet_v1.pt`.

## Data

* Games: the `WorldChampionships` folder of github.com/rozim/ChessData (World Championship matches, candidates,
  interzonals and some 19th-century events; 4,697 games). Game scores are used as data; the raw PGN files are not
  committed.
* Plan set: every middlegame position (plies 16-90) of every game, 210,257 positions, no engine. Label: the plan
  kinds the side to move carries out with its next three moves (break, passed pawn, outpost, file, weak-pawn target,
  wing attack, trade, prophylaxis), found by the structure layer.
* Engine set: every middlegame position of 110 games (4,805 positions, Stockfish 80k nodes, MultiPV 3):
  * position type: tactic (one forcing move stands out by >= 10 win%, or mate) 354, quiet (top three within 3 win%,
    none forcing) 1,774, mixed 2,677;
  * 5,667 pawn breaks tested: ready (loss <= 3 win%) or premature (loss >= 10), and whether the refutation starts
    with a capture or check;
  * 4,694 moves played: does the opponent have a tactic next move?
* Split by game: 80 % train, 8 % val, 12 % test.
* Annotated moments: 22 positions from the 1960, 1972, 1985 and 2006 World Championship matches whose idea is
  described on the Wikipedia match pages (12 plans: breaks, pawn storms, outposts, a file, the bishop pair, a
  wedge; 10 tactics: blunders, combinations, a sacrifice). Ideas written in our own words, each with its source link,
  every move checked against the game score: `benchmarks/ml/plannet/wc_moments.json` (copied to ml/data/ for the scripts).

## Models

* Network: 5 residual blocks, 64 channels, on the board (side to move's view) plus 94 structural features, four
  heads (plan kinds, tactic vs quiet, premature break, move allows a tactic); 30 minutes on 2 CPUs.
* Gradient boosting on the structural features only (plus 12 simple move features for the move heads).
* Baselines: class priors; the knowledge base's list of plans available in the position.

## Results on the test games

| Question | Measure | Network | Features only (GBM) | Rules / prior |
|---|---|---|---|---|
| Which kind of plan does the player follow next? (25,602 positions) | macro AP / AUC | 0.333 / 0.79 | 0.335 / 0.79 | knowledge base 0.207 / 0.68; prior 0.141 |
| Tactic or quiet position? (219, 16 % tactic) | AP / AUC | 0.56 / 0.84 | 0.52 / 0.80 | prior AP 0.16 |
| Is this pawn break premature? (663, 86 % premature) | AP / AUC | 0.95 / 0.76 | 0.94 / 0.72 | prior AP 0.86 |
| Does the move played give the opponent a tactic? (487, 7 %) | AP / AUC | 0.47 / 0.81 | 0.41 / 0.83 | prior AP 0.07 |

Per plan kind (network AP, base rate): weak-pawn target 0.58 (25 %), prophylaxis 0.47 (23 %), file 0.46 (30 %),
passed pawn 0.33 (7 %), break 0.28 (12 %), attack 0.21 (8 %), outpost 0.17 (7 %), trade 0.16 (1 %).

### Plan against tactic

* 81 % of the premature pawn breaks are refuted by a capture or check: when a plan move fails, it is almost always
  a tactic that ruins it, not a slower positional reason.
* Moves that follow no plan kind give the opponent a tactic on the next move twice as often as plan moves
  (8.6 % of 325 against 4.3 % of 162). With these numbers the difference is suggestive, not significant (Fisher
  p = 0.095).

## The 22 annotated moments

| Test | Rules + engine | Network |
|---|---|---|
| Plan moments: the annotated plan kind found (rules: in the move played; network: in its top three) | 6/12 (5/12 before the lever rule) | 4/12 |
| Plan moments: position is not tactical | 12/12 | 12/12 (p_tactic < 0.5) |
| Tactic moments: position before the move is tactical | 1/10 | 1/10 |
| Blunders: the move gives the opponent a tactic | 3/5 | 2/5 (p >= 0.5) |
| Plan moments wrongly flagged as giving the opponent a tactic | n/a | 3/12 |

The "pawn lever = break" rule was added after the first moment run showed that 20.e4! (1972, game 6) was not
recognised as a break; both runs are reported. The plan labels were recomputed with it before training.

## What this shows

* Plans in real games: the models predict which kind of plan strong players carry out next much better than the
  knowledge base's static list (AP 0.33 against 0.21), so the structural features carry real plan information. The
  board network does not add anything over gradient boosting on those features: it has not found plan knowledge of
  its own beyond what the features describe.
* Plan against tactic: the network separates tactical from quiet positions moderately (AUC 0.84) and slightly better
  than the features alone, so the board patterns help for tactics. It recognises premature breaks (AUC 0.76), and
  the data shows that a premature plan move is almost always punished by a tactic.
* On the hand-picked moments the network is weak: 4 of 12 plan kinds, and it misses most tactics. The 'tactic
  position' label is strict (one forcing move must stand out), so the side that blunders is usually in a quiet
  position; what should be caught is the move that hands over a tactic, and that head found 2 of 5 blunders with
  3 false alarms on 12 plan moves.

## Limits

* 110 engine-labelled games is small (219 tactic/quiet test positions); the tactic heads would improve with more
  engine time.
* Plan labels come from the structure layer's matcher, so the models learn to predict what that matcher sees in
  the games, not an independent human annotation. The 22 Wikipedia moments are the independent check, and they are
  few.
* "Planless" means no plan kind was matched; some purposeful moves (king moves, regrouping) are counted as planless.
