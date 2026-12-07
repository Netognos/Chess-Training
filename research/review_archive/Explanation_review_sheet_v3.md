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
What the piece is worth on each square: Bd4 +433 cp (keeps its value); Bc7 +160 cp (half lost / out of play); Bxf6 +57 cp (lost there anyway); Bd6 +29 cp (lost there anyway); Bb8 +13 cp (lost there anyway).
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
Qa4 (eval +617). Line: 20. Qa4 Kd7 21. Nf7 Ng4 22. cxd5 exd5 23. Ne5+ Nxe5.
The position is won; the question is how to convert. 5 moves are about equally good (Qa4, Rf3, Qe2, Re1, Qf3): explain the shared idea, not the ranking.
If we pass: 20... Kf8 21. Qa4 Nd8 22. Rf3 b5 23. Qxb5 Kg8 24. cxd5 (eval +551); passing costs 66 cp vs a normal 107 cp in the middlegame. The opponent has no strong threat - we can improve our position.
Key to the opponent's plan (whatever its value says): knight c6 - it is the first piece moved in the plan (Na5).
We are 1 pawn(s) up and the pawn ending is winning: trades help us.
Key to our plan: queen d1 - blocks the rook on a1 (towards the e-file); without it, Rae1 comes at once through its square; it is the first piece moved in the plan (Qa4).
Shared idea (recurs in several engine lines): open the position with a pawn capture [4 lines]; bring the rook to an open line [3 lines]; attack the knight on c6 with tempo [2 lines]; rook lift via the 3rd rank [2 lines]; pawn advance that chases a piece [2 lines].
In the Qa4 line: attack the knight on c6 with tempo (Qa4); attack the knight on c6 with tempo (cxd5); open the position with a pawn capture (cxd5); check (Ne5+).
Strongest piece: queen d1 (engine 988 cp, static 957 cp, typical 700 = 1.41x).
Weakest piece: knight h8 (engine 131 cp, static 96 cp, typical 445 = 0.29x) - improving it makes sense.
Boxed in (<= 2 squares): knight h8 (engine 131 cp, static 96 cp, typical 445 = 0.29x).
One-move-threat artefacts (value vanishes once the opponent may move first): pawn f4 (-174 -> -19 cp).
Static vs engine (what the board shows vs what the engine counts on): rook f1 static 434 -> engine 262 cp (worth less than it looks), rook a1 static 393 -> engine 232 cp (worth less than it looks).
After the best move and the reply, our pieces' values change most: pawn g2 +123 cp, knight h8 +112 cp, rook a1 +37 cp.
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
If we pass: 18... Bc5 19. O-O-O Rhe8 20. Qf1 Qe4 21. Qf4 Rd4 22. Rhe1 (eval -244); passing costs 223 cp vs a normal 117 cp in the opening. WE ARE DEFENDING: the opponent has the initiative - this move is about survival, not improvement.
The opponent's plan: ...Bc5 develops a piece; ...Rhe8 puts a rook on our king's file; ...Qe4 puts a queen on our king's file; ...Rd4: rook lines up bishop d2 with the rook on d1 behind it.
Key to the opponent's plan (whatever its value says): queen d4 - blocks the rook on d8 (towards the enemy king zone, the bishop on d2); without it, Nd4 comes at once through its square.
Key to the opponent's plan (whatever its value says): bishop f8 - blocks the rook on h8 (towards the e-file); without it, Rhe8 comes at once through its square; it is the first piece moved in the plan (Bc5).
Our king is still in the centre: king safety is the issue - O-O-O takes it out of the centre.
We are 1 pawn(s) down and the pawn ending after a full trade is lost (-161 / -280): avoid trades - the opponent wants to simplify.
Strongest piece: rook h1 (engine 496 cp, static 328 cp, typical 447 = 1.11x).
Pawns worth far more than normal (an idea is attached to them): pawn b2 (engine 268 cp, static 181 cp, typical 128 = 2.09x).
Weakest piece: bishop d2 (engine 403 cp, static 393 cp, typical 491 = 0.82x) - secondary for now: first deal with the threat.
Boxed in (<= 2 squares): rook h1 (engine 496 cp, static 328 cp, typical 447 = 1.11x).
Static vs engine (what the board shows vs what the engine counts on): queen e2 static 458 -> engine 772 cp (engine counts on it), rook h1 static 328 -> engine 496 cp (engine counts on it).
After the best move and the reply, our pieces' values change most: queen e2 -522 cp, rook h1 -496 cp, bishop d2 -403 cp.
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
What the piece is worth on each square: Qf8 +8994 cp (keeps its value); Qxg1+ +8942 cp (keeps its value); Qg6 +2 cp (lost there anyway); Qxe6 +1 cp (lost there anyway); Qh8 +1 cp (lost there anyway); Qg7 +1 cp (lost there anyway); Qf7 +1 cp (lost there anyway); Qg5 +1 cp (lost there anyway); Qg4 +1 cp (lost there anyway); Qg3+ +1 cp (lost there anyway); Qg2+ +1 cp (lost there anyway).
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
hxg4 (eval +292). Line: 10... hxg4 11. d3 d5 12. Nc3 dxe4 13. Qxe4 f6 14. Nce2.
One move stands out (93 cp ahead of the next) without being an only move.
If we pass: 11. Nf3 (eval +12); passing costs 280 cp vs a normal 117 cp in the opening. WE ARE DEFENDING: the opponent has the initiative - this move is about survival, not improvement.
The opponent's plan: ...Nf3 develops a piece.
Key to the opponent's plan (whatever its value says): knight g1 - it is the first piece moved in the plan (Nf3).
Our king is still in the centre: king safety is the issue.
In the hxg4 line: open the h-file for the queen on h4 (hxg4); pawn advance that chases a piece (d5); open the position with a pawn capture (dxe4).
Strongest piece: rook h8 (engine 508 cp, static 515 cp, typical 447 = 1.14x).
Pawns worth far more than normal (an idea is attached to them): pawn e5 (engine 209 cp, static 117 cp, typical 128 = 1.63x).
Weakest piece: knight b8 (engine 402 cp, static 316 cp, typical 445 = 0.9x) - secondary for now: first deal with the threat.
Boxed in (<= 2 squares): bishop c8 (engine 506 cp, static 431 cp, typical 491 = 1.03x), knight b8 (engine 402 cp, static 316 cp, typical 445 = 0.9x), rook a8 (engine 457 cp, static 431 cp, typical 447 = 1.02x).
One-move-threat artefacts (value vanishes once the opponent may move first): pawn h5 (341 -> 140 cp).
Static vs engine (what the board shows vs what the engine counts on): queen h4 static 791 -> engine 682 cp (worth less than it looks), knight b8 static 316 -> engine 402 cp (engine counts on it).
After the best move and the reply, our pieces' values change most: queen h4 +213 cp, rook h8 +208 cp, rook a8 +65 cp.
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
If we pass: 47. c6 h3 48. Rh8 h2 49. c7 h1=Q 50. Rxh1 Kf6 (eval -9991); passing costs 0 cp vs a normal 69 cp in the endgame. The opponent has no strong threat - we can improve our position.
We are 1 pawn(s) down and the pawn ending after a full trade is lost (+1 / -648): avoid trades - the opponent wants to simplify.
Shared idea (recurs in several engine lines): attack the rook on h8 with tempo [3 lines].
In the Kf6 line: attack the rook on h8 with tempo (Kg7).
Pieces that decide the game (removing one changes the result): pawn h4.
Pawns worth far more than normal (an idea is attached to them): pawn d4 (engine 125 cp, static -27 cp, typical 61 = 2.05x).
```

<details><summary>Old explanation</summary>

Best move: Kg6 (eval -1157 cp for Black). Line: 46... Kg6 47. c6 Kh7 48. Rxd4 Kg6 49. Rxh4 Kf5 50. c7. At the verification depth Kg6 and Kf6 swap places (-71 cp): the engine has no stable preference, so no reason is given. If we did nothing, the opponent would play 47. c6 h3 48. c7 h2 49. Rg8+ Kf6 50. c8=Q h1=Q (eval would be -9991); Kg6 stops this. The point is concrete: the evaluation depends on the forcing line, not on the static picture. Background (descriptive, not causal): increases pressure on our king zone (bad for us, measured); decreases control of weak squares (bad for us, measured); decreases squares controlled (bad for us, measured). Alternative Kf6 scores -2506 cp.

</details>
