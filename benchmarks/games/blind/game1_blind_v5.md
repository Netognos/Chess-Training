# Blind move-by-move analysis: Netognos (Black, 1999) vs alvieupnext (White, 305), 1-0

Source: /home/claude/blind_run/game.pgn and /home/claude/blind_run/facts.json only. All 95 plies are covered in game order.

## How verdicts were assigned

- wp figures are the mover's win % before and after the move. "loss" is the facts' own loss field, used for banding.
- **best**: the played move is the top-listed move in the facts' best list, or ties the top move on the facts' own numbers (same win % or same mate distance).
- **good**: any other move with a loss under 5 points.
- **inaccuracy**: loss 5 to under 10. **mistake**: loss 10 to under 15. **blunder**: loss 15 or more.
- **missed win** (my rule, not in the facts): the mover stood at 60% or more before the move and the move cost 5 points or more. The band is noted in each entry.
- "line" below means the facts' engine continuation after the move (line_after_played). It is not the game continuation.

---

## Moves 1 to 8 (plies 0 to 15)

**Ply 0 · 1. d4 · White · wp 53.8 to 53.2 · loss 0.5 · good**
The facts rank 1. e4 first (53.8%, cp 41), then 1. Nf3 (52.4%) and 1. d4 (52.2%). The facts record the purpose as preventing Black's idea with the e7 pawn, but do not say what that idea is.

**Ply 1 · 1... d5 · Black · wp 47.7 to 47.8 · loss 0.0 · good**
The top move is 1...Nf6 (47.7%, cp -25), and d5 sits second at 47.6%, a difference within rounding. The facts record the purpose as preventing White's idea with the e2 pawn, without naming it.

**Ply 2 · 2. Bf4 · White · wp 52.5 to 51.8 · loss 0.6 · good**
The top move is 2. c4 (52.5%, cp 27), with the line 2...e6 3. Nc3 Nf6 4. Bg5 c5 5. cxd5 cxd4. Bf4 is listed at 50.9%, and the facts record its purpose as preventing Black's idea with the c7 pawn.

**Ply 3 · 2... Nf6 · Black · wp 48.6 to 48.5 · loss 0.1 · good**
The top move is 2...c5 (48.6%, cp -15), with 2...Nf6 second at 48.5%. The facts give the reply line 3. e3 e6 4. Nf3 c5 5. Be2 Qb6 6. O-O and record the purpose as preventing White's idea with the c2 pawn.

**Ply 4 · 3. Nf3 · White · wp 51.6 to 51.1 · loss 0.5 · good**
The top move is 3. Nd2 (51.6%, cp 17), with 3. e3 at 51.4%. The facts give no purpose or threat for Nf3, so they do not say why it was chosen. The reply line is 3...c5.

**Ply 5 · 3... Bg4 · Black · wp 48.2 to 45.0 · loss 3.1 · good**
The top three are 3...c5 (48.2%), 3...e6 (48.1%) and 3...Bf5 (47.4%). Bg4 is not among them and leaves Black at 45.0%, but the 3.1-point loss is under the inaccuracy band. The facts record the purpose as preventing White's idea with the c2 pawn, without naming it.

**Ply 6 · 4. Nbd2 · White · wp 54.5 to 51.7 · loss 2.8 · good**
The top move is 4. Ne5 (54.5%, cp 49), which the facts give with no reply. Nc3 (52.5%) and Nbd2 (51.9%) are the other listed moves, so the played Nbd2 costs 2.8 points. The reply line is 4...Bxf3 5. Nxf3.

**Ply 7 · 4... e6 · Black · wp 48.1 to 48.4 · loss 0.0 · best**
This is the top-listed move (cp -21), and the facts' continuation is 5. e3 Bd6 6. h3 Bh5 7. Bxd6 Qxd6 8. c4. The facts record the purpose as preventing the knight on f3 idea without describing it.

**Ply 8 · 5. e3 · White · wp 52.8 to 51.8 · loss 0.9 · good**
The top move is 5. Ne5 (52.8%, cp 30), with 5. c3 (52.1%) next and the played e3 third at 51.4%. The facts give no purpose or threat for e3. The reply line is 5...Bd6 6. h3 Bh5 7. Bxd6 Qxd6 8. c4.

**Ply 9 · 5... Bd6 · Black · wp 48.7 to 47.8 · loss 0.9 · best**
This is the top-listed move (cp -14), with 5...Nbd7 (48.2%) and 5...c5 (47.4%) behind it. The facts list Bd6 at 48.7%, but record the position after it as 47.8%, so the two figures disagree by 0.9. The facts' purpose is preventing White's idea with the c2 pawn, and the reply line is 6. Bxd6 Qxd6 7. c4 Bxf3 8. Nxf3 Qb4+ 9. Qd2.

**Ply 10 · 6. Bg3 · White · wp 51.8 to 48.9 · loss 2.9 · good**
The top move is 6. Bxd6 (51.8%, cp 20), which the facts continue with 6...Qxd6 7. c4 O-O 8. Qb3 c5. Bg3 is listed third at 50.7%, and the facts record its purpose as preventing a threat against the bishop on f4.

**Ply 11 · 6... O-O · Black · wp 50.7 to 50.3 · loss 0.5 · good**
The top move is 6...Bxg3 (50.7%, cp 8), with O-O second at 50.0%. The facts give the reply line 7. Be2 Bxf3 8. gxf3 c5 and record the purpose as preventing White's idea with the c2 pawn.

**Ply 12 · 7. Bd3 · White · wp 50.6 to 47.5 · loss 3.0 · good**
The top move is 7. Be2 (50.6%, cp 6), and c4 (49.7%) and c3 (49.0%) follow. Bd3 is not among them and gives 47.5%, but the facts give no purpose for it. The facts' engine line is 7...Bxg3 8. hxg3 Nbd7 9. c4 dxc4 10. Nxc4.

**Ply 13 · 7... c5 · Black · wp 51.1 to 50.3 · loss 0.8 · good**
The top move is 7...h6 (51.1%, cp 12), with 7...Bxg3 at 50.8% and the played c5 third at 50.6%. The facts record the purpose as preventing White's idea with the c2 pawn. The engine line is 8. dxc5 Bxc5 9. O-O Nc6 10. c4 Rc8.

**Ply 14 · 8. c4 · White · wp 48.7 to 37.1 · loss 11.6 · mistake**
The top move is 8. dxc5 (48.7%, cp -14), with the line 8...Bxc5 9. O-O Bd6 10. Bxd6 Qxd6 11. c4 Nc6. Bxd6 (47.8%) and c3 (47.5%) are the other listed moves. The facts say the c5 pawn is defended only by the bishop on d6. The engine line after c4 is 8...cxd4 9. exd4 Nc6 10. Bxd6 Qxd6 11. c5, and the facts rank 8...cxd4 as Black's best reply to c4 (see ply 15).

**Ply 15 · 8... Nc6 · Black · wp 61.2 to 50.5 · loss 10.8 · missed win (mistake band)**
Black stood at 61.2%, and the top move 8...cxd4 (61.2%, cp 124) would have kept that level, followed by 9. exd4 dxc4 10. Nxc4 Bb4+. The next listed moves are 8...Bxg3 (59.8%) and 8...Bxf3 (57.1%). The facts give Nc6 no purpose, so they do not say why it was chosen; they record a pressure line for the other side, 9. dxc5 Bxc5.

---

## Moves 9 to 16 (plies 16 to 31)

**Ply 16 · 9. O-O · White · wp 48.8 to 33.8 · loss 15.0 · blunder**
The top move is 9. dxc5 (48.8%, cp -13), with the engine line 9...Bxf3 10. gxf3 Bxc5 11. Qe2 Be7 12. Rd1 Qb6. Bxd6 (47.1%) and cxd5 (46.4%) follow, and the O-O move costs 15.0 points. The facts record the c5 pawn as defended only by the bishop on d6, and their reply line is 9...cxd4 10. exd4 Nxd4 11. Qa4 dxc4 12. Qxc4.

**Ply 17 · 9... Bxg3 · Black · wp 66.2 to 66.3 · loss 0.0 · good**
The top move is 9...cxd4 (66.2%, cp 182), with Bxg3 second at 65.2%. The facts record the purpose as preventing the threat against the pawn on d5, which is 10. cxd5 if Black passes. The facts also say the knight on d2 has to guard both f3 and c4.

**Ply 18 · 10. hxg3 · White · wp 34.8 to 34.5 · loss 0.3 · best**
This is the top-listed move (cp -171). The alternatives are 10. fxg3 (30.7%, cp -221) and 10. cxd5 (22.9%, cp -330). The facts' engine line is 10...cxd4 11. exd4 Nxd4 12. Qa4 dxc4 13. Qxc4 Bxf3, and they record the material value as -3 after this move.

**Ply 19 · 10... cxd4 · Black · wp 66.4 to 65.8 · loss 0.6 · best**
This is the top-listed move (cp 185). The alternatives are 10...dxc4 (62.5%) and 10...Bxf3 (56.0%). The facts record the pawn on c5 as attacked and not defended, and the pressure if Black passes is 11. dxc5 d4. The engine line is 11. exd4 Nxd4 12. Qa4 dxc4 13. Qxc4 Bxf3 14. Nxf3.

**Ply 20 · 11. exd4 · White · wp 34.4 to 33.9 · loss 0.5 · best**
This is the top-listed move (cp -175). The alternatives are 11. cxd5 (33.4%) and 11. Re1 (32.8%). The facts record the purpose as preventing a threat against the e3 pawn, and the reply line is 11...Nxd4 12. Qa4 dxc4 13. Qxc4 Bxf3 14. Nxf3 Nxf3+.

**Ply 21 · 11... Nxd4 · Black · wp 65.2 to 66.2 · loss 0.0 · best**
This is the top-listed move (cp 170). The alternatives are 11...dxc4 (60.5%) and 11...Bxf3 (57.8%). The facts say the pawn on d4 is defended only by the knight on f3 after the exchange, and the engine line is 12. Qa4 dxc4 13. Qxc4 Bxf3 14. Nxf3 Nxf3+ 15. gxf3.

**Ply 22 · 12. c5 · White · wp 34.8 to 33.1 · loss 1.7 · good**
The top move is 12. Qa4 (34.8%, cp -170). Rc1 (33.1%) and Be2 (32.4%) follow, and the played c5 gives 33.1%. The facts record the purpose as preventing the threat against the c4 pawn, and the reply line is 12...Nc6 13. Qc2 Qc7 14. Qc3 a5 15. a3.

**Ply 23 · 12... Nxf3+ · Black · wp 68.5 to 57.0 · loss 11.6 · missed win (mistake band)**
Black stood at 68.5%. The top move is 12...Qa5 (68.5%, cp 211), with 12...Nc6 (67.5%) and 12...e5 (67.0%) next, and all three keep Black above 67%. The facts record the knight on d4 as attacked and not defended, but give no purpose for the check, so they do not say why the exchange was chosen.

**Ply 24 · 13. gxf3 · White · wp 42.2 to 42.6 · loss 0.0 · best**
This is the top-listed move (cp -85). The alternatives are 13. Nxf3 (32.5%) and 13. Qxf3 (10.2%), with 13. Qxf3 Bxf3 14. gxf3 as the facts' losing line. The facts record a material threat here: without the recapture, Black would lose the bishop on g4 (threat if passed: a check).

**Ply 25 · 13... Bh5 · Black · wp 57.3 to 57.7 · loss 0.0 · best**
This is the top-listed move (cp 80), with Bh3 (55.8%) and Bf5 (55.5%) behind it. The facts record the threat if Black passes as 14. fxg4 e5, which would cost the bishop on g4, and the purpose as preventing that threat. The reply line is 14. Qc2 e5 15. Kg2 Re8 16. Rh1 Bg6.

**Ply 26 · 14. Qa4 · White · wp 42.7 to 37.9 · loss 4.8 · good**
The top move is 14. Kg2 (42.7%, cp -80), with Qc2 (42.0%) and b4 (41.9%) next. The 4.8-point loss sits just under the inaccuracy band, so it is rated good. The facts give no purpose for Qa4, and the reply line is 14...Nd7.

**Ply 27 · 14... Qc7 · Black · wp 61.6 to 58.0 · loss 3.5 · good**
The top move is 14...Nd7 (61.6%, cp 128), with Qe7 (58.6%) and e5 (58.4%) behind it. Qc7 gives 58.0%, but its 3.5-point loss is under the 5-point threshold, so the missed-win rule does not apply. The facts record the purpose as preventing the opponent's rook on f1 idea and say the pawn on c5 has no defender, with the reply line 15. Rac1 e5.

**Ply 28 · 15. b4 · White · wp 42.1 to 41.3 · loss 0.9 · good**
The top move is 15. Rac1 (42.1%, cp -86), with Rfc1 (40.8%) and b4 (40.3%) listed next. The facts record the purpose as preventing the threat against the pawn on c5, which is attacked and not defended, and the pressure if Black passes is 15...Qxc5 16. Kg2 Qb6 17. Rac1 Rac8.

**Ply 29 · 15... a5 · Black · wp 59.1 to 59.4 · loss 0.0 · best**
This is the top-listed move (cp 100). The alternatives are 15...Nd7 (58.4%) and 15...a6 (57.6%). The facts record the b4 pawn as defended only by the queen on a4, which has to guard both b4 and d7, and the reply line is 16. Rfc1 axb4 17. Qxb4 Nd7.

**Ply 30 · 16. Rfb1 · White · wp 41.3 to 35.9 · loss 5.5 · inaccuracy**
The top move is 16. Rfc1 (41.3%, cp -95), with Kg2 (40.0%) and f4 (39.9%) behind it. The 5.5-point loss puts Rfb1 in the inaccuracy band. The facts give no purpose for the rook move, and their reply line is 16...Nd7 17. bxa5.

**Ply 31 · 16... axb4 · Black · wp 64.6 to 61.8 · loss 2.7 · good**
The top move is 16...Nd7 (64.6%, cp 163), with axb4 second at 62.9%. The facts record the purpose as preventing the opponent's idea with the queen on a4, and the threat if Black passes as losing the queen and a pawn. The reply line is 17. Qxb4 Nd7.

---

## Moves 17 to 24 (plies 32 to 47)

**Ply 32 · 17. Qxb4 · White · wp 37.0 to 38.5 · loss 0.0 · best**
This is the top-listed move (cp -144). Qb5 (30.0%) and Qc2 (27.3%) are the alternatives. The facts record the queen on a4 as attacked by the rook on a8, and the purpose as preventing that threat. The reply line is 17...Nd7 18. Qh4 Bg6 19. Bxg6 fxg6 20. Qb4.

**Ply 33 · 17... Rfc8 · Black · wp 62.9 to 56.0 · loss 6.8 · missed win (inaccuracy band)**
Black stood at 62.9%. The top move is 17...Nd7 (62.9%, cp 143), with h6 (60.7%) next and Rfc8 third in the list at 57.2%. The played move lets the position fall to 56.0%, below the 60% line. The facts record the purpose as preventing the opponent's idea with the pawn on a2, and the reply line is 18. Qxb7 Qxc5 19. a4 Qc3 20. Rc1 Qxc1+ 21. Rxc1.

**Ply 34 · 18. Qxb7 · White · wp 43.0 to 43.3 · loss 0.0 · best**
This is the top-listed move (cp -76). a4 (41.5%) and Kg2 (38.0%) are the alternatives. The facts record the purpose as preventing the opponent's idea with the knight on f6, and say the b7 pawn is defended only by the queen on c7. The reply line is 18...Qxc5 19. a4.

**Ply 35 · 18... Qxb7 · Black · wp 56.2 to 51.7 · loss 4.6 · good**
The top move is 18...Qxc5 (56.2%, cp 68), with Nd7 (54.4%) and Qa5 (53.5%) next. The played queen capture costs 4.6 points, under the inaccuracy band. The facts record the purpose as preventing a threat against the queen on c7, and the reply line is 19. Rxb7 Rxc5 20. a4 Ne8 21. Rb6 g5.

**Ply 36 · 19. Rxb7 · White · wp 48.5 to 48.6 · loss 0.0 · best**
This is the top-listed move (cp -16). Bxh7+ (19.0%, cp -394) and Kg2 (11.1%, cp -564) are far behind. The facts' reply line is 19...Rxc5 20. a4 Ne8 21. Rb6 g5 22. Nb3 Rc3, and they record material at -9 after this move.

**Ply 37 · 19... Rxc5 · Black · wp 50.7 to 51.7 · loss 0.0 · best**
This is the top-listed move (cp 8), with g5 and Kf8 (both 50.0%) behind it. The facts record the pawn on c5 as having no defender, which is the target of this capture, and the reply line is 20. a4.

**Ply 38 · 20. a4 · White · wp 48.8 to 48.5 · loss 0.3 · best**
This is the top-listed move (cp -13). Nb3 (45.2%) and Bf1 (45.0%) are the alternatives. The facts record the purpose as preventing the opponent's idea with the rook on c5, and the reply line is 20...Ne8 21. f4 Rca5 22. f5 exf5 23. Rb4.

**Ply 39 · 20... Ne8 · Black · wp 51.7 to 50.6 · loss 1.0 · best**
This is the top-listed move (cp 18). Kf8 (50.6%) and g5 (50.0%) follow. The facts record the purpose as preventing the opponent's idea with the pawn on a4, and the reply line is 21. Rb6 g5 22. Nb3 Rc3 23. Bf1 Nd6 24. a5.

**Ply 40 · 21. Rb6 · White · wp 47.9 to 48.7 · loss 0.0 · best**
This is the top-listed move (cp -23). f4 (47.4%) and Bf1 (47.1%) are the alternatives. The facts give no purpose or threat for Rb6, and the reply line is 21...g5 22. Nb3 Rc3 23. Be2 Nd6 24. a5.

**Ply 41 · 21... Bg6 · Black · wp 51.7 to 47.9 · loss 3.9 · good**
The top move is 21...g5 (51.7%, cp 19), with Kf8 (50.0%) and h6 (48.9%) behind it. The 3.9-point loss is under the inaccuracy band. The facts record a material threat here: Bxd3 would win the bishop on d3, and the purpose as preventing the opponent's idea with the pawn on f3. The facts' reply line begins 22. Nb3, but the game went 22. Bxg6.

**Ply 42 · 22. Bxg6 · White · wp 52.3 to 50.0 · loss 2.3 · good**
The top move is 22. Nb3 (52.3%, cp 25). Bxg6 is tied with Bb5 at 50.0% (cp 0). The facts record the bishop on d3 as attacked and not defended, and the threat if White passes as 22...Bxd3 23. Nb3, which would cost 3 points. The purpose is listed as preventing that threat, and the reply line is 22...hxg6 23. Nb3 Rc7 24. a5 Nf6 25. Nd4 Nd7.

**Ply 43 · 22... hxg6 · Black · wp 50.0 to 50.0 · loss 0.0 · best**
This is the top-listed move (cp 0). fxg6 (43.2%) and h5 (19.4%) are the alternatives. The facts record the bishop on g6 as having no defender, and the threat if Black passes as 23. Bd3 g5.

**Ply 44 · 23. Nb3 · White · wp 50.0 to 50.0 · loss 0.0 · best**
This is the top-listed move (cp 0). f4 (45.3%) and Kg2 (41.3%) follow. The facts record a material threat: the knight on b3 attacks the rook on c5, so Black would lose a rook, and the purpose is listed as preventing that rook's idea.

**Ply 45 · 23... Rc7 · Black · wp 50.0 to 50.1 · loss 0.0 · best**
This is the top-listed move (cp 0), with Rcc8 and Rc3 also at 50.0%. The rook on c5 is the piece under the Nxc5 threat, and Rc7 moves it out of that attack. The reply line is 24. a5 Nf6 25. Nd4 Nd7 26. Rd6 Nc5 27. Rb6.

**Ply 46 · 24. a5 · White · wp 50.0 to 50.0 · loss 0.0 · best**
This is the top-listed move (cp 0). f4 (44.9%) and Kg2 (44.7%) follow. The facts give no purpose or threat for a5, and the reply line is 24...Nf6 25. Nd4 Nd7 26. Rd6 Nc5 27. Rb6.

**Ply 47 · 24... Rca7 · Black · wp 50.0 to 48.4 · loss 1.6 · good**
The top move is 24...Nf6 (50.0%, cp 0), with Kf8 and g5 also at 50.0%. Rca7 gives 48.4%, a 1.6-point loss. The facts record the purpose as preventing the opponent's idea with the pawn on a5, and the reply line is 25. f4 Nc7.

---

## Moves 25 to 32 (plies 48 to 63)

**Ply 48 · 25. a6 · White · wp 51.1 to 50.0 · loss 1.1 · good**
The top move is 25. f4 (51.1%, cp 12), with Kg2 and a6 both at 50.0%. The facts record the purpose as preventing the knight on e8 idea, and the reply line is 25...g5 26. Kg2 Kf8 27. Nc5 Ke7 28. Nd3.

**Ply 49 · 25... Nc7 · Black · wp 50.1 to 50.0 · loss 0.1 · good**
The top move is 25...g5 (50.1%, cp 1), with Nc7 second at 50.0% (cp 0). The facts record the purpose as preventing the opponent's idea with the pawn on f3, and the reply line is 26. Nc5 g5 27. Kg2 Kf8 28. Kh3 Ke7.

**Ply 50 · 26. Nc5 · White · wp 50.0 to 50.0 · loss 0.0 · best**
This is the top-listed move (cp 0). f4 (35.8%, cp -159) and Rc6 (32.5%, cp -199) are far worse. The facts record the purpose as preventing the threat against the pawn on a6, and the pressure if White passes is 26...Rxa6 27. Raxa6 Nxa6 28. f4 Kf8.

**Ply 51 · 26... d4 · Black · wp 50.0 to 47.0 · loss 3.0 · good**
The top move is 26...g5 (50.0%, cp 0), with e5 (47.3%) and Kf8 (47.1%) next. The 3.0-point loss is under the inaccuracy band. The facts record the purpose as preventing the opponent's idea with the pawn on f3, and the reply line is 27. Ra5 Kf8.

**Ply 52 · 27. Kg2 · White · wp 53.3 to 53.2 · loss 0.1 · good**
The top move is 27. Ra5 (53.3%, cp 36), with Ra2 (52.9%) and Ra4 (52.7%) behind it. The facts record the purpose as preventing Black's knight on c7 idea, and the reply line is 27...g5 28. Ra5 Kh7 29. Kf1 Kg6 30. Ra4.

**Ply 53 · 27... d3 · Black · wp 47.8 to 47.1 · loss 0.6 · good**
The top move is 27...Nd5 (47.8%, cp -24), with g5 (47.2%) and Kf8 (47.1%) next. The facts record the purpose as preventing the opponent's idea with the pawn on f3, and the reply line is 28. Kf1.

**Ply 54 · 28. Rb7 · White · wp 53.0 to 50.0 · loss 3.0 · good**
The top move is 28. Kf1 (53.0%, cp 33), with Rd6 (51.8%) and Nxd3 (49.5%) next. The facts give no purpose or threat for Rb7, so they do not say why it was chosen. The reply line is 28...d2.

**Ply 55 · 28... Rxb7 · Black · wp 51.1 to 20.7 · loss 30.4 · blunder**
The top move is 28...d2 (51.1%, cp 12), with Nxa6 (50.0%) and g5 (48.5%) next. Rxb7 drops Black to 20.7%, the largest loss in the game, and the facts record the pawn on d3 and the knight on c7 as both attacked and undefended before the move. The facts' best alternatives are 28...d2 29. Ne4 e5 30. Nxd2 f6 and 28...Nxa6 29. Rxa7 Rxa7 30. Nxd3. The line after Rxb7 is 29. axb7 Rb8 30. Rd1 Na6 31. Nxa6 Rxb7.

**Ply 56 · 29. axb7 · White · wp 79.7 to 83.0 · loss 0.0 · best**
This is the top-listed move (cp 372). Nxb7 (48.2%) and Nxd3 (13.0%) are far worse. The facts record the threat as Black giving a rook for a pawn against the rook on a8, and the purpose as preventing the opponent's idea with the rook on b7. The reply line is 29...Rb8 30. Kf1 g5 31. Ke1 g6 32. Kd2.

**Ply 57 · 29... Rb8 · Black · wp 19.6 to 19.4 · loss 0.2 · best**
This is the top-listed move (cp -383), with Re8 (13.6%) and Rd8 (12.6%) behind it. The facts record the threat if Black passes as 30. Rxa8+, which would cost a rook for a pawn, and the purpose as preventing that threat. The reply line is 30. Rd1 g5 31. Rxd3 Na6 32. Nxa6 Rxb7.

**Ply 58 · 30. Kf1 · White · wp 80.6 to 83.3 · loss 0.0 · best**
This is the top-listed move (cp 387). Rd1 (79.0%) and Ra3 (78.9%) follow. The facts record the threat as Black giving a rook for a pawn, and the purpose as preventing the opponent's idea with the pawn on g6. The reply line is 30...f5 31. Rb1 d2 32. Ke2 Rd8 33. Kd1, but Black played 30...f6.

**Ply 59 · 30... f6 · Black · wp 17.9 to 19.7 · loss 0.0 · good**
The top move is 30...d2 (17.9%, cp -414), with f5 (17.7%) and Rd8 (17.6%) next. The position after f6 (19.7%) is higher than the listed value of every move in the facts' list, so the list and the after-value disagree. The facts record the pawn on d3 as attacked and not defended, and the reply line is 31. Rd1 e5 32. Rxd3 Ne6 33. Nxe6 Rxb7.

**Ply 60 · 31. Rb1 · White · wp 84.6 to 84.3 · loss 0.3 · best**
This is the top-listed move (cp 463). Rd1 (80.6%) and Ra3 (78.4%) follow. The facts record a material threat in which Black would lose a rook, and the purpose as preventing the opponent's idea with the king on g8. The reply line is 31...d2 32. Ke2 e5 33. Kxd2 Kf7 34. Nd7.

**Ply 61 · 31... Kf7 · Black · wp 14.7 to 13.6 · loss 1.0 · good**
The top move is 31...e5 (14.7%, cp -478), with d2 (14.9%, cp -473) and g5 (13.1%) listed. The facts record the knight on c5 as having to guard both b7 and e6, and the pawn on d3 as attacked and not defended. The reply line is 32. Nd7 Rh8 33. b8=Q Rxb8 34. Nxb8 Ke7.

**Ply 62 · 32. Nd7 · White · wp 85.8 to 86.3 · loss 0.0 · best**
This is the top-listed move (cp 488). Rb6 (82.4%) and f4 (80.4%) follow. The facts record a material threat in which Black would lose a rook and a pawn, and the purpose as preventing the opponent's idea with the king on f7. The reply line is 32...Rh8 33. b8=Q Rxb8 34. Nxb8 Nd5 35. Rb7+.

**Ply 63 · 32... Na6 · Black · wp 14.0 to 9.9 · loss 4.1 · good**
The top move is 32...Rh8 (14.0%, cp -492), with Rd8 (14.0%) and Re8 (13.7%) next. The 4.1-point loss is under the inaccuracy band. The facts record the rook on b8 as attacked by the knight on d7, and the reply line is 33. Nxb8 Nxb8 34. Rd1 Ke7 35. Rxd3 e5.

---

## Moves 33 to 40 (plies 64 to 79)

**Ply 64 · 33. Nxb8 · White · wp 90.3 to 90.9 · loss 0.0 · best**
This is the top-listed move (cp 605). Ke1 (79.1%) and f4 (51.7%) are the alternatives. The facts record a material threat in which Black would lose the knight on a6, and the purpose as preventing the opponent's idea with the rook on b8. The reply line is 33...Nxb8 34. Rc1 Ke7 35. Rc8 Kd6 36. Ke1.

**Ply 65 · 33... Nxb8 · Black · wp 9.1 to 9.7 · loss 0.0 · best**
This is the top-listed move (cp -624). Nc5 (7.6%) and Nc7 (7.1%) follow. The facts record the threat if Black passes as 34. Nxa6, which would cost a knight, and the purpose as preventing that threat. The reply line is 34. Rd1 e5 35. Rxd3 Ke7 36. Rc3 Kd7.

**Ply 66 · 34. Ra1 · White · wp 90.4 to 90.5 · loss 0.0 · good**
The top move is 34. Rc1 (90.4%, cp 609). Rb3 (90.3%) and Rd1 (89.9%) follow. The played Ra1 is 0.1 above Rc1 on the facts' numbers, within rounding, but it is not the listed top move. The facts record the purpose as preventing the opponent's idea with the pawn on e6, and the reply line is 34...Ke7 35. Ke1 Kd6 36. Rc1 e5 37. Kd2.

**Ply 67 · 34... Ke7 · Black · wp 9.8 to 9.6 · loss 0.2 · good**
The top move is 34...g5 (9.8%, cp -603), with e5 (9.6%) and f5 (9.5%) next. The facts record the purpose as preventing the rook on a1 idea, and the reply line is 35. Ra4 Kd6 36. Rc4 e5 37. Rc8 Na6.

**Ply 68 · 35. Ra8 · White · wp 90.7 to 90.8 · loss 0.0 · best**
This is the top-listed move (cp 620). Ra4 (90.4%) and Ra3 (90.3%) follow. The facts record a material threat in which Black would lose the knight on b8, and the purpose as preventing the king on e7 idea. The reply line is 35...Kd7 36. Rxb8 Kc7 37. Rg8 Kxb7 38. Ke1.

**Ply 69 · 35... Nc6 · Black · wp 9.3 to 8.0 · loss 1.4 · good**
The top move is 35...Kd7 (9.3%, cp -618), with Kd6 (9.3%) and Nd7 (9.2%) next. The facts record the threat if Black passes as 36. Rxb8, which would cost the knight, and the purpose as preventing that threat. The reply line is 36. Ke1 Kf7 37. Rc8 Nd4 38. Rc7+ Kg8.

**Ply 70 · 36. Rc8 · White · wp 93.1 to 93.7 · loss 0.0 · best**
This is the top-listed move (cp 706). Ke1 (90.7%) and b8=Q (88.5%) follow. The facts record a material threat in which Black would lose a knight and a pawn, and the purpose as preventing the king on e7 idea. The reply line is 36...Kd7 37. Rxc6 Kxc6 38. b8=Q Kd7 39. Qf8 e5.

**Ply 71 · 36... Kd7 · Black · wp 6.0 to 6.7 · loss 0.0 · good**
The facts list 36...Kd6 first (6.0%, cp -745), with Kd7 second at 6.7% (cp -716) and d2 third at 5.9%. Kd7 has the highest win % of the three, so the facts' ordering is not a win-% ranking here. The facts record the threat if Black passes as 37. Rxc6, which would cost a knight and a pawn, and the reply line is 37. Rxc6 Kxc6 38. b8=Q g5 39. Ke1 g4 40. Kd2.

**Ply 72 · 37. Rxc6 · White · wp 92.9 to 94.3 · loss 0.0 · best**
This is the top-listed move (cp 697). f4 (90.9%) and Ke1 (90.6%) follow. The facts record the purpose as preventing the opponent's idea with the knight on c6, and the reply line is 37...Kxc6 38. b8=Q g5 39. Ke1 g4 40. Kd2.

**Ply 73 · 37... Kxc6 · Black · wp 6.6 to 5.9 · loss 0.6 · best**
This is the top-listed move (cp -721). d2 (6.1%) and e5 (2.5%) follow. The facts record the threat if Black passes as 38. Rc3, which would win the pawn on d3, and the purpose as preventing the rook on c6 idea. The reply line is 38. b8=Q g5 39. Ke1 g4 40. Qe8+ Kd6.

**Ply 74 · 38. b8=Q · White · wp 93.7 to 94.0 · loss 0.0 · best**
This is the top-listed move (cp 733). b8=R (88.9%) and b8=B (77.8%) follow. The facts record the pawn on b7 as attacked and not defended, and the purpose as preventing the threat against that pawn. The reply line is 38...g5 39. Qc8+ Kd5 40. Ke1 g4 41. fxg4.

**Ply 75 · 38... Kd5 · Black · wp 6.6 to 4.9 · loss 1.7 · good**
The top move is 38...e5 (6.6%, cp -721), with Kd7 (6.5%) and g5 (6.2%) next. The facts record the purpose as preventing a dangerous check, and the reply line is 39. Qd8+ Kc5 40. Qc7+ Kb5 41. Ke1 g5.

**Ply 76 · 39. Qb5+ · White · wp 94.1 to 93.8 · loss 0.3 · good**
The top move is 39. Qd8+ (94.1%, cp 754), with Qa8+ (94.1%) and Qc7 (93.9%) next. The facts record the pawn on d3 as having no defender, and the reply line is 39...Kd6 40. Qe8 g5 41. Qd8+ Ke5 42. Qxd3. The facts give no purpose for Qb5+.

**Ply 77 · 39... Kd4 · Black · wp 6.3 to 4.8 · loss 1.5 · good**
The top move is 39...Kd6 (6.3%, cp -734), with Kd4 second at 5.4%. The facts record the threat as a check and the pawn on d3 as attacked and not defended. The reply line is 40. Qc6 e5 41. Ke1 g5 42. Kd2 g4.

**Ply 78 · 40. Qd7+ · White · wp 94.6 to 97.1 · loss 0.0 · good**
The top move is 40. Qc6 (94.6%, cp 778), with Ke1 (94.6%) and Qd7+ (94.2%) also listed. The facts record the pawn on e6 as having no defender and the Black king on d4 as having one flight square, c3, and the reply line is 40...Kc3 41. Ke1 e5 42. Qc6+ Kd4 43. Kd2. The after-value of 97.1% is higher than the listed value.

**Ply 79 · 40... Kc3 · Black · wp 2.5 to 0.0 · loss 2.5 · good**
The facts' first-listed move is 40...Ke5 (2.5%, cp -1177), with Kc5 (3.4%) and Kc3 (4.2%, cp -851) following, so the list order is not a win-% ranking. The played Kc3 leaves Black at 0.0%. The facts record the pawns on e6 and g7 as attacked and undefended, and the reply line is 41. Ke1 g5 42. Qc6+ Kd4 43. Qd6+ Kc4.

---

## Moves 41 to 48 (plies 80 to 94)

**Ply 80 · 41. Ke1 · White · wp 100.0 to 100.0 · loss 0.0 · best**
This is the top-listed move (mate in 21 for White). Qc8+ and Qc6+ (both mate in 22) follow. The facts record the threat as Black losing 2 pawns, through the pawn on e6, and the reply line is 41...e5 42. Qd5 d2+ 43. Ke2 d1=Q+ 44. Kxd1 Kb4.

**Ply 81 · 41... Kc2 · Black · wp 0.0 to 0.0 · loss 0.0 · good**
The position is already lost, and the win % is 0.0 before and after. The facts' top three (d2+, g5, f5) are each listed as mate in 18 for White, and Kc2 is not among them, so the facts give no mate length for it. The reply line is 42. Qc7+ Kb2 43. Kd2 Kb3 44. Qc5 e5.

**Ply 82 · 42. Qc6+ · White · wp 100.0 to 100.0 · loss 0.0 · best**
This is the top-listed move (mate in 6). Qc7+ and Qc8+ (both mate in 6) follow. The facts record the pawn on d3 as defended only by the king on c2, and the reply line is 42...Kb3 43. Kd2 Kb4 44. Kxd3 e5 45. Qb6+ Ka3.

**Ply 83 · 42... Kb2 · Black · wp 0.0 to 0.0 · loss 0.0 · good**
The top move is 42...Kb3 (mate in 5 for White, the longest resistance), and Kb2 is second, at mate in 4. The facts show Kb2 bringing mate one move sooner, though the win % is unchanged at 0.0. The reply line is 43. Kd2 f5 44. Qb5+ Ka2 45. Kc3 d2.

**Ply 84 · 43. Kd2 · White · wp 100.0 to 100.0 · loss 0.0 · best**
This is the top-listed move (mate in 4). Qc4 and Qc5 (both mate in 5) follow. The reply line is 43...Ka1 44. Qb5 f5 45. Kc3 d2 46. Qb2#.

**Ply 85 · 43... e5 · Black · wp 0.0 to 0.0 · loss 0.0 · best**
This move is not in the facts' list. The top three moves (f5, Ka1, g5) are each listed as mate in 3, and the played line 44. Qb5+ Ka2 45. Kc3 d2 46. Qb2# also mates on move 46, the same as the top line, so it is rated best on the facts' numbers. The facts record the pawns on d3 and e6 as attacked and undefended.

**Ply 86 · 44. Qc3+ · White · wp 100.0 to 100.0 · loss 0.0 · good**
The top move is 44. Qb5+ (mate in 3, mating on move 46 in its line 44...Ka3 45. Kc3 g5 46. Qb3#). The played line 44...Ka2 45. Qb4 e4 46. Kc3 exf3 47. Qb2# mates one move later, on move 47. The win % is unchanged, so the move is rated good.

**Ply 87 · 44... Kb1 · Black · wp 0.0 to 0.0 · loss 0.0 · best**
The facts' top move is 44...Ka2 (mate in 3), and Kb1 is second at the same mate distance. The reply line 45. Qb3+ Ka1 46. Kc3 g5 47. Qb2# mates on move 47, the same as the top line, so it is rated best.

**Ply 88 · 45. Qxd3+ · White · wp 100.0 to 100.0 · loss 0.0 · good**
The top move is 45. Qb3+ (mate in 3, mating on move 47 in its line 45...Ka1 46. Kc3 d2 47. Qb2#). The played line 45...Kb2 46. Qb5+ Ka1 47. Kc2 e4 48. Qb2# mates on move 48, one move later.

**Ply 89 · 45... Ka1 · Black · wp 0.0 to 0.0 · loss 0.0 · good**
The top move is 45...Kb2 (mate in 3). Ka1 and Ka2 (both mate in 2) hasten the end, and the facts' line 46. Kc2 Ka2 47. Qa6# gives mate on move 47. The win % is unchanged at 0.0.

**Ply 90 · 46. Kc2 · White · wp 100.0 to 100.0 · loss 0.0 · best**
This is the top-listed move (mate in 2). Qb5 and Qb3 (both mate in 3) follow. The reply line is 46...Ka2 47. Qa6#.

**Ply 91 · 46... Ka2 · Black · wp 0.0 to 0.0 · loss 0.0 · best**
This is the top-listed move (mate in 1 for White). The facts' line is 47. Qa6#.

**Ply 92 · 47. Qb3+ · White · wp 100.0 to 100.0 · loss 0.0 · good**
The top move is 47. Qa6# (mate in 1), with Qb5 and Qe3 (both mate in 2) listed next. The played Qb3+ is not mate, and its line 47...Ka1 48. Qb1# mates one move later. The win % is unchanged, so the move is rated good.

**Ply 93 · 47... Ka1 · Black · wp 0.0 to 0.0 · loss 0.0 · best**
This is the only move listed for Black (mate in 1 for White). The facts' line is 48. Qb1#.

**Ply 94 · 48. Qb2# · White · wp 100.0 to 100.0 · loss 0.0 · best**
Mate. The facts list Qb1#, Qb2# and Qa3# as three equal mates in 1, with Qb1# first, so the played mate ties the top move.

---

## Summary

**Three largest swings (by the facts' loss field)**
1. Ply 55, 28... Rxb7 (Black): 51.1% to 20.7%, a loss of 30.4 points, the largest in the game.
2. Ply 16, 9. O-O (White): 48.8% to 33.8%, a loss of 15.0 points.
3. Tied at 11.6 points: ply 14, 8. c4 (White, 48.7% to 37.1%) and ply 23, 12... Nxf3+ (Black, 68.5% to 57.0%).

**Verdict counts (95 plies)**
- best: 42
- good: 46
- inaccuracy: 1 (ply 30, 16. Rfb1)
- mistake: 1 (ply 14, 8. c4)
- blunder: 2 (ply 16, 9. O-O; ply 55, 28... Rxb7)
- missed win: 3 (ply 15, 8... Nc6; ply 23, 12... Nxf3+; ply 33, 17... Rfc8)
- Total: 95
