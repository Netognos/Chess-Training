# Explanation review sheet v2 (router + elimination + shared plan + piece values)

## Position 1 (White to move)

FEN: `6r1/4bk2/r3ppp1/1p2B2p/1P3P1P/p1PB2P1/P4K2/4R3 w - - 2 42`

Board: https://lichess.org/analysis/standard/6r1/4bk2/r3ppp1/1p2B2p/1P3P1P/p1PB2P1/P4K2/4R3_w_-_-_2_42

**Route:** necessity

**New explanation:**

```
Bd4 (eval -146). Line: 42. Bd4 Rb8 43. Rd1 Rd6 44. Ke2 Rd7 45. Rb1 Bd6.
ONLY MOVE: every alternative is at least 282 cp worse - played so as not to lose.
Problem: our bishop on e5 is attacked by the pawn on f6.
Ideas:
  - move the attacked piece: best Bd4 -> best idea
  - ignore it (other move): best c4 -> fails (275 cp worse, material -2; line 42. c4 fxe5 43. fxe5 bxc4 44. Bxc4 Ra7)
  - in-between move (counter-threat): best Bxb5 -> fails (299 cp worse, material -1; line 42. Bxb5 Rb6 43. Ba4 fxe5 44. fxe5 Kg7)
  - in-between move (check): best Bxg6+ -> fails (408 cp worse, material -3; line 42. Bxg6+ Rxg6 43. Bc7 Rc6 44. f5 exf5)
Dropped inside the best idea: Bxf6 (324 cp worse, material -1), Bd6 (352 cp worse, material -2), Bb8 (420 cp worse, material -3)
Real choice: Bd4 vs Bc7
Why not Bc7: 283 cp worse, engine line 42. Bc7 Rc6 43. Ba5 Rxc3 44. Rd1
Best vs runner-up: Bd4: protected (1x), sees 6 squares, guards c3. Then: ...Rc6 activates the rook on the half-open c-file. | Bc7: unprotected, sees 6 squares, guards f4. Then: ...Rc6 is a double attack on pawn c3 and bishop c7; ...Rc6 activates the rook on the half-open c-file; ...Rc6 gains a tempo: our bishop has to move again (Ba5); Ba5 sends our bishop to the edge; ...Rxc3 wins our pawn; ...Rxc3 activates the rook on the open c-file; ...Rxc3 gains a tempo: we have to spend Ke2 defending our bishop on d3.
```

<details><summary>Old explanation</summary>

Best move: Bd4 (eval -143 cp for White). Line: 42. Bd4 Rb8. It is 255 cp better than Bc7. The bishop belongs on d4: the best other square (Bc7) is 255 cp worse. Engine check: the move answers its attack on our bishop - the opponent's pawn on f6 (attacked 1x, defended 2x, next to its own king); without it the edge changes by 294 cp. Engine check: the move relies on it - our pawn on c3 (controls d4, the square the move goes to); without it the edge changes by 280 cp. If we did nothing, the opponent would play 42... fxe5 43. fxe5 Kg7 44. Ke2 Ra7 45. Bxb5 Rb8 46. Bc4 (eval would be -471); Bd4 stops this. Background (descriptive, not causal): decreases pressure on our king zone (good for us, measured); decreases king exposure (open lines towards the king) (good for us, measured); decreases pieces defending each other (bad for us, measured). Alternative Bc7 scores -414 cp.

</details>

## Position 2 (White to move)

FEN: `4k2N/4b1p1/1pn1pn1p/2pp1q2/2P2P2/P2PB2P/1P4P1/R2Q1RK1 w - - 3 20`

Board: https://lichess.org/analysis/standard/4k2N/4b1p1/1pn1pn1p/2pp1q2/2P2P2/P2PB2P/1P4P1/R2Q1RK1_w_-_-_3_20

**Route:** plan

**New explanation:**

```
Qa4 (eval +612). Line: 20. Qa4 Kf8 21. Qxc6 Kg8 22. cxd5 Nxd5 23. Qe8+ Bf8.
The position is won; the question is how to convert. 5 moves are about equally good (Qa4, Rf3, Qb3, Qe2, g4): explain the shared idea, not the ranking.
Shared idea (recurs in several engine lines): attack the knight on c6 with tempo [3 lines]; bring the queen to an open line [3 lines]; rook lift via the 3rd rank [3 lines]; attack the pawn on b6 with tempo [2 lines].
In the Qa4 line: attack the knight on c6 with tempo (Qa4); attack the pawn on b6 with tempo (Qxc6); open the c-file for the queen on c6 (cxd5); bring the queen to an open line (Qe8+); check (Qe8+).
Strongest piece: queen d1 (1025 cp vs typical 700 = 1.46x).
Pawns worth far more than normal (an idea is attached to them): pawn g2 (199 cp vs typical 128 = 1.55x).
Weakest piece: bishop e3 (171 cp vs typical 491 = 0.35x) - improving it makes sense.
Boxed in (<= 2 squares): knight h8 (200 cp vs typical 445 = 0.45x).
Pieces/pawns in our own way (we'd be better without them): pawn f4 (-174 cp vs typical 128 = -1.36x).
After the best move and the reply, our pieces' values change most: knight h8 -141 cp, bishop e3 -137 cp, pawn h3 -92 cp.
```

<details><summary>Old explanation</summary>

Best move: Rf3 (eval +594 cp for White). Line: 20. Rf3 Kf8 21. Qa4 Na5 22. b4 Nb7 23. Rg3 d4. At the verification depth Rf3 and Qa4 swap places (-30 cp): the engine has no stable preference, so no reason is given. Background (descriptive, not causal): increases king exposure (open lines towards the king) (bad for us, measured); increases control of the opponent's half (good for us, measured); increases rook mobility (good for us, measured). Alternative Qa4 scores +575 cp.

</details>

## Position 3 (White to move)

FEN: `2kr1b1r/1p3pp1/p1n5/5p1p/P1Nq4/6P1/1PPBQ2P/R3K2R w KQ - 0 18`

Board: https://lichess.org/analysis/standard/2kr1b1r/1p3pp1/p1n5/5p1p/P1Nq4/6P1/1PPBQ2P/R3K2R_w_KQ_-_0_18

**Route:** plan

**New explanation:**

```
O-O-O (eval -21). Line: 18. O-O-O Qg4.
One move stands out (70 cp ahead of the next) without being an only move.
Strongest piece: queen e2 (772 cp vs typical 700 = 1.1x).
Pawns worth far more than normal (an idea is attached to them): pawn b2 (268 cp vs typical 128 = 2.09x).
Weakest piece: bishop d2 (476 cp vs typical 491 = 0.97x) - improving it makes sense.
After the best move and the reply, our pieces' values change most: queen e2 -206 cp, pawn c2 -131 cp, pawn g3 -108 cp.
```

<details><summary>Old explanation</summary>

Best move: O-O-O (eval -26 cp for White). Line: 18. O-O-O Bc5 19. Bc3 Qe4 20. Qxe4 fxe4 21. Bxg7 Rxd1+. It is 94 cp better than c3. The king belongs on c1: the best other square (Kf1) is 344 cp worse. Engine check: the move relies on it - our pawn on b2 (attacked 1x, defended 1x); without it the edge changes by 1303 cp. Engine check: the move exploits it - the opponent's bishop on f8; without it the edge changes by 184 cp. Background (descriptive, not causal): decreases bishop mobility (bad for us, measured); increases queen mobility (good for us, measured); decreases squares controlled (bad for us, measured). Alternative c3 scores -119 cp.

</details>

## Position 4 (Black to move)

FEN: `2r1k1q1/pp5p/4PQ1p/2pp4/7P/2P2N2/PP1NPK2/6R1 b - - 1 22`

Board: https://lichess.org/analysis/standard/2r1k1q1/pp5p/4PQ1p/2pp4/7P/2P2N2/PP1NPK2/6R1_b_-_-_1_22

**Route:** necessity

**New explanation:**

```
Qf8 (eval -1071). Line: 22... Qf8 23. Qe5 Ke7 24. Rg7+ Qxg7 25. Qxg7+ Kxe6 26. Qg4+.
ONLY MOVE: every alternative is at least 123 cp worse - played so as not to lose.
Problem: our queen on g8 is attacked by the rook on g1.
Ideas:
  - move the attacked piece: best Qf8 -> best idea
  - ignore it (other move): best c4 -> fails (loses by force, material -9; line 22... c4 23. Rxg8#)
Dropped inside the best idea: Qxe6 (loses by force, material -8), Qg6 (loses by force, material -4), Qg7 (loses by force, material -9), Qg4 (loses by force, material -9), Qg2+ (loses by force, material -9), Qg3+ (loses by force, material -9)
Real choice: Qf8 vs Qxg1+
Why not Qxg1+: loses by force, engine line 22... Qxg1+ 23. Kxg1 Rc7 24. Qe5 Rd7 25. Qb8+
Best vs runner-up: Qf8: protected (1x), sees 7 squares, guards c5, h6, on the edge. Then: ...Rg7 is a double attack on pawn b7 and pawn h7; ...Rg7 activates the rook on the open g-file. | Qxg1+: unprotected, sees 16 squares, on the edge. Then: ...Kxg1 wins our queen; ...Qxg7 wins our rook; ...Qxg7 is a double attack on pawn h6 and pawn b7 and pawn h7; ...Qxg7 activates the queen on the open g-file.
```

<details><summary>Old explanation</summary>

Best move: Qf8 (eval -975 cp for Black). Line: 22... Qf8 23. Qe5 Rc6 24. Qb8+ Ke7 25. Qxb7+ Kxe6 26. Qxc6+. It is 105 cp better than Qxg1+. The queen belongs on f8: the best other square (Qh8) is 609 cp worse. Engine check: it defends against the move - the opponent's queen on f6 (controls f8, the square the move goes to, next to the enemy king, on an open file); without it the edge changes by 328 cp. Engine check: it defends against the move - the opponent's rook on g1 (attacked 1x, defended 2x, next to its own king, on an open file); without it the edge changes by 317 cp. If we did nothing, the opponent would play 23. Rxg8# (eval would be -9999); Qf8 stops this. The point is concrete: the evaluation depends on the forcing line, not on the static picture. Background (descriptive, not causal): decreases control of weak squares (bad for us, measured); decreases queen mobility (bad for us, measured); decreases control of the opponent's half (bad for us, measured). Alternative Qxg1+ scores -1028 cp.

</details>

## Position 5 (Black to move)

FEN: `rnb1kb1r/p2p1pp1/1pp5/4pP1p/4P1Pq/7P/PPPP2Q1/RNB2KNR b kq - 0 10`

Board: https://lichess.org/analysis/standard/rnb1kb1r/p2p1pp1/1pp5/4pP1p/4P1Pq/7P/PPPP2Q1/RNB2KNR_b_kq_-_0_10

**Route:** plan

**New explanation:**

```
hxg4 (eval +252). Line: 10... hxg4 11. Nc3 d5 12. d3 dxe4 13. Qxe4 f6 14. Nce2.
One move stands out (93 cp ahead of the next) without being an only move.
In the hxg4 line: open the h-file for the queen on h4 (hxg4); pawn advance that chases a piece (d5); open the position with a pawn capture (dxe4).
Strongest piece: queen h4 (869 cp vs typical 700 = 1.24x).
Pawns worth far more than normal (an idea is attached to them): pawn h5 (341 cp vs typical 128 = 2.66x), pawn e5 (242 cp vs typical 128 = 1.89x).
Weakest piece: knight b8 (402 cp vs typical 445 = 0.9x) - improving it makes sense.
Boxed in (<= 2 squares): bishop c8 (518 cp vs typical 491 = 1.05x), knight b8 (402 cp vs typical 445 = 0.9x).
After the best move and the reply, our pieces' values change most: pawn h5->g4 -231 cp, pawn b6 -51 cp, pawn f7 -37 cp.
```

<details><summary>Old explanation</summary>

Best move: hxg4 (eval +268 cp for Black). Line: 10... hxg4. It is 67 cp better than Ba6+. Engine check: the move exploits it - the opponent's pawn on h3 (controls g4, the square the move goes to, attacked 1x, defended 3x); without it the edge changes by 410 cp. Engine check: the move works better without it - our pawn on f7 (next to its own king); without it the edge changes by 222 cp. If we did nothing, the opponent would play 11. Nf3 Qe7 (eval would be -4); hxg4 stops this. Background (descriptive, not causal): increases piece mobility (good for us, measured); increases squares controlled (good for us, measured); increases pieces defending each other (good for us, measured). Alternative Ba6+ scores +131 cp.

</details>

## Position 6 (Black to move)

FEN: `3R4/8/8/2P3k1/3p3p/pP1P4/P2K4/8 b - - 0 46`

Board: https://lichess.org/analysis/standard/3R4/8/8/2P3k1/3p3p/pP1P4/P2K4/8_b_-_-_0_46

**Route:** plan

**New explanation:**

```
Kf6 (eval -9991). Line: 46... Kf6 47. c6 h3 48. Rh8 Kg7 49. Rxh3 Kf6 50. c7.
The position is lost; the question is how to resist and set problems. 5 moves are about equally good (Kf6, h3, Kf4, Kg6, Kf5): explain the shared idea, not the ranking.
Shared idea (recurs in several engine lines): attack the rook on h8 with tempo [3 lines].
In the Kf6 line: attack the rook on h8 with tempo (Kg7).
Pieces that decide the game (removing one changes the result): pawn h4.
Pawns worth far more than normal (an idea is attached to them): pawn d4 (125 cp vs typical 61 = 2.05x).
```

<details><summary>Old explanation</summary>

Best move: Kg6 (eval -1157 cp for Black). Line: 46... Kg6 47. c6 Kh7 48. Rxd4 Kg6 49. Rxh4 Kf5 50. c7. At the verification depth Kg6 and Kf6 swap places (-71 cp): the engine has no stable preference, so no reason is given. If we did nothing, the opponent would play 47. c6 h3 48. c7 h2 49. Rg8+ Kf6 50. c8=Q h1=Q (eval would be -9991); Kg6 stops this. The point is concrete: the evaluation depends on the forcing line, not on the static picture. Background (descriptive, not causal): increases pressure on our king zone (bad for us, measured); decreases control of weak squares (bad for us, measured); decreases squares controlled (bad for us, measured). Alternative Kf6 scores -2506 cp.

</details>
