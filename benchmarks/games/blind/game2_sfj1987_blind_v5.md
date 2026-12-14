# Blind move-by-move analysis: Netognos (White) vs SFJ1987 (Black), 2026-12-09, 1-0

Source: /home/claude/blind_run2/facts.json only. The SAN list and result come from game.pgn. Ply 0 is 1. e4; there are 129 plies (0-128).

Method notes:
- Win % is the mover's win % before and after the move (wp_before, wp_after). Loss = wp_before minus wp_after.
- Verdicts: **best** means the played move is the first-listed engine move. **good** means any other move with a loss under 5 points. **inaccuracy** is a loss of 5 to under 10, **mistake** 10 to under 15, **blunder** 15 or more.
- **Missed win** is applied when the mover was at 65% or more before the move, the engine's top line kept at least 65%, and the played move left the mover under 50%.
- The "best" candidate percentages below are the values the facts record for those moves after they are played.
- Headers group eight full moves each.

## Moves 1-8 (plies 0-15)

**Ply 0 | 1. e4 (White) | 53.8 → 52.9 (−0.9) | best**
The top-listed move, at 53.8%, ahead of Nf3 (52.4%) and d4 (52.2%). The facts give its purpose as preventing Black's idea with the pawn on e7, and note that Black's king on e8 has no flight square.

**Ply 1 | 1... c6 (Black) | 47.0 → 45.7 (−1.3) | good**
The facts rank e6 first (47.0%), with e5 (46.8%) and c5 (46.3%) close behind. The facts give no purpose for c6, so the reason for the 1.3-point loss is not stated.

**Ply 2 | 2. d4 (White) | 54.0 → 52.7 (−1.4) | best**
Top-listed at 54.0%, ahead of c3 (52.7%) and Nf3 (52.5%). The facts give no purpose, so the reason d4 is preferred is not stated beyond the evaluation.

**Ply 3 | 2... d5 (Black) | 45.6 → 46.4 (+0.8) | best**
The top-listed move, and it gains 0.8 points. The facts' purpose label is preventing White's idea with the knight on b1.

**Ply 4 | 3. Nc3 (White) | 54.5 → 53.9 (−0.6) | good**
The top move is e5 (54.5%); Nd2 (53.8%) and Nc3 (53.6%) follow. The facts flag the pawn on e4 as attacked and not defended at this point, but they give no purpose for Nc3.

**Ply 5 | 3... dxe4 (Black) | 47.1 → 47.1 (0.0) | best**
The top-listed move, level with the played result. The alternatives h6 (43.7%) and a6 (43.0%) are lower. The facts give the purpose as preventing White's idea with the pawn on e4 and note the pawn on e4 is defended only by the knight on c3.

**Ply 6 | 4. Nxe4 (White) | 52.5 → 53.2 (+0.7) | best**
The top move at 52.5%, ahead of Nge2 (50.8%) and h3 (46.9%). The facts note that Black's pawn on e4 had no defender and had to guard both d3 and f3, so the capture takes a pawn that could not hold both squares.

**Ply 7 | 4... Nf6 (Black) | 47.2 → 46.1 (−1.1) | good**
The top move is Bf5 (47.2%), and Nf6 is second on the list at 47.1%. The facts record Nf6 as a threat to White's knight on e4 (White would lose a knight) and as preventing White's idea with the bishop on f1.

**Ply 8 | 5. Qe2 (White) | 53.4 → 39.6 (−13.8) | mistake**
The top move is Nxf6+ (53.4%, followed by exf6 and Nf3), with Qd3 (51.7%) and Nc3 (50.6%) next; Qe2 is not in the top three. The facts show the knight on e4 as attacked and not defended, and say Black's Nxe4 would win a knight if White passed, so Qe2 is recorded as meant to prevent that threat. The engine's top line instead trades on f6 first. Black's reply in the game is e6 (ply 9), and the facts' top reply for Black at that point is Qxd4 against the d4 pawn.

**Ply 9 | 5... e6 (Black) | 60.1 → 38.9 (−21.2) | blunder**
The top move is Qxd4 (60.1%, cp 111), taking the d4 pawn that the facts list as having no defender; the engine line is Nxf6+ Qxf6 and g3. Nxe4 (49.0%) and Be6 (48.2%) are the other candidates, both well below. The facts' purpose for e6 is the generic "prevents the opponent's idea with the knight on g1", which does not explain a 21-point drop, so the facts do not say why e6 is so much weaker.

**Ply 10 | 6. Bg5 (White) | 60.3 → 46.5 (−13.7) | mistake**
The top move is Nxf6+ (60.3%, then Qxf6 and Nf3), with Nf3 (57.1%) and c3 (53.9%) next. The facts list the d4 pawn as attacked and not defended at this point, and show Qxd4 with a pressure line (7.Nxf6+) if White passes. Bg5 neither trades on f6 nor deals with the d4 pawn, and the facts give no purpose for it.

**Ply 11 | 6... Be7 (Black) | 53.6 → 43.3 (−10.3) | mistake**
The top move is Qxd4 (53.6%, cp 39), with 7.Nxf6+ gxf6 and 8.c3 Qd8 as the engine line. Qb6 (47.4%) and Nbd7 (45.1%) are lower. The facts flag the d4 pawn as having no defender, so Be7 gives up that capture; the purpose field is the generic "prevents the opponent's idea with the knight on g1", which does not explain the drop.

**Ply 12 | 7. Nf3 (White) | 57.3 → 40.5 (−16.9) | blunder**
The top move is Nxf6+ (57.3%, cp 80), with O-O-O (57.0%) and Bxf6 (54.8%) next. After Nf3 the facts show Black's pressure line 7...Nxe4, which is the capture of White's knight on e4. The facts give no purpose for Nf3, so the reason it is so much weaker than the top line is not stated beyond the listed line.

**Ply 13 | 7... Nxe4 (Black) | 60.1 → 59.7 (−0.4) | best**
The top-listed move, at 60.1%, cp 111. The facts give the purpose as a threat to the bishop on g5 (White would lose a bishop) and as preventing the threat against the knight on f6. The alternatives Nbd7 (43.0%) and b6 (42.1%) are much lower.

**Ply 14 | 8. Bxe7 (White) | 40.5 → 39.8 (−0.6) | best**
The top-listed move at 40.5%. The alternatives Qxe4 (20.3%) and h4 (18.7%) are far lower. The facts give the purpose as a threat to the queen on d8 and as preventing the threat against the bishop on g5.

**Ply 15 | 8... Qxe7 (Black) | 58.4 → 59.7 (0.0) | best**
The top-listed move, although the recorded win % after it (59.7%) is above the listed 58.4%. The facts give the purpose as preventing the threat against the queen on d8 (Bxd8). Qa5+ (50.8%) and Kxe7 (36.4%) are lower.

**Ply 16 | 9. Qxe4 (White) | 40.9 → 40.7 (−0.2) | best**
The top move at 40.9%. The facts give the purpose as preventing Black's idea with the knight on e4. O-O-O (20.9%) and g4 (19.3%) are far lower.

## Moves 9-16 (plies 16-31)

**Ply 17 | 9... Nd7 (Black) | 59.8 → 43.5 (−16.3) | blunder**
The top move is Qb4+ (59.8%, cp 108), giving check and then winning the b2 pawn in the engine line (10.Nd2 Qxb2). The facts flag the b2 pawn as having no defender and the a2 pawn as defended only by the rook on a1. b6 (43.5%) and Nd7 (42.5%) are the listed alternatives, and the facts' purpose for Nd7 is a pawn-loss threat with no further detail.

**Ply 18 | 10. Bd3 (White) | 57.4 → 51.2 (−6.2) | inaccuracy**
The top move is O-O-O (57.4%, cp 81), followed by a3 (56.4%) and c3 (55.6%). The facts record a threat if White passes: Qb4+ followed by Qxb2, which loses two pawns. The facts give no purpose for Bd3, so the reason it fails to meet that threat is not stated.

**Ply 19 | 10... Nf6 (Black) | 47.6 → 45.3 (−2.3) | good**
The top move is Qb4+ (47.6%, cp −26). The facts give Nf6 the purpose of threatening the queen on e4 (White would give a queen and two pawns for a knight). The alternative a5 (40.2%) is much lower, and the facts note the b2 pawn has no defender.

**Ply 20 | 11. Qe2 (White) | 55.0 → 54.7 (−0.4) | best**
The top move at 55.0%, ahead of Qh4 (52.8%) and Qe5 (50.0%). The facts note the queen on e4 is attacked by the knight on f6, and give the purpose as preventing the threat against that queen.

**Ply 21 | 11... Nd5 (Black) | 45.6 → 43.7 (−1.9) | good**
The top-listed move is c5 (45.6%), although Bd7 is listed at a higher 46.3%, so the list order is inconsistent. The facts give the purpose as preventing White's idea with the knight on f3, but no further reason for the 1.9-point loss.

**Ply 22 | 12. Qe5 (White) | 57.0 → 54.7 (−2.3) | good**
The top move is O-O-O (57.0%, cp 76), with O-O (54.4%) and Qe5 (54.2%) third on the list. The facts give the purpose as preventing Black's idea with the knight on d5.

**Ply 23 | 12... f6 (Black) | 45.6 → 45.5 (−0.1) | best**
The top-listed move at 45.6%, ahead of Qf6 (42.9%) and O-O (42.5%). The facts record that f6 attacks the queen on e5 and prevents the threat against the g7 pawn, which is attacked and undefended.

**Ply 24 | 13. Qg3 (White) | 55.1 → 54.6 (−0.5) | best**
The top move at 55.1%, ahead of Qh5+ (54.0%) and Qe4 (51.7%). The facts record that the queen on e5 was attacked by the pawn on f6, so Qg3 moves it and the facts' purpose is preventing that threat.

**Ply 25 | 13... Nb4 (Black) | 44.9 → 31.7 (−13.1) | mistake**
The top move is O-O (44.9%, cp −56), followed by Qc7 (42.9%) and b5 (40.7%). After Nb4 the facts show White's Bxh7 at 68.0% as the next move's top option, so the knight move gave White a stronger continuation. The facts' purpose is preventing the idea with the pawn on c2, and the facts note the queen on g3 must guard both c7 and f4.

**Ply 26 | 14. Be4 (White) | 68.0 → 44.7 (−23.3) | missed win**
The top move is Bxh7 (68.0%, cp 205), which the facts' line runs as Kd8, Be4, Qc7, a3, Qxg3. O-O-O (53.2%) and Rd1 (51.6%) are lower. The facts give Be4 the purpose of preventing the threat against the bishop on d3 (Nxd3+ if White passed), but the played move falls under 50% from a position the facts rate at 68.0% before the move. The loss is blunder-sized (23.3), and it is counted here as a missed win.

**Ply 27 | 14... f5 (Black) | 56.9 → 54.8 (−2.1) | best**
The top-listed move at 56.9%, cp 75, ahead of O-O (41.9%) and e5 (37.0%). The facts record that f5 threatens the bishop on e4 (White would lose a rook, a bishop and a pawn) and prevents the threat against the h7 pawn.

**Ply 28 | 15. Bd3 (White) | 43.6 → 45.0 (0.0) | best**
The top move at 43.6%, ahead of O-O-O (23.0%) and Ne5 (22.0%). The facts note the bishop on e4 is attacked by the pawn on f5, and give the purpose as preventing the threat against that bishop.

**Ply 29 | 15... Nxd3+ (Black) | 56.0 → 54.0 (−1.9) | best**
The top-listed move at 56.0%, cp 65, ahead of O-O (43.7%) and b6 (39.9%). The facts note the bishop on d3 is defended only by the c2 pawn and that the b2 pawn has no defender.

**Ply 30 | 16. cxd3 (White) | 44.7 → 45.6 (0.0) | best**
The top move at 44.7%. The alternatives Kf1 (17.9%) and Ke2 (16.3%) drop far lower. The facts record a check threat if White passed.

**Ply 31 | 16... Qb4+ (Black) | 55.2 → 56.3 (0.0) | best**
The top-listed move at 55.2%, cp 57, ahead of O-O (50.2%) and a5 (45.8%). The facts note the b2 pawn has no defender, and give no other purpose.

## Moves 17-24 (plies 32-47)

**Ply 32 | 17. Ke2 (White) | 43.7 → 44.2 (0.0) | best**
The top-listed move at 43.7%, cp −69, ahead of Nd2 (40.3%) and Kf1 (38.0%). The facts note the b2 pawn is attacked and undefended and record a check threat if White passed.

**Ply 33 | 17... Qxb2+ (Black) | 55.6 → 55.1 (−0.5) | best**
The top move at 55.6%, cp 61. O-O (52.6%) and Bd7 (48.3%) are lower. The facts note the g7 pawn is attacked and undefended and record Qxg7 as a pressure line if White passed.

**Ply 34 | 18. Ke3 (White) | 44.8 → 45.6 (0.0) | best**
The top move at 44.8%, cp −57. Nd2 (29.6%) and Kf1 (13.2%) are far lower. The facts give the purpose as a threat to the g7 pawn (Black would lose two pawns).

**Ply 35 | 18... O-O (Black) | 55.1 → 54.7 (−0.5) | best**
The top-listed move at 55.1%, cp 56. Rf8 (48.4%) and Bd7 (42.2%) are lower. The facts give the purpose as preventing the threat against the g7 pawn.

**Ply 36 | 19. Qf4 (White) | 44.5 → 41.3 (−3.2) | good**
The top move is Rhb1 (44.5%, cp −60). Qf4 is second on the list at 40.9%, and Rab1 (30.4%) is lower. The facts record that Black's e5 would be a threat against the pawn on d4, and give the purpose as preventing Black's idea with the pawn on e6.

**Ply 37 | 19... Qb6 (Black) | 59.5 → 52.7 (−6.8) | inaccuracy**
The top-listed move is b6 (59.5%, cp 104). The facts also list Rd8 at 60.0% and c5 at 59.4%, so the choice is close. The facts give no purpose for Qb6, so the reason for the 6.8-point loss is not stated.

**Ply 38 | 20. Ne5 (White) | 47.1 → 44.0 (−3.1) | good**
The top move is a4 (47.1%, cp −31). Rhc1 (46.9%) and h4 (46.0%) follow. The facts note the d4 pawn is pinned to its king, so it defends only on paper, and give no purpose for Ne5.

**Ply 39 | 20... c5 (Black) | 57.0 → 51.2 (−5.8) | inaccuracy**
The top move is Rd8 (57.0%, cp 76), with h6 (55.9%) and Qd8 (54.0%) next. The facts give c5 the purpose of preventing the idea with the pawn on h2. They note that the queen on f4 is defended only by the king on e3 and that the d4 pawn is pinned to its king.

**Ply 40 | 21. Rab1 (White) | 49.3 → 43.3 (−5.9) | inaccuracy**
The top move is Rhc1 (49.3%, cp −8). Ke2 (45.6%) and dxc5 (42.5%) follow. The facts give Rab1 the purpose of threatening the queen on b6, since Black would have to give a queen for a rook, but the top move is 6 points better.

**Ply 41 | 21... cxd4+ (Black) | 58.8 → 58.5 (−0.4) | best**
The top-listed move at 58.8%, cp 97, ahead of Qd6 (54.6%) and Qa5 (53.9%). It is a check, and the facts note the queen on b6 is attacked by the rook on b1.

**Ply 42 | 22. Qxd4 (White) | 41.4 → 31.5 (−9.9) | inaccuracy**
The top move is Ke2 (41.4%, cp −94), with Kf3 (38.2%) and Qxd4 (32.8%) next. The facts give Qxd4 the purpose of threatening the queen on b6 (Black would give a queen for a rook). After Qxd4 the facts show f4+ followed by Qxd4+ as the line.

**Ply 43 | 22... Qxd4+ (Black) | 68.7 → 52.4 (−16.3) | blunder**
The top move is f4+ (68.7%, cp 213), which the facts give as f4+ followed by Ke4. Qxd4+ (52.9%) is the listed exchange, and Qa5 (49.5%) is lower. The facts note the queen on d4 is pinned to its king, but the played capture drops the position from 68.7% to 52.4%, and the facts say the enemy king simply captures on d4.

**Ply 44 | 23. Kxd4 (White) | 47.7 → 47.5 (−0.2) | best**
The top move at 47.7%. Kd2 (4.2%) and Kf3 (3.3%) are far lower. The facts note the knight on e5 is attacked and undefended and that the queen on d4 has no defender.

**Ply 45 | 23... Rd8+ (Black) | 53.2 → 50.0 (−3.2) | good**
The top-listed move is b6 (53.2%, cp 35). Rd8+ is a check and is listed at 50.0%, with Re8 (48.3%) below it. The facts note the g2 pawn has no defender.

**Ply 46 | 24. Ke3 (White) | 50.0 → 50.0 (0.0) | best**
The top move at 50.0%, cp 0. Kc3 (45.0%) and Kc4 (38.5%) are lower. The facts record a check threat if White passed.

**Ply 47 | 24... b6 (Black) | 50.0 → 50.0 (0.0) | best**
The top move at 50.0%, cp 0, ahead of Re8 (47.5%) and f4+ (47.0%). The facts give no purpose.

## Moves 25-32 (plies 48-63)

**Ply 48 | 25. Rhc1 (White) | 50.0 → 50.0 (0.0) | best**
The top move at 50.0%, cp 0. Rbc1 (48.4%) and g3 (46.6%) are lower. The facts give no purpose.

**Ply 49 | 25... Ba6 (Black) | 50.0 → 50.0 (0.0) | good**
The top-listed move is Bb7 (50.0%, cp 0). Ba6 is also listed at 50.0%, so the win % is level with the top move. Bd7 (48.4%) is lower.

**Ply 50 | 26. d4 (White) | 50.0 → 43.0 (−7.0) | inaccuracy**
The top move is Rc6 (50.0%, cp 0), with Rc7 (50.0%) and Rc3 (49.4%) next. The facts give the purpose as preventing Black's idea with the rook on d8. The facts do not say why the pawn push costs 7 points beyond the listed lines.

**Ply 51 | 26... Rd5 (Black) | 57.9 → 46.9 (−11.0) | mistake**
The top move is Rac8 (57.9%, cp 86), with f4+ (57.0%) and Rdc8 (56.9%) next. The facts give Rd5 no purpose, so the reason for the 11-point loss is not stated; the facts' line after it is Rc7 Ra5.

**Ply 52 | 27. Rc7 (White) | 53.9 → 53.1 (−0.8) | best**
The top move at 53.9%, cp 43, ahead of g3 (49.8%) and Rb3 (48.5%). The facts give the purpose as preventing a dangerous check.

**Ply 53 | 27... Rad8 (Black) | 47.4 → 45.6 (−1.8) | good**
The top-listed move is h6 (47.4%, cp −28). Ra5 (46.8%) and f4+ (44.0%) are lower. The facts give the purpose as preventing the idea with the rook on b1 and note the d4 pawn is defended only by the king on e3.

**Ply 54 | 28. Nc6 (White) | 56.0 → 50.3 (−5.8) | inaccuracy**
The top move is Rb4 (56.0%, cp 66). Nc6 (50.0%, cp 0) and Rb2 (48.6%) are next. The facts record Nc6 as attacking the rook on d8 (Black would give a rook and a pawn for a knight) and as preventing the threat against the d4 pawn.

**Ply 55 | 28... R5d7 (Black) | 49.4 → 49.9 (0.0) | best**
The top-listed move at 49.4%, cp −6. f4+ (35.8%) and Re8 (19.6%) are far lower. The facts record the rook on d8 as attacked by the knight on c6 and the a7 pawn as attacked and undefended, and give the purpose as preventing the threat against the rook on d8.

**Ply 56 | 29. Rxa7 (White) | 50.3 → 50.1 (−0.2) | best**
The top move at 50.3%, cp 3, ahead of Nxd8 (42.5%) and Rxd7 (39.7%). The facts give the purpose as a threat to the bishop on a6 (Black would lose a bishop and a pawn) and as preventing the threat against the rook on c7.

**Ply 57 | 29... Rxa7 (Black) | 49.8 → 49.6 (−0.2) | best**
The top move at 49.8%, cp −2. Bc4 (41.3%) and f4+ (33.6%) are lower. The facts give the purpose as preventing the threat against the bishop on a6.

**Ply 58 | 30. Nxa7 (White) | 50.6 → 50.5 (−0.1) | best**
The top move at 50.6%, cp 6. Nxd8 (50.5%) is level, and Rxb6 (21.5%) is far lower.

**Ply 59 | 30... Rd7 (Black) | 49.7 → 43.7 (−6.0) | inaccuracy**
The top-listed move is Ra8 (49.7%, cp −3). Rd6 is also listed at 49.8%, so the list is not sorted by win %. The facts give Rd7 the purpose of threatening the knight on a7 (White would give a knight for a pawn) and of preventing the threat against the pawn on b6.

**Ply 60 | 31. Nb5 (White) | 57.0 → 50.0 (−7.0) | inaccuracy**
The top move is Nc6 (57.0%, cp 76). Nb5 (50.0%, cp 0) is the move played, and Rxb6 (21.9%) is far lower. The facts record the knight on a7 as attacked and undefended and give the purpose as preventing the threat against that knight.

**Ply 61 | 31... Rd5 (Black) | 50.0 → 48.1 (−1.9) | good**
The top-listed moves are Kf7, g5 and Bxb5 (all 50.0%). The facts give the purpose as a threat to the knight on b5 (White would lose a knight) and as preventing White's idea with that knight.

**Ply 62 | 32. Nc7 (White) | 51.3 → 51.3 (0.0) | best**
The top move at 51.3%, cp 14, ahead of Nc3 (50.8%) and a4 (50.0%). The facts give the purpose as a threat to the rook on d5 (Black would give a rook for a knight) and as preventing the threat against the knight on b5.

**Ply 63 | 32... Ra5 (Black) | 48.2 → 48.7 (0.0) | best**
The top-listed move at 48.2%, cp −20. f4+ (29.0%) and Bc4 (14.1%) are far lower. The facts give the purpose as preventing the threat against the rook on d5.

## Moves 33-40 (plies 64-79)

**Ply 64 | 33. Rxb6 (White) | 51.4 → 50.9 (−0.5) | best**
The top move at 51.4%, cp 15. Nxe6 (51.3%) and a4 (50.7%) are close. The facts give the purpose as a threat to the bishop on a6 (Black would lose a bishop and a pawn).

**Ply 65 | 33... Bc4 (Black) | 48.5 → 49.0 (0.0) | best**
The top-listed move at 48.5%, cp −16. Ra3+ (44.0%) and Bf1 (37.5%) are lower. The facts give the purpose as preventing the threat against the bishop on a6.

**Ply 66 | 34. Nxe6 (White) | 52.3 → 50.0 (−2.3) | good**
The top-listed move is Rc6 (52.3%, cp 25). Nxe6 is also listed at 52.3% with the same cp, but the recorded result after playing it is 50.0%, so the list and the result do not agree. a4 (52.0%) is close.

**Ply 67 | 34... Bxe6 (Black) | 49.1 → 49.5 (0.0) | good**
The top-listed move is Ra3+ (49.1%, cp −10). The facts give the purpose as preventing the idea with the knight on e6 and note that the knight on e6 is defended only by the rook on b6.

**Ply 68 | 35. Rxe6 (White) | 50.2 → 50.3 (0.0) | best**
The top move at 50.2%, cp 2. g4 (22.7%) and h4 (21.1%) are far lower. The facts note the bishop on e6 has no defender.

**Ply 69 | 35... Rxa2 (Black) | 48.5 → 34.3 (−14.3) | mistake**
The top move is Ra3+ (48.5%, cp −16), with g5 (47.1%) and Kf7 (40.2%) next. Rxa2 takes the a2 pawn that the facts list as having no defender, but the top line gives the check first (36.Kf4 Rxa2 37.d5). The facts record Re5 as the pressure line after Rxa2, and the facts give no purpose for the capture itself.

**Ply 70 | 36. d5 (White) | 62.9 → 62.9 (0.0) | good**
The top-listed move is Re5 (62.9%, cp 143), with d5 (59.6% on the list) and g3 (54.6%) next. The recorded result after d5 is 62.9%, which does not match the listed 59.6%. The facts give the purpose as preventing a dangerous check.

**Ply 71 | 36... Kf7 (Black) | 39.3 → 35.4 (−3.9) | best**
The top-listed move at 39.3%, cp −118. f4+ (29.6%) and Kf8 (27.9%) are lower. The facts give the purpose as preventing White's idea with the pawn on d5.

**Ply 72 | 37. Rb6 (White) | 59.0 → 50.1 (−8.9) | inaccuracy**
The top move is g3 (59.0%, cp 99). h4 (53.3%) and Re5 (50.7%) follow. The facts give the purpose as preventing a dangerous check, but the played rook move costs 8.9 points against g3.

**Ply 73 | 37... g6 (Black) | 50.0 → 46.5 (−3.5) | good**
The top move is f4+ (50.0%, cp 0), with Ra5 (49.2%) and Ra3+ (49.1%) next. The facts give the purpose as preventing White's idea with the pawn on g2.

**Ply 74 | 38. Rb3 (White) | 53.8 → 50.6 (−3.2) | good**
The top move is h3 (53.8%, cp 41). h4 (52.9%) and g3 (52.0%) follow. The facts give the purpose as preventing a dangerous check.

**Ply 75 | 38... Kf6 (Black) | 50.0 → 50.0 (0.0) | good**
The top move is Ke7 (50.0%, cp 0). Ra5 (48.1%) is lower. The facts give the purpose as preventing a dangerous check and note the d5 pawn has no defender.

**Ply 76 | 39. d6 (White) | 50.3 → 50.1 (−0.2) | best**
The top move at 50.3%, cp 3, ahead of Rd3 (50.2%) and h4 (49.9%). The facts give the purpose as preventing a dangerous check.

**Ply 77 | 39... Ke6 (Black) | 49.8 → 50.0 (0.0) | good**
The top-listed move is f4+ (49.8%, cp −2). Ke6 and Ra7 are both listed at 49.4%. The recorded result after Ke6 is 50.0%. The facts note the f2 pawn is defended only by the king on e3 and the g2 pawn has no defender.

**Ply 78 | 40. Rd3 (White) | 51.3 → 50.2 (−1.1) | best**
The top move at 51.3%, cp 14, ahead of Rb6 (50.0%) and h4 (50.0%). The facts note the d6 pawn is attacked and undefended and give the purpose as preventing the threat against that pawn.

**Ply 79 | 40... Kd7 (Black) | 47.8 → 49.8 (0.0) | best**
The top move at 47.8%, cp −24. f4+ (47.6%) is close, and Ra8 (16.5%) is far lower. The facts give the purpose as preventing White's idea with the pawn on d6.

## Moves 41-48 (plies 80-95)

**Ply 80 | 41. h3 (White) | 50.7 → 50.3 (−0.5) | good**
The top move is g3 (50.7%, cp 8). h4 (50.6%) and Rd4 (50.0%) are close. The facts give no purpose for h3, so the reason for the 0.5-point difference is not stated.

**Ply 81 | 41... Ra6 (Black) | 50.0 → 50.0 (0.0) | good**
The top move is h6 (50.0%, cp 0). Ra4 is also at 50.0%, and g5 (49.4%) is lower. The facts give no purpose for Ra6.

**Ply 82 | 42. Kf4 (White) | 50.4 → 50.1 (−0.3) | best**
The top-listed move at 50.4%, cp 4. h4 (50.0%) and Rd5 (50.0%) are close. The facts give the purpose as preventing the threat against the d6 pawn.

**Ply 83 | 42... h6 (Black) | 49.6 → 20.9 (−28.8) | blunder**
The top move is Ra2 (49.6%, cp −4), with the engine line Kf3 h6 h4 Ra6 Rd4. Ra5 (48.1%) and Ra4+ (47.2%) are the other candidates. The facts record h6 as preventing the idea with the rook on d3, and show a pressure line after it (Rd2 Ra5 Kg5 f4+). The facts' line after the pawn move shows White's king reaching e5 and the position going to 79.2% for White, so this is the largest loss in the game.

**Ply 84 | 43. Ke5 (White) | 79.2 → 78.6 (−0.6) | best**
The top move at 79.2%, cp 363. h4 (53.7%) and Rd5 (51.3%) are far lower. The facts note the h6 pawn has no defender and give the purpose as preventing the threat against the d6 pawn.

**Ply 85 | 43... Ra5+ (Black) | 22.3 → 14.4 (−7.9) | inaccuracy**
The top move is f4 (22.3%, cp −339), with Ra2 (21.2%) next. Ra5+ is a check, and the list shows it at 17.6%, while the recorded result is 14.4%. The facts give no purpose for the check.

**Ply 86 | 44. Kf6 (White) | 84.2 → 84.8 (0.0) | best**
The top move at 84.2%, cp 455. Rd5 (58.8%) and Kf4 (51.4%) are far lower. The facts note the h6 pawn has no defender.

**Ply 87 | 44... g5 (Black) | 15.7 → 13.9 (−1.9) | best**
The top-listed move at 15.7%, cp −456. f4 (13.7%) and Ra2 (13.8%) are lower. The facts note the pawn on g6 was attacked and undefended before the move.

**Ply 88 | 45. Kg6 (White) | 84.5 → 85.2 (0.0) | best**
The top move at 84.5%, cp 461. Kg7 (83.9%) and Rd2 (83.2%) are lower. The facts note the h6 pawn has no defender.

**Ply 89 | 45... g4 (Black) | 14.5 → 14.9 (0.0) | best**
The top-listed move at 14.5%, cp −482. Re5 (13.3%) and Ra2 (13.1%) are lower. The facts note the h6 pawn is attacked and undefended.

**Ply 90 | 46. hxg4 (White) | 86.6 → 84.5 (−2.1) | good**
The top move is f4 (86.6%, cp 506). hxg4 and Kxh6 are both listed at 84.4%. The facts give the purpose as preventing Black's idea with the rook on a5.

**Ply 91 | 46... fxg4 (Black) | 15.1 → 14.2 (−0.9) | best**
The top-listed move at 15.1%, cp −469, ahead of f4 (9.7%) and Ra2 (8.9%). The facts give the purpose as preventing the threat against the f5 pawn.

**Ply 92 | 47. Kxh6 (White) | 85.9 → 86.1 (0.0) | best**
The top move at 85.9%, cp 491. Rd2 is level at 85.9%, and Rd4 (83.1%) is lower.

**Ply 93 | 47... Rf5 (Black) | 15.5 → 12.7 (−2.8) | good**
The top move is Ra8 (15.5%, cp −461). Rb5 (15.2%) and Ra2 (15.1%) are close. The facts give the purpose as preventing White's idea with the pawn on f2 and note that the f2 pawn has no defender.

**Ply 94 | 48. f3 (White) | 87.1 → 88.2 (0.0) | best**
The top move at 87.1%, cp 519. Rd2 and Rd4 (both 86.4%) are close. The facts give the purpose as preventing a dangerous check and note the rook on f5 must guard both f6 and f3.

**Ply 95 | 48... gxf3 (Black) | 13.6 → 13.1 (−0.5) | good**
The top move is g3 (13.6%, cp −502). gxf3 is listed at 11.5%, while the recorded result is 13.1%. Rf4 (11.4%) is lower. The facts give the purpose as preventing the threat against the g4 pawn.

## Moves 49-56 (plies 96-111)

**Ply 96 | 49. gxf3 (White) | 87.4 → 85.4 (−2.0) | good**
The top move is Rxf3 (87.4%, cp 526). gxf3 is listed at 84.8%, and Rd1 (50.0%) is far lower. The facts note the rook on f5 has to guard both f3 and g5.

**Ply 97 | 49... Rf6+ (Black) | 15.1 → 15.3 (0.0) | best**
The top-listed move at 15.1%, cp −468. It is a check. Rf7 (14.8%) and Rf8 (14.8%) are close.

**Ply 98 | 50. Kg5 (White) | 85.5 → 84.0 (−1.4) | best**
The top move at 85.5%, cp 481. Kh5 (85.1%) and Kg7 (85.5%) are close. The facts give the purpose as a threat to the rook on f6 (Black would give a rook for a pawn).

**Ply 99 | 50... Rxd6 (Black) | 15.8 → 4.8 (−11.0) | mistake**
The top move is Rf7 (15.8%, cp −454), with Rf8 (16.0%) and Re6 (15.9%) close. Rxd6 is the capture of the d6 pawn, and the facts give it the purpose of threatening the rook on d3 (White would lose a rook). The facts show the top line keeping Black near 16%, and they do not say beyond that why the capture costs 11 points.

**Ply 100 | 51. Rxd6+ (White) | 87.4 → 87.7 (0.0) | best**
The top move at 87.4%, cp 525. Re3 (84.5%) and Ra3 (55.4%) are lower. The facts note the rook on d6 is defended only by the king on d7 and is pinned to its king.

**Ply 101 | 51... Kxd6 (Black) | 9.5 → 9.0 (−0.5) | best**
The top move at 9.5%, cp −613. The listed alternatives Kc7 and Kc8 are mate-in-11 lines for White, so the facts' win % is the deciding measure here.

**Ply 102 | 52. Kg6 (White) | 96.0 → 97.5 (0.0) | good**
The top-listed move is f4 (96.0%, cp 860). Kg6 is not on the list, and the recorded win % after it (97.5%) is above the top move's 96.0%. The facts give the purpose as preventing the king on d6 from reaching the position.

**Ply 103 | 52... Ke7 (Black) | 2.5 → 3.9 (0.0) | good**
The top-listed move is Ke6 (2.5%, cp −5676), while Ke5 and Ke7 are listed at 9.5%. The recorded win % after Ke7 is 3.9%, so the list order is not sorted by win %. The facts give no purpose.

**Ply 104 | 53. Kg7 (White) | 97.5 → 97.5 (0.0) | good**
The top-listed move is Kf5 (97.5%, cp 6982), with Kg7 at 97.5% (cp 1296). The win % is level with the top move, so the facts do not show a difference in the win % terms.

**Ply 105 | 53... Ke8 (Black) | 12.9 → 4.4 (−8.5) | inaccuracy**
The top move is Kd7 (12.9%, cp −519), with Kd8 (12.8%) close. Ke6 is listed at 2.5%. The facts give the purpose as preventing the idea with the pawn on f3, but not the reason for the 8.5-point loss.

**Ply 106 | 54. f4 (White) | 90.3 → 93.1 (0.0) | best**
The top move at 90.3%, cp 605. Kf6 and Kg6 (both 86.8%) are lower.

**Ply 107 | 54... Ke7 (Black) | 11.7 → 2.5 (−9.3) | inaccuracy**
The top move is Kd7 (11.7%, cp −548), with Kd8 (8.5%) and Ke7 (11.4%) listed. The recorded result after Ke7 is 2.5%, which does not match the listed 11.4%. The facts record a pressure line (f5 Kd7 f6 Kc6 f7) and give no other purpose.

**Ply 108 | 55. f5 (White) | 96.3 → 100.0 (0.0) | best**
The top move at 96.3%, cp 885. Kg6 (96.2%) is close, and Kg8 (50.0%) is far lower.

**Ply 109 | 55... Ke8 (Black) | 6.2 → 0.0 (−6.2) | inaccuracy**
The top move is Kd6 (6.2%, cp −739). Kd7 and Ke8 are listed as mate lines (mate in 16 and mate in 14 for White). The played Ke8 falls to 0.0%, which is the mating line the facts list at the shorter distance.

**Ply 110 | 56. f6 (White) | 100.0 → 100.0 (0.0) | best**
The top move, a forced mate in 14 per the facts. Kf6 (96.1%) and Kg8 (88.3%) are listed lower.

**Ply 111 | 56... Kd8 (Black) | 0.0 → 0.0 (0.0) | good**
The top-listed move is Kd7 (mate in 11 for White). Kd8 is listed at mate in 9, so the facts show Kd8 as the faster loss. The win % is 0.0 for both, so the loss is 0.

## Moves 57-65 (plies 112-128)

**Ply 112 | 57. f7 (White) | 100.0 → 100.0 (0.0) | best**
The top move, mate in 9 per the facts. Kg8 and Kh6 are both listed as mate in 12.

**Ply 113 | 57... Ke7 (Black) | 0.0 → 0.0 (0.0) | good**
The top-listed moves are Kd7, Kc8 and Kc7 (all mate in 8). The facts give no mate length for Ke7, so the facts do not show whether it lengthens or shortens the mate.

**Ply 114 | 58. f8=Q+ (White) | 100.0 → 100.0 (0.0) | best**
The top move, mate in 6 per the facts. Kg8 (mate 9) and f8=R (mate 19) are both longer.

**Ply 115 | 58... Kd7 (Black) | 0.0 → 0.0 (0.0) | best**
The top-listed move, mate in 5 per the facts. Ke6 is listed at mate in 4, so the facts show Ke6 as the faster loss.

**Ply 116 | 59. Kf6 (White) | 100.0 → 100.0 (0.0) | good**
The top-listed move is Qc5 (mate in 5), with Qb4 and Qf5+ (both mate in 7). The facts do not list Kf6 and give no mate length for it. The recorded result is still a forced mate.

**Ply 117 | 59... Kc7 (Black) | 0.0 → 0.0 (0.0) | good**
The top-listed move is Kc6 (mate in 6). Kc7 is listed at mate in 5, so the facts show Kc7 as the faster loss.

**Ply 118 | 60. Qc5+ (White) | 100.0 → 100.0 (0.0) | good**
The top-listed move is Qb4 (mate in 5), with Qc5+ at mate in 6 and Ke5 also at mate in 6. The facts show Qc5+ as one move slower than Qb4.

**Ply 119 | 60... Kb7 (Black) | 0.0 → 0.0 (0.0) | best**
The top-listed move at mate in 5 per the facts, with Kb8 and Kd7 listed at mate in 5 and mate in 3.

**Ply 120 | 61. Ke6 (White) | 100.0 → 100.0 (0.0) | good**
The top-listed move is Qa5 (mate in 5), and Ke6 and Ke5 are also listed at mate in 5. The mate distance is the same as the top move.

**Ply 121 | 61... Ka8 (Black) | 0.0 → 0.0 (0.0) | good**
The top-listed move is Ka6 (mate in 4). Ka8 and Kb8 are also listed at mate in 4, so the mate distance is the same.

**Ply 122 | 62. Qe7 (White) | 100.0 → 100.0 (0.0) | good**
The top-listed move is Kd7 (mate in 4), with Qb5 and Qe7 also at mate in 4.

**Ply 123 | 62... Kb8 (Black) | 0.0 → 0.0 (0.0) | best**
The top-listed move, mate in 3 per the facts.

**Ply 124 | 63. Kd6 (White) | 100.0 → 100.0 (0.0) | best**
The top-listed move, mate in 3 per the facts.

**Ply 125 | 63... Ka8 (Black) | 0.0 → 0.0 (0.0) | best**
The top-listed move, mate in 2 per the facts.

**Ply 126 | 64. Kc6 (White) | 100.0 → 100.0 (0.0) | good**
The top-listed move is Kc7 (mate in 2), and Kc6 is also listed at mate in 2.

**Ply 127 | 64... Kb8 (Black) | 0.0 → 0.0 (0.0) | best**
The only move listed, mate in 1 per the facts.

**Ply 128 | 65. Qb7# (White) | 100.0 → 100.0 (0.0) | best**
The top move, which is mate in 1 per the facts. Kb6 and Qa3 are listed at mate in 2.

## Summary

**Three largest swings (mover's win % lost on the ply):**
1. Ply 83, 42... h6 (Black): 49.6 → 20.9, a loss of 28.8. The top move was Ra2 (49.6%).
2. Ply 26, 14. Be4 (White): 68.0 → 44.7, a loss of 23.3. The top move was Bxh7 (68.0%). Counted as a missed win.
3. Ply 9, 5... e6 (Black): 60.1 → 38.9, a loss of 21.2. The top move was Qxd4 (60.1%).

**Verdict counts (129 plies):**
- best: 65
- good: 37
- inaccuracy: 14
- mistake: 7
- blunder: 5
- missed win: 1 (ply 26; its loss of 23.3 is blunder-sized and is counted only under missed win)
- Total: 129
