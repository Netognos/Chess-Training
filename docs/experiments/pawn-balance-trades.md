# Pawn balance: weaknesses, passed pawns and who wants which trade

Code: `structures.pawn_profile`, `pawn_balance`, `describe_balance`; engine check `plan_play.check_trade_ideas`.
Test: `research/lab/scripts/pawn_balance_tests.py`, results in `benchmarks/plans/`.

## What is compared, side by side

Pawn islands; isolated, doubled, doubled isolated, backward and hanging pawns; passed pawns (protected, outside,
connected, the blockade square); majorities with the candidate pawn. An isolated passed pawn is treated as a passed
pawn (blockade it), not as a target.

## Rules that turn the balance into plans and trade wishes (both sides)

| Feature | Owner | Opponent |
|---|---|---|
| Doubled isolated pawns | stay active, use the half-open files beside them, avoid the queen trade | fix, blockade, attack; wants the queens off |
| Isolated / backward pawn | (see named structures, e.g. IQP) | fix it, pile up, use the square in front as an outpost |
| Protected or outside passed pawn | push with a rook behind; wants minor pieces and queens off | blockade on the stop square with a knight; keep the blockader |
| Majority | advance it, candidate pawn first | lever against it, blockade the candidate |
| Hanging pawns | keep them side by side, keep pieces | pressure them, force one forward, blockade |
| Better structure overall (score difference >= 1) | wants simplification | wants pieces and activity |
| Exposed king (left the back ranks, stuck in an open centre, or 2+ shelter holes), queens on | wants the queens off | keeps the queen |

When two rules give the same side opposite wishes, both are reported and the engine decides.

## Do the rules agree with the engine?

Six middlegame positions, each also colour-reversed (12 boards, 34 trade wishes). The engine gain is the change in
Stockfish's internal evaluation from taking the two pieces off (see `piece-values.md`); within +-0.5 internal pawns
it is called unclear (search noise).

| Run | Agrees | Disagrees | Unclear |
|---|---|---|---|
| First run | 10 | 10 | 10 |
| After fixing two faulty test positions and adding the king-exposure rule | 16 | 4 | 14 |

The first run's disagreements came from my test positions: a hanging e5 pawn and an undefended queen facing the
other queen on an open file (the "queen trade" then just removed a winning capture). Those are tactics, not
structure; positions are now checked for that and tactical cases are marked.

The four remaining disagreements are one real conflict, in both colours, from Netognos vs SFJ1987 before 20.Ne5:
the structure rule says Black wants the queens off (White has doubled isolated d-pawns), but White's king is on e3
and Black's queen is the attacker. The king-exposure rule wins; the engine agrees with it (the trade gains White
about 0.6). In the game Black did trade queens on move 22.

The unclear cases are the outside passed pawn and the hanging pawns: their trade effects are smaller than the
search noise at 300k/900k nodes.

## Limits

* Six positions are a small test. The rules are general strategy; they are hypotheses the engine checks.
* Effects below half an internal pawn are not resolved at these node counts.
