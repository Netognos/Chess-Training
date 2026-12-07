# Explanation rules (v2, 7 Dec 2026)

Every check is a board rule or an engine measurement. Thresholds are starting values, calibrated on self-play data, and must be re-tuned on Lichess games and expert reviews.
"cp" means Stockfish centipawns (normalised winning chances, not material).

## 1. Route: what kind of move is this?

| Route | Variables | Rule |
|---|---|---|
| Mate | best line's mate score | the engine announces mate for us |
| Necessity (only move) | gap = eval(best) − eval(2nd best) | gap ≥ 100 cp, or we are in check |
| Plan (choice) | everything else | several moves within 50 cp (120 cp if \|eval\| ≥ 300: the game is decided either way) |
| Won / lost | \|eval\| ≥ 300 | "how to convert" or "how to resist and set problems" |

## 2. Necessity: explanation by elimination

| Check | Variables | Rule |
|---|---|---|
| Problem | our piece P, enemy attackers | P is attacked by a cheaper piece, or attacked and undefended |
| Idea families | each legal move | move P / capture the attacker / in-between check / defend P (more defenders after the move) / counter-threat (attacks an enemy piece worth ≥ P that is undefended or attacked by a cheaper piece) / other |
| Family fails | best move of the family | ≥ 150 cp behind the best, shown with its engine line |
| Dropped on the spot | moves in the best family | ≥ 150 cp behind |
| Real choice | best family | best move vs runner-up, always explained |
| Square value | piece P on each destination | worth = eval(with P) − eval(without P) after the move: < 100 cp lost there anyway, < 300 cp half lost / out of play, otherwise keeps its value |
| Destination facts | the square after the move | defended (how often), squares seen, what it guards, on the edge |

## 3. Motifs in a line (first 6–8 moves)

| Motif | Rule |
|---|---|
| Double attack (opponent) | after the move, the piece attacks ≥ 2 of our pieces that are undefended or worth more than it |
| Tempo (opponent) | an attacked piece of ours must move next move, or we spend the next move defending it |
| Rook/queen activation | heavy piece lands on a file without own pawns (open / half-open) |
| Sent to the edge | our knight/bishop moves to the a- or h-file |
| Skewer / x-ray | a slider hits our piece with our king or a more valuable piece behind it on the same line |
| King's file | an enemy rook/queen lands on the file of our king |
| Captures | judged on the **net** material at the end of the line, never per capture |
| Our themes | attack with tempo, pawn advance that chases a piece, pawn capture that opens a file for our rook/queen, heavy piece to an open line, rook lift (3rd rank), check, freeing a piece (≤ 2 squares → +3 or more) |
| Shared idea | a theme in ≥ 2 of the close candidate lines |

## 4. Piece values

| Value | How | Notes |
|---|---|---|
| Static | NNUE's own per-piece value (`eval`, no search) | what the piece is worth without looking ahead |
| Engine (dynamic) | eval(with) − eval(without), searched | value to its own side |
| Opponent-first | same, with the other side to move (root likewise) | the tempo check |
| Robust | the smaller of the two if they agree in sign, else 0 | used everywhere |
| Tempo artefact | opponent-first value < 50% of the engine value and ≥ 100 cp smaller | a one-move threat (f4 in position 2), not real value |
| Typical | median engine value of that piece type for the material left (≤10 / 11–20 / 21–30 / 31–40 / 41+), from undecided positions (\|eval\| < 300) | replaces 1/3/3/5/9 |
| × typical | robust / typical | strongest piece (max), weakest piece (min), pawns with an idea (≥ 1.5×) |
| Boxed in | ≤ 2 squares to move to | |
| In our own way | robust value < −50 cp | |
| Decides the game | \|value\| ≥ 3000 cp (mate swing) | no multiple shown |
| Static vs engine | largest \|engine − static\| among non-pawns | "engine counts on it" / "worth less than it looks" |

## 5. Plan pieces ("reverse psychology")

| Check | Rule |
|---|---|
| Blocker | the piece is the first thing an own rook/bishop/queen ray hits, and behind it lies the enemy king zone, an enemy piece, or a file for a sideways rook |
| Vacancy move | with the piece removed and its side to move, the best move passes through or lands on its square |
| First mover | the first non-king, non-pawn piece its side moves in the plan line |
| Reported | ≥ 2 of these, or first mover; shown "whatever its value says" |

## 6. Initiative

| Check | Variables | Rule |
|---|---|---|
| Opponent's plan | eval and line if we pass (null move) | themes: develops a piece, rook/queen on our king's file, check, skewer |
| Pass cost | eval(best) − eval(pass) | compared with the normal cost of passing: endgame 69, middlegame 107, opening 117 cp (median, self-play) |
| Defending | excess = pass cost − normal | excess ≥ 0.75 × max(75, 2 × MAD of the phase), or (a king-directed theme and excess ≥ 50) |
| King in the centre | our king on the d/e/f file of its back rank | "king safety is the issue"; noted when the best move castles |
| Trade-down | remove every piece, evaluate the pawn ending with each side to move | pawn down and ending ≤ −200 → "avoid trades"; pawn up and ≥ +200 → "trades help us" |
| Tempo sensitivity (research) | opponent-first vs engine value, per side | pieces that gain a lot from one extra move = that side has the initiative |

## 7. Why is MY move worse? (`why_not`)

| Check | Variables | Rule |
|---|---|---|
| Cost | eval(best) − eval(my move) | shown with the engine's reply line |
| Hanging | the opponent's first reply is a capture | "already attacked and not dealt with" vs "left undefended" |
| Missed chance | material after the best line's first 4 moves | > 0: "the best move wins material" |
| Threat share | (eval(mine) − eval(pass)) / (eval(best) − eval(pass)) | ≥ 80% solves it · ≥ 30% partly · ≥ 0% close to passing · < 0% worse than passing |
| Opponent's plan still works | motifs on the reply line | as in sections 3 and 6 |
| Net material | material at the end of the reply line | |
| Liquidation | ≥ 2 captures and net 0 | + pawn balance: "into a position where we are a pawn down" |
| King | my move leaves the king in the centre, the best move gets it out | |

## 8. Older layers (still available, used as background)

* Engine-verified key pieces for best vs 2nd (piece removal; reported if the effect ≥ max(30, 50% of the gap); no reason if the gap < 30 cp or flips).
* Quiet endpoint of a line (no capture, no check, next move no capture).
* Tags: tactical (|search − static| ≥ 150 cp), sacrifice (−2 material within 3 moves while staying within 50 cp of best), wins material (+2 at the quiet end).
* Concept probes on NNUE activations (space, mobility, king pressure, passed pawns; R² on unseen games), as descriptive background only.

## 9. Added during the autonomous experiments (7 Dec, afternoon)

| Check | Rule | Evidence |
|---|---|---|
| Settled line | an engine line is extended (searching on from its end) until no capture just happened, no check, and the next engine move is not a capture | truncated lines made "wins material" claims wrong in 53% of cases |
| Hanging piece | the opponent's first reply is a capture **and** we are ≥ 1 pawn down at the end of the settled line; otherwise "it is an exchange, the problem is elsewhere" | 12/12 claims confirmed by a 2M-node search (was 47%) |
| Missed chance | the best move's settled line gains ≥ 1 pawn **and** we make the first capture | 11/12 confirmed (one failure: the shallow search assumed a bad reply) |
| Wall value (Fairy-Stockfish) | piece replaced by a wall square (`*`): nothing can enter, pass or capture it, and it attacks nothing | FSF and SF17 removal values agree at rank correlation 0.91 |
| Empty-square worth | wall value − removal value: ≤ −100 = **shield** (the empty square would help the opponent), ≥ +100 = **in its own side's way** | 17% of removal values are off by ≥ 1 pawn because of the square; the "weakest piece" changes in 30% of cases |
| Weakest piece | by its wall value per nominal value | replaces the removal-based verdict when FSF is available |
| Balance sheet | per-side sums (nominal, static, stm, opponent-first, robust, corrected) | sums of dynamic values follow the eval poorly (r 0.33) vs nominal material (r 0.84): use them to compare pieces, not to evaluate |
| Pending tactic | \|eval(us to move) − eval(opponent to move)\| > 250 cp → skip all opponent-first values | |
| Equal trades | remove one equal-value pair (B/N–B/N, R–R, Q–Q): Δ ≥ +50 we want it, ≤ −50 the opponent wants it | |
| Relocation | a piece's best move (only it moves): value now vs on the new square, both with the opponent to move | |
| Game review | every move that loses ≥ 100 cp (positions within ±8) gets `why_not` | `scripts/game_review.py` |
| Notation | "..." only for Black's moves; when we are Black, the opponent's moves have no "..." | |

## 10. Three readings per unit (from the review of position 2, g2 pawn)

| Reading | How | Label |
|---|---|---|
| Own worth | wall value (Fairy-Stockfish) | |
| Standing still | empty-square worth | ≤ −100 **cover**, ≥ +100 **in its own side's way** |
| Moving | its best move (only this unit may move), compared with passing and with the best move | within 100 cp of the best and ≥ −30 vs passing: **lever** (a real idea); ≤ −100 vs passing: **must stay** |

Examples: P2 g2 = cover + lever (g4 Qh7, Qa4 Kd7, Nf7); P3 b2 = cover + must stay (b3? ...Qxa1+, −3.9 vs passing); P2 f4 = in its own way + cannot move (the idea behind it is Rxf5).
Caveat: in won positions the "vs best" gap depends on depth (g4 was 0.8 behind at depth ~22, best at depth 28), so a lever is reported as an idea, not as the best move.
