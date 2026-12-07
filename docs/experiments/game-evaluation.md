# Phase 7: full-game evaluation against human annotations

## Question

Do the automatic move notes (`research/scripts/review_game.py`, understanding pipeline v4) explain a game the way a
strong human annotator does, without false statements?

## Data

* The user's training game (alvieupnext – Netognos, 2026-12-06, 95 plies) and the user's own annotations: 19 key
  points (`benchmarks/games/netognos_2026-12-06_notes.json`). This is the only game with human annotations available
  to the project; annotated master games in books are copyrighted and were not used.
* Nepomniachtchi – Ding, World Championship 2023 game 1 (98 plies), without annotations: used for timing and as a
  sanity check that the pipeline runs on a different kind of game.

## Method

Notes were generated in *deep* mode (explanation steps on every non-forced move) with the GM opening book. A separate
grader agent (no access to the code or the developer's notes) compared every reference point with the system's
note (match / partial / miss), listed every wrong or misleading statement (checked with python-chess, no engine) and
counted noise. After the first round, the developer fixed the failure types the grader found (not the individual
moves) and a **new** grader instance graded the refined output.

## Results

| | Round 1 (v4) | Round 2 (v4b, after fixes) |
|---|---|---|
| reference points matched | 1 / 19 | **3 / 19** (9.O-O, 27.Kg2, 47.Qb3+ missed Qa6#) |
| partial | 9 | 7 |
| missed | 9 | 9 |
| wrong or misleading statements | 17 | **8** |
| noise notes (true but useless) | 18 of 54 | 21 of 48 |

Fixes between the rounds (each addresses a failure *type*): a recapture that wins material is not "a recapture that
restores the material"; no "threat" after a capture (the opponent recaptures first) and "mate" only when the line ends
in mate; the move-order test is skipped when the moved piece was attacked (a retreat is not preparation) and is
phrased as "makes X possible later"; "why not X?" is shown only with a single clear outcome (one piece instead of
another, or X loses ≥ 2 points); pins along a pawn's own file and deflections without a capture/check follow-up are no
longer reported; missed mate-in-one is flagged.

After round 2, two more failure types were fixed without a third grading round: the whole capture sequence on a square
is counted (11...Nxd4 wins a pawn), and the 37.Rxc6 sentence had its subject reversed.

## What it gets right

The concrete, verifiable ideas: the pinned f3 knight that only defends d4 on paper (8.c4, 9.O-O), Kg2 so that
...Rxa1 is no longer check (27.Kg2), Rb1 before Nd7, the king walks Kd2/Kc2 before the queen checks, the missed
47.Qa6#, and for 37.Rxc6 the comparison with promoting at once (queen instead of rook).

## What it does not do

* **Plans and quiet moves are missed**: 5...Bd6 (trade offer), 6.Bg3 (tempo), 7.Bd3 (ignores the pin), 12.c5
  (queenside majority), 15...a5 (lever), 20...Ne8 / 21.Rb6 (the ...Nd6 plan and its prevention), 32...Na6 (practical
  defence). These are exactly the strategic moments a coach is needed for. The earlier teaching layers (v2/v3) had some
  of them, but often with wrong reasons; v4 prefers silence.
* **Engine verdicts instead of ideas**: "wins N points", "if the opponent ignored it …". Some counts are horizon
  artifacts (a line that stops one move before a recapture: 14...Nd7, 28...d2).
* **Noise**: about 40% of notes are true but useless (theory tags, recapture labels, "only legal move").

## Conclusion

On one annotated game the system reproduces 3 of 19 human points fully and 7 partly, with 8 wrong statements in 48
notes after one round of fixes. It is reliable for concrete tactical facts and move-order points, and not yet useful for
strategic commentary. Speed is no longer the obstacle (≈ 1 minute fast mode, 2.5–5 minutes deep mode, against 15–40
minutes before). The bottleneck is the explanation of plans.

## Limitations

One annotated game, one annotator; the graders are separate instances of the same model family (independent in
information, not in training); the fixes after round 1 were informed by round-1 grading of the same game, so round 2 is
not an unbiased estimate (a second annotated game is needed). Nepo–Ding has no annotations.
