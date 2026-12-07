# Explanation review sheet

For each position: open the board, decide for yourself why the move is good, then rate the explanation.
Ratings: **correct?** (yes / partly / no) and **useful?** (1-5). Note what is wrong or missing.

## Position 1 (White to move)

FEN: `6r1/4bk2/r3ppp1/1p2B2p/1P3P1P/p1PB2P1/P4K2/4R3 w - - 2 42`

Board: https://lichess.org/analysis/standard/6r1/4bk2/r3ppp1/1p2B2p/1P3P1P/p1PB2P1/P4K2/4R3_w_-_-_2_42

**System explanation:** Best move: Bd4 (eval -143 cp for White). Line: 42. Bd4 Rb8. It is 255 cp better than Bc7. The bishop belongs on d4: the best other square (Bc7) is 255 cp worse. Engine check: the move answers its attack on our bishop - the opponent's pawn on f6 (attacked 1x, defended 2x, next to its own king); without it the edge changes by 294 cp. Engine check: the move relies on it - our pawn on c3 (controls d4, the square the move goes to); without it the edge changes by 280 cp. If we did nothing, the opponent would play 42... fxe5 43. fxe5 Kg7 44. Ke2 Ra7 45. Bxb5 Rb8 46. Bc4 (eval would be -471); Bd4 stops this. Background (descriptive, not causal): decreases pressure on our king zone (good for us, measured); decreases king exposure (open lines towards the king) (good for us, measured); decreases pieces defending each other (bad for us, measured). Alternative Bc7 scores -414 cp.

- Correct? ____  Useful (1-5)? ____  Comment: ______________________

## Position 2 (White to move)

FEN: `4k2N/4b1p1/1pn1pn1p/2pp1q2/2P2P2/P2PB2P/1P4P1/R2Q1RK1 w - - 3 20`

Board: https://lichess.org/analysis/standard/4k2N/4b1p1/1pn1pn1p/2pp1q2/2P2P2/P2PB2P/1P4P1/R2Q1RK1_w_-_-_3_20

**System explanation:** Best move: Rf3 (eval +594 cp for White). Line: 20. Rf3 Kf8 21. Qa4 Na5 22. b4 Nb7 23. Rg3 d4. At the verification depth Rf3 and Qa4 swap places (-30 cp): the engine has no stable preference, so no reason is given. Background (descriptive, not causal): increases king exposure (open lines towards the king) (bad for us, measured); increases control of the opponent's half (good for us, measured); increases rook mobility (good for us, measured). Alternative Qa4 scores +575 cp.

- Correct? ____  Useful (1-5)? ____  Comment: ______________________

## Position 3 (White to move)

FEN: `2kr1b1r/1p3pp1/p1n5/5p1p/P1Nq4/6P1/1PPBQ2P/R3K2R w KQ - 0 18`

Board: https://lichess.org/analysis/standard/2kr1b1r/1p3pp1/p1n5/5p1p/P1Nq4/6P1/1PPBQ2P/R3K2R_w_KQ_-_0_18

**System explanation:** Best move: O-O-O (eval -26 cp for White). Line: 18. O-O-O Bc5 19. Bc3 Qe4 20. Qxe4 fxe4 21. Bxg7 Rxd1+. It is 94 cp better than c3. The king belongs on c1: the best other square (Kf1) is 344 cp worse. Engine check: the move relies on it - our pawn on b2 (attacked 1x, defended 1x); without it the edge changes by 1303 cp. Engine check: the move exploits it - the opponent's bishop on f8; without it the edge changes by 184 cp. Background (descriptive, not causal): decreases bishop mobility (bad for us, measured); increases queen mobility (good for us, measured); decreases squares controlled (bad for us, measured). Alternative c3 scores -119 cp.

- Correct? ____  Useful (1-5)? ____  Comment: ______________________

## Position 4 (Black to move)

FEN: `2r1k1q1/pp5p/4PQ1p/2pp4/7P/2P2N2/PP1NPK2/6R1 b - - 1 22`

Board: https://lichess.org/analysis/standard/2r1k1q1/pp5p/4PQ1p/2pp4/7P/2P2N2/PP1NPK2/6R1_b_-_-_1_22

**System explanation:** Best move: Qf8 (eval -975 cp for Black). Line: 22... Qf8 23. Qe5 Rc6 24. Qb8+ Ke7 25. Qxb7+ Kxe6 26. Qxc6+. It is 105 cp better than Qxg1+. The queen belongs on f8: the best other square (Qh8) is 609 cp worse. Engine check: it defends against the move - the opponent's queen on f6 (controls f8, the square the move goes to, next to the enemy king, on an open file); without it the edge changes by 328 cp. Engine check: it defends against the move - the opponent's rook on g1 (attacked 1x, defended 2x, next to its own king, on an open file); without it the edge changes by 317 cp. If we did nothing, the opponent would play 23. Rxg8# (eval would be -9999); Qf8 stops this. The point is concrete: the evaluation depends on the forcing line, not on the static picture. Background (descriptive, not causal): decreases control of weak squares (bad for us, measured); decreases queen mobility (bad for us, measured); decreases control of the opponent's half (bad for us, measured). Alternative Qxg1+ scores -1028 cp.

- Correct? ____  Useful (1-5)? ____  Comment: ______________________

## Position 5 (Black to move)

FEN: `rnb1kb1r/p2p1pp1/1pp5/4pP1p/4P1Pq/7P/PPPP2Q1/RNB2KNR b kq - 0 10`

Board: https://lichess.org/analysis/standard/rnb1kb1r/p2p1pp1/1pp5/4pP1p/4P1Pq/7P/PPPP2Q1/RNB2KNR_b_kq_-_0_10

**System explanation:** Best move: hxg4 (eval +268 cp for Black). Line: 10... hxg4. It is 67 cp better than Ba6+. Engine check: the move exploits it - the opponent's pawn on h3 (controls g4, the square the move goes to, attacked 1x, defended 3x); without it the edge changes by 410 cp. Engine check: the move works better without it - our pawn on f7 (next to its own king); without it the edge changes by 222 cp. If we did nothing, the opponent would play 11. Nf3 Qe7 (eval would be -4); hxg4 stops this. Background (descriptive, not causal): increases piece mobility (good for us, measured); increases squares controlled (good for us, measured); increases pieces defending each other (good for us, measured). Alternative Ba6+ scores +131 cp.

- Correct? ____  Useful (1-5)? ____  Comment: ______________________

## Position 6 (Black to move)

FEN: `3R4/8/8/2P3k1/3p3p/pP1P4/P2K4/8 b - - 0 46`

Board: https://lichess.org/analysis/standard/3R4/8/8/2P3k1/3p3p/pP1P4/P2K4/8_b_-_-_0_46

**System explanation:** Best move: Kg6 (eval -1157 cp for Black). Line: 46... Kg6 47. c6 Kh7 48. Rxd4 Kg6 49. Rxh4 Kf5 50. c7. At the verification depth Kg6 and Kf6 swap places (-71 cp): the engine has no stable preference, so no reason is given. If we did nothing, the opponent would play 47. c6 h3 48. c7 h2 49. Rg8+ Kf6 50. c8=Q h1=Q (eval would be -9991); Kg6 stops this. The point is concrete: the evaluation depends on the forcing line, not on the static picture. Background (descriptive, not causal): increases pressure on our king zone (bad for us, measured); decreases control of weak squares (bad for us, measured); decreases squares controlled (bad for us, measured). Alternative Kf6 scores -2506 cp.

- Correct? ____  Useful (1-5)? ____  Comment: ______________________
