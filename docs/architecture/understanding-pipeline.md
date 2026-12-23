# Understanding pipeline (v5)

Design decided after the user's review of the v2/v3 game notes (experiment E10): *features are not reasons;
an idea is the difference between two lines.* Implemented in `research/lab/understand.py`.

## Order of checks per move

| Step | What | Proves | Cost |
|---|---|---|---|
| 0 Source | Opening book (Lichess openings list) in the opening; tablebase for ≤ 7 pieces where available; engine otherwise | whether a move is theory | none |
| 1 Triage | only legal move, plain recapture that restores material, single way out of check | there is nothing to explain → one line, stop | none |
| 1b The problem on the board (v5) | pass test **before** the move: what would the opponent play if the mover did nothing? Names the attacked unit and what would be lost (like-for-like trades cancel, no point values); confirmed by the engine (passing must cost ≥ 80 cp per pawn lost). Without a material threat but with a pass cost ≥ 150 cp while not clearly better: "the opponent has the initiative, this move is about defending". Skipped when the move simply takes a piece | "the bishop on e5 is attacked by the pawn on f6; Bd4 deals with that" | 2–3 searches |
| 2 What the move wants | pass test: the mover moves again (null move for the opponent) — what would it play and what would that win | the threat created | 2 searches |
| 3 Line motifs | concept detectors on the settled engine line (`lab/concepts.py`) | named tactics with evidence squares | 1–3 searches |
| 4a Real alternatives (v5) | the engine's runner-ups (MultiPV 5) and the other squares of the attacked unit; each one answered with the opponent's idea: a named tactic, a double attack by the first reply, "the attacked unit is still attacked", or the material outcome | "why not Bc7? ...Rc6 attacks the pawn on c3 and the bishop on c7 at once" | 2 per alternative |
| 4b Plan (v5) | when there is no problem and ≥ 3 moves are within 3% win chance of the best (Lichess win%) or share the same mate sign: the equal moves, a boxed-in unit (≤ 2 safe squares, not on its starting square) and how the engine lines free it, and moves that recur in several lines. Not in book positions | "the position is won: Qa4, Rf3, Re1, Qe2, Qf3 are about equally good; the knight on h8 is boxed in and gets out with Nf7" | 0 (uses 4a's MultiPV) |
| 4c Contrast | natural alternatives (direct promotion, obvious captures, checks) played out to a settled end; compare final material by piece type | "promoting at once ends with a rook; the sacrifice first ends with a queen" | 2 per alternative |
| 5 Move order | the mover's next game moves replayed as if this move had not been played | "without Kg2, axb7 fails to ...Rxa1+" | 2 per tested move |
| 6 Opponent's task | MultiPV after the move: replies within 60 cp of the best; plain recaptures and check evasions excluded | "only one good reply" (a practical trap) | 1 search |
| 7 Mistakes | refutation (settled), attackers vs defenders on the first captured square with pinned defenders counted as paper defenders, the better move and where it leads | why the move fails | 3–4 searches |
| 8 Text | sentences generated only from the facts of steps 0–7, in the order problem → plan → alternatives → threat → motifs; no point values anywhere | — | none |

Regression yardstick (v5): `research/lab/tests/test_review_positions.py` checks the points a human reviewer expects on the
old review positions (P1–P4); see `docs/experiments/review-positions.md`.

In fast mode only **critical** moves (inaccuracy or worse, big swings, only moves, missed mate in one) run steps 2–7;
`--deep` runs them on every non-forced move. Critical-move selection inherits the instability of move labels near the
thresholds (41% agreement with a 3M-node reference at the default). Timing: about 1 minute (fast) and 2.5–5 minutes
(deep) per game, against about 16–27 minutes for the old research scripts (measured on 23–33 plies, extrapolated).

## Hidden step: key pieces

The piece-value research (E04, E08) is kept as a *search guide*: a piece worth much more or less than usual is a
candidate for alternatives to test. Values are never printed (the user found them confusing).

## Grounding rule

Every move, square and number in the text must appear in the `facts` record of that move. The rule-based
`render()` satisfies this by construction — but a traceable statement can still be false (the audit found material
counts from lines that stopped one move too early, and misleading null-move claims). Post-audit safeguards: lines are
settled until no loose piece can be taken; a material claim must agree with the engine score difference; the threat
test is skipped when the same move was already possible; the move-order test needs a forcing move or a material loss.
