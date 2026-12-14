# Move-by-move analysis: alvieupnext (White, 305) vs Netognos (Black, 1999), Chess.com, 2026-12-06, 1-0

Source: facts_v6.json only. The win % figures are for the side that moved, before and after the move. Verdicts: **best** means the engine's first choice, or no loss at all. **good** means a loss under 5 points. **inaccuracy** means 5-10 points, **mistake** 10-15, **blunder** 15 or more. Lines labelled "engine" are the engine's suggested lines, not moves from the game. Where the facts give no reason, the entry says "the facts do not say why".

---

## Moves 1-8

- **1. d4** (White): 53.8 to 53.2, **good**. The engine slightly prefers 1. e4 (53.8), and 1. d4 is its third choice at 52.2. The only purpose the facts give is that it "prevents the opponent's idea with the pawn on e7". No structure plans exist yet.
- **1... d5** (Black): 47.7 to 47.8, **best**. The move costs nothing. The engine's first choice, 1... Nf6, is within 0.1 points. The facts do not say why one is preferred.
- **2. Bf4** (White): 52.5 to 51.8, **good**. The engine prefers 2. c4 (2... e6 3. Nc3 Nf6 4. Bg5), and 2. Bf4 is its third choice. The facts note that d5 is defended only by the queen on d8. Beyond that, the facts do not say why c4 is better.
- **2... Nf6** (Black): 48.6 to 48.5, **good**. The loss is only 0.1. The engine's 2... c5 is barely better.
- **3. Nf3** (White): 51.6 to 51.1, **good**. The engine lists 3. Nd2, 3. e3 and 3. Nf3 within half a point of each other, and it expects 3... c5 next. The facts give no purpose for the move.
- **3... Bg4** (Black): 48.2 to 45.0, **good** (3.1 lost). The engine prefers 3... c5 or 3... e6. After the bishop move it expects 4. Ne5 Bd7, with the knight gaining a tempo on the bishop. That is the concrete drawback the facts show.
- **4. Nbd2** (White): 54.5 to 51.7, **good** (2.8 lost). The engine's first choice is 4. Ne5 (54.5), hitting the bishop at once. After Nbd2 the engine expects 4... Bxf3 5. Nxf3.
- **4... e6** (Black): 48.1 to 48.4, **best**. This is the engine's top move (line 5. e3 Bd6 6. h3 Bh5 7. Bxd6 Qxd6 8. c4).
- **5. e3** (White): 52.8 to 51.8, **good**. The engine again prefers 5. Ne5. This is the first move with structure facts. White's listed plan is to attack Black's chain e6-d5 at its base, e6. Black's plan is to play on the queenside, where its chain points. e3 serves neither plan directly.
- **5... Bd6** (Black): 48.7 to 47.8, **best** (engine's top choice). The engine expects 6. Bxd6. Both sides now have the same two chain plans: White hits e6 and Black hits e3, and both "point to the queenside".
- **6. Bg3** (White): 51.8 to 48.9, **good** (2.9 lost). The purpose is to keep the f4 bishop from being exchanged. The engine prefers 6. Bxd6 Qxd6 7. c4, or 6. h3. After Bg3 it expects 6... Bxg3 7. hxg3, which White does get later.
- **6... O-O** (Black): 50.7 to 50.3, **good**. The engine prefers 6... Bxg3 7. hxg3 Nbd7 first. The loss is small.
- **7. Bd3** (White): 50.6 to 47.5, **good** (3.0 lost). The engine prefers 7. Be2 (7... Nbd7 8. c3 Rc8 9. Ne5 Bxe2). The facts do not say why e2 is a better square than d3.
- **7... c5** (Black): 51.1 to 50.3, **good**. The engine prefers 7... h6. c5 serves Black's queenside plan ("advances a pawn on the queenside") and costs under a point.
- **8. c4** (White): 48.7 to 37.1, **mistake** (11.6 lost). The engine wants 8. dxc5 Bxc5 9. O-O Bd6 10. Bxd6 Qxd6 11. c4 Nc6. After 8. c4 it gives 8... cxd4 9. exd4 Nc6 10. Bxd6 Qxd6 11. c5, a clearly worse version for White. The why_not_played note says "Slow play gives the opponent time to regroup; the solution is forcing". c4 fits White's listed queenside plan, but the engine numbers show it fails here: the forcing capture on c5 was needed first.
- **8... Nc6** (Black): 61.2 to 50.5, **mistake** (10.8 lost). Black misses 8... cxd4 9. exd4 dxc4 10. Nxc4 Bb4+ 11. Kf1 (61.2), and 8... Bxg3 is also much better (59.8). After Nc6, White can play 9. dxc5 Bxc5 and get back to equal. The note again says the solution was forcing. Black's queenside plan called for opening the c-file, and the slow knight move neglected it.

## Moves 9-16

- **9. O-O** (White): 48.8 to 33.8, **blunder** (15.0 lost). White had to play 9. dxc5 (9... Bxf3 10. gxf3 Bxc5) to stay level. The facts' threat_if_pass shows what castling ignores: 9... cxd4 10. exd4 Nxd4. The engine's line after the game move is 9... cxd4 10. exd4 Nxd4 11. Qa4 dxc4 12. Qxc4, so White loses a pawn and the centre collapses. The facts also note that c5 was defended only by the bishop on d6, which is why dxc5 worked.
- **9... Bxg3** (Black): 66.2 to 66.3, **best** (no loss). The engine slightly prefers 9... cxd4 at once, but the trade costs nothing. The purpose given is to stop 10. cxd5. The engine's continuation is 10. hxg3 cxd4 11. exd4 Nxd4 12. Qa4 dxc4.
- **10. hxg3** (White): 34.8 to 34.5, **best**. This is the engine's top recapture. 10. fxg3 (30.7) and 10. cxd5 (22.9) are worse. The structure facts say it doubles White's g-pawns, weakens the king's shelter on the g- and h-files, and half-opens the h-file. From here, Black's listed plans include targeting the doubled g-pawns and attacking the broken shelter.
- **10... cxd4** (Black): 66.4 to 65.8, **best**. This carries out the forcing idea and answers the threat to c5 (11. dxc5 d4). The facts also say it stops White's b4 lever. The engine notes that the knight on d2 now has two jobs, guarding f3 and c4.
- **11. exd4** (White): 34.4 to 33.9, **best**. It stops 11... dxe3 and half-opens the e-file. Black still wins the pawn. The facts say the d5 pawn blocks Black's queen from guarding d4. They also say "the pawn on d4 is defended only by the knight on c6", which seems to mean attacked by it.
- **11... Nxd4** (Black): 65.2 to 66.2, **best**. Black wins a pawn. The engine continues 12. Qa4 dxc4 13. Qxc4 Bxf3 14. Nxf3 Nxf3+ 15. gxf3. The overloaded d2 knight (guarding f3 and c4) is the reason the facts give.
- **12. c5** (White): 34.8 to 33.1, **good** (1.7 lost). The engine prefers 12. Qa4. According to the structure facts, c5 stops ...b5 but "gives the enemy side a passed pawn on d5". That protected passed pawn becomes Black's main structural asset from here on.
- **12... Nxf3+** (Black): 68.5 to 57.0, **mistake** (11.6 lost). The engine's choices were the calm 12... Qa5 (13. Qc1 Bxf3 14. b4 Qxb4 15. Rb1), 12... Nc6 (67.5) or 12... e5 (67.0). The why_not_played notes say "No check or capture is needed: a calm, preparing idea does more than the forcing try". The knight on d4 was under attack and undefended, but the check-and-trade gives up most of Black's edge. The structure facts give Black the plan of pushing the protected d5 passer. This trade does not serve it.
- **13. gxf3** (White): 42.2 to 42.6, **best**. This is the only good recapture: 13. Nxf3 scores 32.5 and 13. Qxf3 scores 10.2. It wins back the piece because the f3 pawn now attacks the bishop on g4. It doubles White's f-pawns.
- **13... Bh5** (Black): 57.3 to 57.7, **best**. It saves the bishop from 14. fxg4, which would have won a piece (threat_if_pass: "Black would lose a bishop").
- **14. Qa4** (White): 42.7 to 37.9, **good** (4.8 lost, just under the inaccuracy line). The engine prefers 14. Kg2 e5 15. b4, with the king guarding its broken shelter. That matches White's listed "defend-king" plan ("keep pieces near the king"). The queen move neglects that plan, and the facts give it no purpose.
- **14... Qc7** (Black): 61.6 to 58.0, **good** (3.5 lost). The engine wants 14... Nd7 15. Kg2 Nxc5 16. Bxh7+ Kxh7 17. Qc2+ Bg6 18. Qxc5. Qc7 serves the c-file plan and hits the undefended c5 pawn, but the knight route to c5 was stronger. The facts also note White's d3 bishop is overloaded (guarding h7 and g6).
- **15. b4** (White): 42.1 to 41.3, **good**. It defends c5 against 15... Qxc5. The engine prefers 15. Rac1 e5 16. Rfe1. Its own line for b4 runs 15... a5, which is what Black played.
- **15... a5** (Black): 59.1 to 59.4, **best**. This lever hits b4. The facts say b4 is defended only by the queen on a4, and that the queen is overloaded guarding b4 and d7.
- **16. Rfb1** (White): 41.3 to 35.9, **inaccuracy** (5.5 lost). The engine wants 16. Rfc1 Nd7 17. f4 Rfc8 18. Nb3 axb4 19. Qxb4. The note says "The right unit was chosen, but it belongs on another square": the rook belonged on c1, not b1. After Rfb1 the engine expects 16... Nd7 17. bxa5.
- **16... axb4** (Black): 64.6 to 61.8, **good** (2.7 lost). The capture opens the a-file, so the a8 rook attacks the queen on a4 ("White would lose a queen and a pawn" if ignored). The engine still prefers 16... Nd7 17. bxa5 Ne5 18. Be2 Rxa5 19. Rxb7 Qxc5 (64.6).

## Moves 17-24
- **17. Qxb4** (White): 37.0 to 38.5, **best**. The queen was attacked by Ra8 and c5 was hanging. 17. Qb5 (30.0) and 17. Qc2 (27.3) are much worse. The facts say it puts a heavy piece on the half-open b-file and stops ...b3.
- **17... Rfc8** (Black): 62.9 to 56.0, **inaccuracy** (6.8 lost). The engine prefers 17... Nd7 18. Qh4 (62.9) or 17... h6 (60.7). Rfc8 serves Black's c-file plan, but the engine's line shows the cost: 18. Qxb7 Qxc5 19. a4, and White wins back the b7 pawn. The structure facts already listed b7 as an isolated weak pawn for White to target. So the rook move fits a plan but fails on the numbers.
- **18. Qxb7** (White): 43.0 to 43.3, **best**. It "wins the weak pawn on b7", which is exactly White's weak-pawn plan. The facts say b7 was defended only by the queen on c7.
- **18... Qxb7** (Black): 56.2 to 51.7, **good** (4.6 lost). The engine prefers 18... Qxc5 19. a4 (56.2). The note says the queen "belongs on another square". After the queen trade on b7, the engine expects 19. Rxb7 Rxc5 20. a4 Ne8 21. Rb6 g5, and the position is level.
- **19. Rxb7** (White): 48.5 to 48.6, **best**. This is the forced recapture. 19. Bxh7+ (19.0) or 19. Kg2 (11.1) would lose. The rook is now on the open b-file, which serves White's listed plan.
- **19... Rxc5** (Black): 50.7 to 51.7, **best**. It wins the weak, undefended c5 pawn and opens the c-file. The structure is now: a White queenside majority of 2 against 1 (candidate the a-pawn, listed as passed on a2), and a Black kingside majority of 4 against 3 (candidate e6), plus Black's protected passed d5 pawn.
- **20. a4** (White): 48.8 to 48.5, **best**. This is the engine's first choice. It "pushes the passed pawn", serving White's main plan, although it also leaves the a-pawn isolated.
- **20... Ne8** (Black): 51.7 to 50.6, **best** (engine's first choice). The facts give no plan link. The engine's line has the knight heading for d6 (20... Ne8 21. Rb6 g5 22. Nb3 Rc3 23. Bf1 Nd6).
- **21. Rb6** (White): 47.9 to 48.7, **best**. The facts give no purpose. The engine's lines continue 21... g5 22. Nb3.
- **21... Bg6** (Black): 51.7 to 47.9, **good** (3.9 lost). It threatens the bishop on d3 ("White would lose a bishop"). The engine prefers 21... g5 22. Nb3 (51.7) or 21... Kf8 (50.0).
- **22. Bxg6** (White): 52.3 to 50.0, **good** (2.3 lost). It removes the threat to d3. The engine's first choice is 22. Nb3, which ignores the threat: 22... Bxd3 23. Nb3 is in the threat line, and Nb3 hits the c5 rook. The facts do not spell out why Nb3 holds the bishop.
- **22... hxg6** (Black): 50.0 to 50.0, **best**. 22... fxg6 (43.2) and 22... h5 (19.4) are worse. It doubles Black's g-pawns and opens the h-file. White now gets the plan of targeting "doubled g6, g7".
- **23. Nb3** (White): 50.0 to 50.0, **best**. It attacks the rook on c5 ("Black would lose a rook"). 23. f4 (45.3) and 23. Kg2 (41.3) are worse.
- **23... Rc7** (Black): 50.0 to 50.1, **best**. It saves the rook from 24. Nxc5. 23... Rcc8 and 23... Rc3 are equal.
- **24. a5** (White): 50.0 to 50.0, **best**. It pushes the passed pawn, serving White's main plan.
- **24... Rca7** (Black): 50.0 to 48.4, **good** (1.6 lost). It serves Black's plan of attacking the weak a5 pawn with rooks on the a-file. The engine has 24... Nf6, Kf8 and g5 all at 50.0. The engine's reply 25. f4 shows White's best answer.

## Moves 25-32
- **25. a6** (White): 51.1 to 50.0, **good** (1.1 lost). It continues the passed-pawn plan. The engine slightly prefers 25. f4 (51.1), which also fits White's "stop the majority with a pawn lever" plan.
- **25... Nc7** (Black): 50.1 to 50.0, **good** (0.1 lost). It serves Black's plan of attacking the weak a6 pawn. The engine's 25... g5 is barely better.
- **26. Nc5** (White): 50.0 to 50.0, **best**. It defends a6 against 26... Rxa6 27. Raxa6 Nxa6 (threat_if_pass). The alternatives 26. f4 (35.8) and 26. Rc6 (32.5) lose a lot. The facts do not say what else the knight does on c5.
- **26... d4** (Black): 50.0 to 47.0, **good** (3.0 lost). It "pushes the passed pawn", serving Black's d-pawn plan. The engine prefers 26... g5 (50.0), and its line for d4 is 27. Ra5 Kf8. The plan move is playable but not best.
- **27. Kg2** (White): 53.3 to 53.2, **good**. The engine prefers 27. Ra5 Kf8 28. Kf1 Ke7 29. Ke2, bringing the king toward the d-pawn. That matches White's blockade plan against the passer, and Kg2 goes the other way at almost no cost.
- **27... d3** (Black): 47.8 to 47.1, **good** (0.6 lost). It serves the passed-pawn plan. The engine prefers 27... Nd5. The pawn on d3 is now undefended, which matters two moves later.
- **28. Rb7** (White): 53.0 to 50.0, **good** (3.0 lost). The engine wanted 28. Kf1 Nd5 (53.0), stepping toward the passer as the blockade plan suggests. After Rb7 the engine's answer is 28... d2.
- **28... Rxb7** (Black): 51.1 to 20.7, **blunder** (30.4 lost, the largest swing of the game). The engine's choices were 28... d2 29. Ne4 e5 30. Nxd2 f6 (51.1), or 28... Nxa6 29. Rxa7 Rxa7 30. Nxd3 (50.0). After 28... Rxb7 29. axb7, the a-pawn recaptures toward b7 and attacks the a8 rook, and the facts give the line 29... Rb8 30. Rd1 Na6 31. Nxa6 Rxb7. The facts also note that d3 and the c7 knight were both attacked and undefended. The note says "On the tried square the enemy pawn simply captures". The structure tags say the move "brings a heavy piece to the b-file", but the engine numbers show that it fails: it turns White's a-pawn into a far-advanced passed pawn on b7.
- **29. axb7** (White): 79.7 to 83.0, **best**. It is the only good move: 29. Nxb7 scores 48.2 and 29. Nxd3 scores 13.0. It attacks the a8 rook ("Black would give a rook for a pawn") and makes a passed pawn on b7, which serves White's passed-pawn plan.
- **29... Rb8** (Black): 19.6 to 19.4, **best**. It saves the rook from 30. Rxa8+ and blockades b7. 29... Re8 (13.6) and 29... Rd8 (12.6) are worse. The facts say the c5 knight is overloaded (guarding b7 and a6).
- **30. Kf1** (White): 80.6 to 83.3, **best**. This is the engine's first choice (30... f6 31. Rb1 d2 32. Ke2). It brings the king toward the d-pawn, in line with the blockade and "bring the king close" plans.
- **30... f6** (Black): 17.9 to 19.7, **best** (no loss). The structure facts say it "advances the majority". The engine's top line, 30... d2, is about equal.
- **31. Rb1** (White): 84.6 to 84.3, **best**. The rook goes behind the b7 passer, as the passed-pawn plan text says ("put a rook behind it"), although the facts' serves field does not flag it. 31. Rd1 (80.6) is weaker.
- **31... Kf7** (Black): 14.7 to 13.6, **good** (1.0 lost). The engine prefers 31... e5 32. Nd7 Rxb7 33. Rxb7 Ne6, giving back the exchange. After Kf7 the engine expects 32. Nd7.
- **32. Nd7** (White): 85.8 to 86.3, **best**. It attacks the b8 rook ("Black would lose a rook and a pawn").
- **32... Na6** (Black): 14.0 to 9.9, **good** (4.1 lost). The engine prefers giving the rook for the pawn at once, with 32... Rh8 33. b8=Q Rxb8 34. Nxb8 Nd5 or 32... Rd8 (both 14.0). Na6 defends b8 only once, and the engine's line is 33. Nxb8 Nxb8, leaving the b7 pawn alive.

## Moves 33-40
- **33. Nxb8** (White): 90.3 to 90.9, **best**. It wins the exchange. 33. Ke1 (79.1) and 33. f4 (51.7) are much worse.
- **33... Nxb8** (Black): 9.1 to 9.7, **best**. This is the recapture, and it blockades the b7 pawn (serving the blockade plan). Otherwise 34. Nxa6 wins a knight.
- **34. Ra1** (White): 90.4 to 90.5, **best** (no loss). The engine's first choice is 34. Rc1 Ke7 35. Rc8 Kd6 36. Rxb8, the same idea of attacking the b8 knight from the back rank. Ra1 aims for a8 instead.
- **34... Ke7** (Black): 9.8 to 9.6, **good**. The engine prefers 34... g5, but all three listed choices are near 9.5. The facts do not say why the king move is slightly worse.
- **35. Ra8** (White): 90.7 to 90.8, **best**. It attacks the knight on b8 ("Black would lose a knight").
- **35... Nc6** (Black): 9.3 to 8.0, **good** (1.4 lost). It saves the knight from 36. Rxb8. The engine prefers 35... Kd7 or 35... Kd6, giving the knight for the b-pawn (36. Rxb8 Kc7 37. Re8 Kxb7).
- **36. Rc8** (White): 93.1 to 93.7, **best**. It attacks the undefended knight on c6. The engine line is 36... Kd7 37. Rxc6 Kxc6 38. b8=Q.
- **36... Kd7** (Black): 6.0 to 6.7, **best** (no loss). It defends the knight. 36... Kd6 is equal.
- **37. Rxc6** (White): 92.9 to 94.3, **best**. White gives the rook for the knight so the b-pawn can promote. The facts say the c6 knight was overloaded (guarding b8 and d8).
- **37... Kxc6** (Black): 6.6 to 5.9, **best** (engine's first choice). Otherwise 38. Rc3 wins the d3 pawn.
- **38. b8=Q** (White): 93.7 to 94.0, **best**. It promotes before 38... Kxb7. b8=R (88.9) and b8=B (77.8) are worse.
- **38... Kd5** (Black): 6.6 to 4.9, **good** (1.7 lost). The engine prefers 38... e5 39. Qd8 g5 40. Qxd3. Its purpose is listed as preventing "a dangerous check".
- **39. Qb5+** (White): 94.1 to 93.8, **good** (0.3 lost). The engine prefers 39. Qd8+ Kc5 40. Qxd3, winning the d-pawn at once.
- **39... Kd4** (Black): 6.3 to 4.8, **good** (1.5 lost). The engine prefers 39... Kd6 40. Qe8 g5. The king goes forward to support the d3 pawn. The facts note that f3 is overloaded (guarding e4 and g4).
- **40. Qd7+** (White): 94.6 to 97.1, **best** (no loss). The engine lists 40. Qc6 and 40. Ke1 first. The facts say the move "attacks the weak pawn on g7", and that the e6 pawn has no defender.
- **40... Kc3** (Black): 2.5 to 0.0, **good** (2.5 lost). After this move the engine finds a forced mate for White (mate in 21 at White's next move). The facts' best list is inconsistent here: it shows Kc3 at 4.2, higher than its first choice 40... Ke5 at 2.5. The facts do not say why Kc3 allows mate.

## Moves 41-48
- **41. Ke1** (White): 100 to 100, **best**. This is the engine's top move (mate in 21). It threatens the e6 pawn and approaches the d-pawn.
- **41... Kc2** (Black): 0 to 0, **good** (no change in win %, but the mate gets much shorter). The engine's moves, 41... d2+, g5 or f5, are all mate in 18. After Kc2, White has mate in 6.
- **42. Qc6+** (White): 100 to 100, **best** (mate in 6). The facts note that d3 is defended only by the king on c2.
- **42... Kb2** (Black): 0 to 0, **good**. 42... Kb3 lasts one move longer (mate in 5 against mate in 4).
- **43. Kd2** (White): 100 to 100, **best** (mate in 4). It "blockades the passed pawn with the king" and threatens mate (43... Ka1 44. Qb5 45. Kc3 46. Qb2#).
- **43... e5** (Black): 0 to 0, **best** (every move loses equally). It "advances the majority", but all moves allow mate in 3.
- **44. Qc3+** (White): 100 to 100, **good**. The engine's 44. Qb5+ mates in 3. The game move takes a move longer (engine: 44... Ka2 45. Qb4 e4 46. Kc3 exf3 47. Qb2#).
- **44... Kb1** (Black): 0 to 0, **best** (equal to 44... Ka2, mate in 3).
- **45. Qxd3+** (White): 100 to 100, **good**. The engine's 45. Qb3+ mates in 3. Qxd3+ removes the passed pawn but takes a move longer (45... Kb2 46. Qb5+ Ka1 47. Kc2 48. Qb2#).
- **45... Ka1** (Black): 0 to 0, **good**. 45... Kb2 lasts a move longer, and Ka1 allows mate in 2.
- **46. Kc2** (White): 100 to 100, **best** (mate in 2: 46... Ka2 47. Qa6#).
- **46... Ka2** (Black): 0 to 0, **best**. All moves allow mate in 1.
- **47. Qb3+** (White): 100 to 100, **good**. 47. Qa6# mated at once. The game move still mates next move.
- **47... Ka1** (Black): 0 to 0, **best** (the only move).
- **48. Qb2#** (White): 100 to 100, **best**. Checkmate. Qb1# and Qa3# also mate.

---

## Summary

**The three largest swings**
1. **28... Rxb7** (Black, blunder): 51.1 to 20.7, a 30.4-point loss. In a level endgame, Black traded rooks on b7 and let the a-pawn recapture into a passed pawn on b7 that attacked the a8 rook. The engine's 28... d2 or 28... Nxa6 kept the balance. This decided the game.
2. **9. O-O** (White, blunder): 48.8 to 33.8, a 15.0-point loss. White castled instead of playing 9. dxc5, and 9... cxd4 10. exd4 Nxd4 won a pawn and broke up the centre.
3. **8. c4** (White, mistake) and **12... Nxf3+** (Black, mistake) tie at 11.6 points. 8. c4 was slow where 8. dxc5 was needed. 12... Nxf3+ traded into 13. gxf3 when the calm 12... Qa5 kept a large edge. 8... Nc6 (10.8) was close behind: Black missed 8... cxd4.

**Main structural themes**
- **Opening chains.** Both sides had a chain pointing to the queenside (e6-d5 for Black, e3-d4 for White). The early decisive moves were c-pawn captures that broke these chains (dxc5 / cxd4). Slow moves that fit the plans on paper (8. c4, 8... Nc6) were punished.
- **Broken White kingside.** After 10. hxg3 and 13. gxf3, White had doubled g-pawns and then doubled f-pawns, with holes on the g/h-files. The facts kept listing "defend-king" for White and "attack the shelter / target doubled pawns" for Black. Black never really used these; the play went to the queenside instead.
- **Passed pawns on both sides.** 12. c5 gave Black a protected passed d-pawn. After the queen trade, White had a queenside majority and an a-pawn passer, and Black had a kingside majority (candidate e6) plus the d-pawn. Both sides pushed their passers (a4-a5-a6 against d4-d3). Black's d-pawn advanced but was left undefended. White's a-pawn got the decisive help from 28... Rxb7, then reached b7 and promoted after rook and knight exchanges.
- **Blockade and king activity.** The facts' blockade plan (put a piece in front of the passer) and "bring the king close" plan appear throughout. White's best king moves (Kf1, Ke1, Kd2) followed them. Black's blockade of b7 with Rb8 and later Nb8 held only briefly.

**Verdict counts (95 plies)**

| Verdict | Total | White | Black |
|---|---|---|---|
| best | 48 | 27 | 21 |
| good | 40 | 18 | 22 |
| inaccuracy | 2 | 1 (16. Rfb1) | 1 (17... Rfc8) |
| mistake | 3 | 1 (8. c4) | 2 (8... Nc6, 12... Nxf3+) |
| blunder | 2 | 1 (9. O-O) | 1 (28... Rxb7) |
| missed win | 0 | 0 | 0 |

There is no "missed win": White never lost ground once it reached a winning score (80% or more from move 29). Black's highest score was 68.5 (before 12... Nxf3+), which is an advantage, not a winning position.
