# Game review

```
1. c4 e6 2. d4 d5 3. e3 Be7 4. Nc3 c5 5. a3 cxd4 6. exd4 Nc6 7. Be3 dxc4 8. Nf3 b6 9. Bxc4 Bb7 10. Qc2 Nf6 11. O-O-O Rc8 12. Kb1 O-O 13. d5 Nxd5 14. Bxd5 exd5 15. Qf5 Ra8 16. Nxd5 Qe8 17. Rhe1 Qc8 18. Qc2 Re8 19. Bd2 h6 20. Bc1 b5 21. b4 Bf8 22. h3 Rxe1 23. Rxe1 Bd6 24. Qd3 Qd8 25. Bb2 Bf8 26. Qxb5 Qd7 27. Rd1 Kh8 28. Ne3 Qc8 29. Qc4 Qe8 30. Bc3 Rc8 31. Qb5 Ba8 32. Qa6 Kg8 33. Kb2 Rc7 34. Qc4 Rc8 35. Qd3 Rc7
```

## 8... b6? (black, loses 103 cp: +13 -> -90)

Board: https://lichess.org/analysis/standard/r1bqk1nr/pp2bppp/2n1p3/8/2pP4/P1N1BN2/1P3PPP/R2QKB1R_b_KQkq_-_1_8

```
b6: -84 vs Na5 +6 (90 cp worse). Engine reply: 8... b6 9. Bxc4.
Mistake: after b6, Bxc4 wins material (-1 for us when the exchanges stop): our pawn on c4 was already attacked and the move did not deal with it.
Net material at the end of that line: -1 for us.
```

## 12. Kb1? (white, loses 107 cp: +48 -> -59)

Board: https://lichess.org/analysis/standard/2rqk2r/pb2bppp/1pn1pn2/8/2BP4/P1N1BN2/1PQ2PPP/2KR3R_w_k_-_5_12

```
Kb1: -52 vs d5 +14 (66 cp worse). Engine reply: 12. Kb1 O-O 13. Ba2 Na5 14. Qd3 Nd5 15. Bd2 Nxc3+.
The opponent's threat (if we pass): 12... O-O.
Threat check: passing gives -142, d5 gives +14; Kb1 gives -52 -> it only partly deals with the threat (58% of what d5 achieves).
The opponent's plan still works: ...Nxc3+ check.
The line liquidates (2 captures, net material 0).
```

## 16... Qe8? (black, loses 133 cp: +10 -> -123)

Board: https://lichess.org/analysis/standard/r2q1rk1/pb2bppp/1pn5/3N1Q2/8/P3BN2/1P3PPP/1K1R3R_b_-_-_0_16

```
Qe8: -99 vs Qc8 +4 (103 cp worse). Engine reply: 16... Qe8 17. Rhe1 Qc8.
The opponent's threat (if we pass): 17. Nxb6 Nd4.
Threat check: passing gives -161, Qc8 gives +4; Qe8 gives -99 -> it only partly deals with the threat (38% of what Qc8 achieves).
The opponent's plan still works: Rhe1 activates the rook on the open e-file.
```

## 22. h3? (white, loses 182 cp: +131 -> -51)

Board: https://lichess.org/analysis/standard/r1q1rbk1/pb3pp1/2n4p/1p1N4/1P6/P4N2/2Q2PPP/1KBRR3_w_-_-_1_22

```
h3: -48 vs Rxe8 +105 (153 cp worse). Engine reply: 22. h3 Rxe1 23. Nxe1.
After h3, ...Rxe1 takes our rook on e1, but it is an exchange (material level when it stops): the problem is elsewhere.
The opponent's threat (if we pass): 22... Rxe1.
Threat check: passing gives -80, Rxe8 gives +105; h3 gives -48 -> it does almost nothing against the threat - it is close to passing (17% of what Rxe8 achieves).
The opponent's plan still works: ...Rxe1 activates the rook on the open e-file.
The line liquidates (2 captures, net material 0).
```

## 24... Qd8? (black, loses 223 cp: -3 -> -226)

Board: https://lichess.org/analysis/standard/r1q3k1/pb3pp1/2nb3p/1p1N4/1P6/P2Q1N1P/5PP1/1KB1R3_b_-_-_2_24

```
Qd8: -252 vs Bf8 +0 (252 cp worse). Engine reply: 24... Qd8 25. Bxh6.
Mistake: after Qd8, Bxh6 wins material (-1 for us when the exchanges stop): our pawn on h6 was already attacked and the move did not deal with it.
The opponent's threat (if we pass): 25. Bxh6 Nxb4 26. axb4 Qc4.
Threat check: passing gives -354, Bf8 gives +0; Qd8 gives -252 -> it does almost nothing against the threat - it is close to passing (29% of what Bf8 achieves).
Net material at the end of that line: -1 for us.
```

## 25. Bb2? (white, loses 234 cp: +226 -> -8)

Board: https://lichess.org/analysis/standard/r2q2k1/pb3pp1/2nb3p/1p1N4/1P6/P2Q1N1P/5PP1/1KB1R3_w_-_-_3_25

```
Bb2: -9 vs Bxh6 +267 (276 cp worse). Engine reply: 25. Bb2 a5.
Missed chance: Bxh6 wins material (+1 after 25. Bxh6 Be7).
Threat check: passing gives -46, Bxh6 gives +267; Bb2 gives -9 -> it does almost nothing against the threat - it is close to passing (12% of what Bxh6 achieves).
```

## 35. Qd3? (white, loses 153 cp: +117 -> -36)

Board: https://lichess.org/analysis/standard/b1r1qbk1/p4pp1/2n4p/8/1PQ5/P1B1NN1P/1K3PP1/3R4_w_-_-_17_35

```
Qd3: -23 vs Qg4 +166 (189 cp worse). Engine reply: 35. Qd3 a5 36. Qd7.
The opponent's threat (if we pass): 35... Nxb4 36. Qg4 Na6 37. Qd7.
Threat check: passing gives -196, Qg4 gives +166; Qd3 gives -23 -> it only partly deals with the threat (48% of what Qg4 achieves).
```

## 35... Rc7? (black, loses 139 cp: +36 -> -103)

Board: https://lichess.org/analysis/standard/b1r1qbk1/p4pp1/2n4p/8/1P6/P1BQNN1P/1K3PP1/3R4_b_-_-_18_35

```
Rc7: -82 vs a5 +21 (103 cp worse). Engine reply: 35... Rc7 36. b5 Qe7.
Missed chance: a5 wins material (+1 after 35... a5 36. Qd7 Qxd7 37. Rxd7 axb4 38. axb4 Nxb4 39. Ne5).
Threat check: passing gives -90, a5 gives +21; Rc7 gives -82 -> it does almost nothing against the threat - it is close to passing (7% of what a5 achieves).
```
