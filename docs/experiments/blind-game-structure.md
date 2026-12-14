# Blind game analysis: with and without the pawn-structure layer

Game: alvieupnext - Netognos, 2026-12-06. A writer agent saw only the PGN and the fact file (never the player's
notes); a separate grader compared the result with the notes, point by point.

| Run | Facts | Grader's points | FULL | PARTIAL | NONE | FULL or PARTIAL |
|---|---|---|---|---|---|---|
| v5 | engine + pass test + purpose + relations | 21 | 1 | 14 | 6 | 71% |
| v6 | v5 + pawn-structure layer | 34 | 10 | 10 | 14 | 59% |

**The two rows are not directly comparable.** The graders split the same notes into 21 and 34 points, and each row
is one writer run and one grader run, so writer and grader variance are mixed in. Most of the new FULL points are
tactical (9.O-O drops d4, 28...Rxb7 axb7, 36.Rc8/37.Rxc6), and the v5 facts already held those.

What the structure layer was meant to add, and what happened:

* 13.gxf3: the doubled f-pawns are now reported (they were missing before a recapture fix). Graded NONE: the notes
  read gxf3 differently.
* 12.c5 majority plan: still NONE. The majority rule only fires once the position is simplified (queens off or at most
  40 points of pieces), so a queenside majority with queens on is not flagged. Changing that rule only for this game
  would be tuning to the test.
* 31.Rb1 behind the b7 passer: not matched in v6; fixed after the run (rook behind a passed pawn), not re-graded.
* Plans for pieces that no longer exist (file plans without rooks, outposts without knights): fixed after the run.
* No named structure occurs in this game, so only the generic rules apply.

Conclusion: the layer works and is tested, but this game does not show a measurable gain in matching the player's
reasons. The misses are mostly not structural (pins and move-order ideas such as 3...Bg4 before ...e6, 7.Bd3 allowing
...dxc4 with tempo, 21.Rb6 stopping ...Nd6). A fair test needs several annotated games and a fixed point list graded
the same way for both versions.

Files: `benchmarks/games/blind/`.
