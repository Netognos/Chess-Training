# Contextual piece values: what a piece, a pair or a trade is worth in this position

Code: `research/lab/piece_values.py`. Tests: `research/lab/scripts/piece_value_tests.py`, `research/lab/tests/test_plan_play.py`.
Results: `benchmarks/piece_values/`.

## The question

Nominal values (3/3/5/9) treat a bad bishop like a good one, ignore that a queen and bishop aimed at the same king
are worth more together, and say nothing about who wants a trade. The engine can measure all of this by taking
pieces off the board, but only on the right scale.

## Finding 1: the scale (audit of what was built)

Three versions were tried on the same seven test positions.

| Version | Scale | Result | Why |
|---|---|---|---|
| v1 | printed centipawns | 2 of 11 checks | Since Stockfish 15.1 printed cp = 100 * v / a(m), scaled to winning chances with a material-dependent a(m). One piece off a level board moves the score 4-9 "pawns"; two pieces do not double it. Every pair showed a false "negative synergy" of about 3 pawns. |
| v2 | expected score (WDL) | 5 of 11 | Saturates: once a side is clearly winning every piece reads 0 or 100. |
| v3 | internal units v = cp * a(m) / 100, in internal pawns (v / 208) | 8 of 11 | Close to additive in material. Model constants checked against the engine's own WDL output (predicted W/L within a few per mille). |

The bridge's `remove_piece` tool used v1-style win% differences and had the same saturation problem in decided
positions ("does not matter much" for every piece of the losing side). It now uses the v3 scale.

## Method (v3)

* value(A) = V(now) - V(without A), owner's view.
* synergy(A, B) = value(A | control C gone) - value(A | B gone), C = another piece of B's side with B's nominal
  value. Both terms start from boards with the same material, so the scale effect cancels.
* trade(a, b) = V(without a and b) - V(now), plus the change in expected score.
* Values are also shown on the usual scale (divided by the position's internal pawns per nominal point).
* Every number at 600k and 1.8M nodes; colour-flipped positions give the noise level: 0.3-0.8 internal pawns.
  Text is only produced for differences of at least 1.0.
* Tactic flag: when the engine's line starts with a capture or check, values describe what the tactic depends on,
  not lasting worth, and no trade is recommended.

## Results (600k / 1.8M nodes)

| Case | Chess expectation | Engine | Verdict |
|---|---|---|---|
| Bad bishop d7 vs knight d4 | knight worth more | 9.0 vs 15.6 internal (2.9 vs 5.0 scaled) | agrees |
| Good bishop d3 vs bad bishop c1 (same side) | d3 worth more | 7.97 vs 7.42 | agrees, but marked unstable and inside the noise |
| Bishop pair b2+d3 (control knight d2) | positive synergy | -0.27 both ways | not detected: smaller than the noise |
| Queen c2 + bishop d3 battery (control bishop c1) | positive synergy | +1.16 | agrees |
| Lone defender Nf6 vs Nc6 | f6 worth more | 5.47 vs 5.98 | disagrees: White can take on f6 at once, so its current value is lower |
| Trade Bg5xNf6 vs Bg5xNc6 for White | f6 trade better | -0.93 vs -3.73 | agrees |
| A clean pawn up: equal trades | help the side ahead | 7 of 13 positive | weak agreement |
| Open board B vs N trade for Black | small gain for Black | +0.27 | agrees, inside the noise |

Game positions (`benchmarks/piece_values/game_positions.json`):

* Netognos vs SFJ1987, before 20.Ne5: Black's bad c8 bishop is the piece Black most wants to trade for White's f3
  knight (+1.2 on the usual scale, +46 points of expected score), the knight about to land on e5. The active f8
  rook is worth 5.6 against 4.9 for the a8 rook.
* alvieupnext - Netognos, before 12.c5: flagged as tactical (Black is winning material), so no trade advice.

## What this means

* The method separates large effects reliably (a bad piece against a good one, a battery, which trade a side
  wants). Effects around half a pawn, like the bishop pair, are inside the search noise at these node counts.
* "Value" here is always "value in this position now", including tactics. That is why a piece that can be taken
  next move is worth less than its twin.
* Cost: a position with 12 pieces needs about 80 searches per node count, 1-3 minutes on two CPUs.
