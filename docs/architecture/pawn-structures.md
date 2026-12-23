# Pawn structures and plans

Pawn structure changes slowly, so it decides which plans make sense. This layer names the structure, attaches each
side's standard plans and checks a move against them. It does not use the engine: the engine decides whether a move
is good, the structure layer says which plan it belongs to.

## Pieces

| Part | File | What it does |
|---|---|---|
| Knowledge | `knowledge/structures/structures.yaml` | 35 named middlegame structures with pattern, key pawn breaks, plans per side, sources; precedence rules; 12 generic rules |
| Detector | `research/cu/structures.py` | `named_structures`, generic features, `analyse` (plans per colour), `move_vs_plans`, `describe`, `explain_move` |
| Explanations | `research/lab/understand.py` | `facts["structure"]`; `render` says which plan a good move serves, or that a bad move fits the plan but fails concretely |
| Bridge | `research/lab/bridge.py` | tools `structure` (plans in this position) and `plan_fit` (one move against the plans) |
| Game facts | `research/lab/scripts/game_facts.py`, `add_structure.py` | `structure` field per ply; `add_structure.py` adds it to an existing facts file without the engine |
| Plan check | `research/lab/plan_play.py` | middlegame only: static profile + each plan's status checked by the engine (ready / playable / premature with refutation / not yet with reason), for both sides |
| Piece values | `research/lab/piece_values.py` | contextual values, synergy, trades; see `docs/experiments/piece-values.md` |
| Tests | `research/tests/test_structures.py`, `test_plan_play.py` | every structure (35) on real positions and mirrored, generic rules, move matching, plan check, scale model |

## Named structures (35, middlegame)

Family d4/...d5: Carlsbad, IQP, hanging pawns, Caro-Kann centre, Slav formation, Slav/Semi-Slav triangle, QGD
tension, Colle/London triangle, Stonewall, symmetric centre with an open e-file, symmetric centre with an open
c-file, Panov/c4-c5 queenside majority, Grünfeld centre.
Sicilian family: Scheveningen, Boleslavsky hole (...d6/...e5), Dragon, Maroczy bind, hedgehog, 3-3 against 4-2,
closed Sicilian, Botvinnik system.
Benoni family: Modern Benoni, Czech Benoni, Benko.
King's Indian family: King's Indian chain, open King's Indian (...exd4), exchange centre (e4 vs e5), Philidor
strongpoint, Closed Ruy Lopez centre, Leningrad Dutch.
French family: advance chain, chain with the c-file open, ...f6 exf6 (backward e6), Winawer doubled c-pawns.
Other: Sämisch doubled c-pawns.

Names and the grouping follow Flores Rios (2015, 28 structures), Soltis (1976) and the formations listed on
Wikipedia's "Pawn structure" page; all plan text is our own. Each structure lists its key pawn breaks with the
square the pawn goes to and the preparatory squares. Overlaps are resolved by precedence (`suppresses`), colour-
aware where needed (the Semi-Slav triangle reversed is named the Colle).

Check against the Lichess opening list (1,794 lines of 10+ plies): French chain 68/70 in the French, Benoni 36/36,
Dragon 44/46 and Scheveningen 60/60 in the Sicilian, Winawer 28/28 in the French, Sämisch 12/12 in the Nimzo,
Grünfeld 20/23 in the Grünfeld, King's Indian chain 19/21. Structures that form later than an opening line (hedgehog,
Panov, Czech Benoni) are rare there by nature; each is tested on a real move sequence.

## Plans checked by the engine (plan_play.py)

Opening and endgame are excluded (`phase()`): the book and the tablebases cover them. In the middlegame each plan
of the side to move is tried: a move that carries it out is ready (as good as the best move), playable (costs up to
6 points of winning chance), premature (with the refutation line), or not yet (reason: square occupied, pawn missing,
pawn pinned, path blocked; for outposts the knight route). The opponent's plans are checked with a null move, so a
ready opponent break shows that prevention belongs to the plan. Examples (`benchmarks/plans/`): King's Indian chain,
c4-c5 premature (...Nxc5); IQP, d4-d5 premature, Re1 ready; Netognos vs SFJ1987 move 20, Ne5 outpost ready for White,
...c5 break ready for Black, d4-d5 impossible because d4 is pinned.

## Generic rules (no name needed)

Computed from the pawns: isolated, backward (only on a half-open file), doubled pawns; passed and protected passed
pawns with the blockade square; majorities per half-board with the candidate pawn (only once the position is
simplified: queens off or at most 40 points of pieces); locked chains with head, base and the wing they point to
(supporting pawns on the first three ranks are not the base); open and half-open files; outposts (ranks 4-6, never
attackable by an enemy pawn, supported by an own pawn); king-shelter holes; pawn levers available now.

## Moves against plans

`move_vs_plans(board, move)` returns:

* `serves`: plan items the move serves, with the reason (plays/prepares the break, advances the majority, puts a
  piece on the outpost, brings a heavy piece to the file, attacks or wins a weak pawn, trades a piece, ...).
* `prevents_levers`: the opponent's pawn levers that are no longer available.
* `changes`: new doubled/isolated/backward pawns, new passed pawns, weakened king shelter, newly opened files, a new
  named structure.

Guards against false positives (each has a test): a recapture is not "winning a weak pawn"; a capture that can
still be recaptured reports no structure change until the recapture; a queen or king is not an outpost piece;
castling does not "weaken the shelter"; doubled pawns are reported per file, not per square.

## Checks

* All 13 structures found in the Lichess opening list (2,409 lines of 8+ plies) land in the expected openings:
  French chain 80/84 in the French, Benoni 36/36 in the Benoni, Scheveningen 60/60 and Boleslavsky 21/23 in the
  Sicilian, King's Indian chain 19/22 in the King's Indian, Carlsbad 27/37 in the QGD, Stonewall 8/12 in the Dutch.
  The hedgehog is found once because opening lines end before it forms.
* Blind game test: see `docs/experiments/blind-game-structure.md`.

## Limits

* Plans are general knowledge attached by rule. Whether a plan works in a given position is the engine's call.
* Majorities are ignored in the early middlegame to avoid noise; a queenside majority push with queens on is not
  flagged as a plan unless a named structure lists it.
* Piece-placement plans (which piece belongs where) are only covered through outposts and files.
