# Re-evaluation of the old review positions (P1–P6), v4 → v5

Positions: `research/review_archive/Explanation_review_sheet_v3.md`. Tool: `research/lab/scripts/explain_position.py --fen ...`
(1M nodes). Regression tests: `research/lab/tests/test_review_positions.py` (marked `slow`).

## What v4 got wrong

| Position | Point a reviewer expects | v3 (old) | v4 | v5 |
|---|---|---|---|---|
| P1 Bd4 | the bishop on e5 is attacked by f6; the real alternative Bc7 fails to ...Rc6 (double attack c3/c7) | yes (with piece values) | **no**: compared with Bxg6+ instead | **yes**, without values |
| P2 Qa4 | won position, several equal moves → explain the plan; the knight on h8 is boxed in | yes (with values) | **no**: only the pin/threat on c6 | **yes**: equal moves, boxed knight, exit Nf7, recurring cxd5 |
| P3 O-O-O | White is defending: the opponent has the initiative | yes | **no** | **yes** ("no direct threat, but ... this move is about defending") |
| P4 Qf8 | stops Rxg8# | yes | yes (via the threat only) | yes, stated first |
| P5 hxg4 | alternatives fail concretely | partly | no | partly: "why not d5? Nf3 attacks the queen on h4 and the pawn on e5 at once" |
| P6 (lost ending) | every king move loses; resist | yes | nothing | yes ("forced mate against it ... resist as long as possible") |

## Causes found and fixed

1. **No problem step.** v4 only looked at threats *after* the move. v5 adds the pass test *before* the move.
2. **Wrong alternatives.** The contrast step only tried checks, captures and promotions. v5 adds the engine's
   runner-ups and the other squares of the attacked unit.
3. **No plan step.** v5 adds it when several moves are equally good (Lichess win% window of 3%).
4. **Detector bug (`ray_beyond`).** "Behind" squares were also taken on the attacker's own side. A rook on c6 hitting
   c7 then "saw" c3 behind it, which produced false skewers and pins. Fixed. On the dev puzzle set, motif precision
   went from 0.55 to 0.59 (strict score unchanged at 0.61). `test2` was not re-run, to keep it for a fresh check.
5. **Point values in the text.** Every material statement is now in pieces ("gives a bishop for a pawn"), with
   like-for-like trades cancelled.

## Known gaps

* "The position gets clearly worse" is still used when no tactic or material explains an alternative (P3 a5, P5 Qe7).
* The plan step names recurring moves, not yet the idea behind them (open file, pawn break).
* In the opening the plan step is noisy; it is skipped in book positions only.
