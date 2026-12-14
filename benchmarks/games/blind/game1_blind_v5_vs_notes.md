# Comparison: blind analysis vs Netognos's notes

Game: Netognos (Black) vs alvieupnext (White), 2026-12-06, 1-0.
Inputs: `/home/claude/blind_run/blind_analysis.md` (blind, no notes access) and `/home/claude/chess-training/benchmarks/games/netognos_2026-12-06_notes.json` (the player's annotations, paraphrased by the developer per the file's `source` field).

Verdict key: FULL = same point, same move, same reason. PARTIAL = same move and verdict, but different or weaker reason, or only part of the point. NONE = not made, or contradicted.

## Points

"Notes" quotes are from the JSON `idea` field. "Blind" quotes are from the blind file, with line numbers.

| # | Point (notes) | Notes move (ply) | Verdict | Evidence: notes | Evidence: blind |
|---|---|---|---|---|---|
| 1 | 3...Bg4 develops before ...e6 locks the bishop in; pins Nf3 once e3 comes. ...c5 is the critical alternative. | 3...Bg4 (5) | PARTIAL | "Develops the bishop before ...e6 locks it in; pins the f3 knight to the queen" | L34: "The top three are 3...c5 (48.2%), 3...e6 (48.1%) and 3...Bf5 (47.4%)." Verdict is "good" (L33). No development or pin reason. |
| 2 | 5...Bd6 asks White whether to trade; each recapture changes the structure. | 5...Bd6 (9) | NONE | "Asks White whether to trade; each recapture changes the structure" | L45: "This is the top-listed move (cp -14)." Reason given is the c2-pawn idea (L46); no trade or structure reasoning. |
| 3 | 6.Bg3 moves the bishop twice (lost tempo); is avoiding ...Bxf4 exf4 worth it? | 6.Bg3 (10) | PARTIAL | "Moves the bishop twice (lost tempo)" | L49: "Bg3 is listed third at 50.7%, and the facts record its purpose as preventing a threat against the bishop on f4." Tempo cost not made. |
| 4 | 7.Bd3 does nothing about the f3 pin and blocks the bishop route; Be2 was better; allows ...dxc4 with tempo later. | 7.Bd3 (12) | PARTIAL | "Does nothing about the pin on f3 ... Be2 was better" | L55: "The top move is 7. Be2 (50.6%, cp 6)". L54 verdict "good"; L55 "the facts give no purpose for it." Better move matches; reason absent. |
| 5 | 8.c4 is a pawn trick: with the bishop on d3, ...dxc4 comes with tempo and d4 becomes weak. | 8.c4 (14) | PARTIAL | "with the bishop on d3, ...dxc4 comes with tempo and d4 becomes weak" | L60: "mistake", loss 11.6, top move "8. dxc5 (48.7%, cp -14)". L60: "The facts say the c5 pawn is defended only by the bishop on d6." Mistake verdict matches; reason is c5, not dxc4 or d4. |
| 6 | 9.O-O is a missed tactic, not a strategic error: d4 falls because the f3 knight is pinned and defends only on paper. | 9.O-O (16) | PARTIAL | "d4 falls because the f3 knight is pinned and only defends on paper" | L70: "blunder · loss 15.0"; L71: "The top move is 9. dxc5 (48.8%, cp -13)". The pin and d4 are not mentioned. |
| 7 | 12.c5 is a clear plan: queenside majority 3 vs 2 to make a passed pawn. | 12.c5 (22) | NONE | "Clear plan: queenside majority 3 vs 2 to make a passed pawn" | L88: "good · loss 1.7" (rates the move as sound, where the notes call the plan refuted); L89: "the purpose as preventing the threat against the c4 pawn". Plan not made. |
| 8 | 12...Qa5 refutes 12.c5 at once and wins material. | 12...Qa5 (23, Black's correct reply) | PARTIAL | "Black's ...Qa5 refutes it at once (wins material)" | L92: "The top move is 12...Qa5 (68.5%, cp 211)". L92: "all three keep Black above 67%". Qa5 is top; the material gain is not shown. |
| 9 | 12...Nxf3+ trades the active knight for nothing; 12...Qa5 was the strong move. | 12...Nxf3+ (23) | PARTIAL | "Trades the active knight for nothing ... 12...Qa5 was the strong move" | L91: "missed win (mistake band)", loss 11.6. L92: "give no purpose for the check, so they do not say why the exchange was chosen." Verdict and Qa5 match; no reason. |
| 10 | 13.gxf3 gains a tempo on the bishop and fixes White's king and structure. | 13.gxf3 (24) | PARTIAL | "gxf3 gains a tempo on the bishop and fixes White's king/structure" | L95: "without the recapture, Black would lose the bishop on g4"; L98: "14. fxg4 e5, which would cost the bishop on g4". Tempo idea present; structure not. |
| 11 | 15...a5 is a lever on the side with fewer pawns; breaks White's connected pawns; taking or pushing both cost White. | 15...a5 (29) | PARTIAL | "breaks White's connected queenside pawns and creates weaknesses (taking or pushing both cost White something)" | L109: "This is the top-listed move (cp 100)." L110: "the b4 pawn as defended only by the queen on a4, which has to guard both b4 and d7." Overload reason overlaps; pawn-structure point absent. |
| 12 | 20...Ne8 prepares ...Nd6, covering b5 and c4 against Bb5. A quiet plan move. | 20...Ne8 (39) | NONE | "Prepares ...Nd6, covering b5/c4 (against Bb5)" | L144: "The facts record the purpose as preventing the opponent's idea with the pawn on a4." Different reason; Nd6 plan absent. |
| 13 | 21.Rb6 stops the ...Nd6 plan; the rook covers d6. | 21.Rb6 (40) | NONE | "Stops the ...Nd6 plan (the rook covers d6)" | L146: "This is the top-listed move (cp -23)." L147: "The facts give no purpose or threat for Rb6." Move matches; reason absent. |
| 14 | 21...Bg6 trades bishops but misses White's Bb5-Bc6 idea; ...g5 is preferred and needs explaining. | 21...Bg6 (41) | PARTIAL | "Trades bishops but misses White's Bb5-Bc6 idea; why the engine prefers ...g5" | L150: "The top move is 21...g5 (51.7%, cp 19)." L150: "Bxd3 would win the bishop on d3." Bb5-Bc6 not mentioned. |
| 15 | 27.Kg2 prepares Rb7: after ...Rxb7 axb7 the reply ...Rxa1 is no longer check. | 27.Kg2 (52) | NONE | "Prepares Rb7: after ...Rxb7 axb7 the reply ...Rxa1 is no longer check" | L186: "good · loss 0.1". L187: "preventing Black's knight on c7 idea." Rb7 plan absent. |
| 16 | 28...Rxb7 was played to show the idea; axb7 puts a pawn on the 7th; 28...d2 was the real move. | 28...Rxb7 (55) | PARTIAL | "28...d2 was the real move" | L195: "blunder · loss 30.4"; L195: "Rxb7 drops Black to 20.7%, the largest loss in the game." L196: "The facts' best alternatives are 28...d2." Right move and verdict match; reason is eval loss, not the pawn-on-7th idea. |
| 17 | 30.Kf1: the king itself stops the d-pawn. | 30.Kf1 (58) | NONE | "The king itself stops the d-pawn." | L204: "This is the top-listed move (cp 387)." L205: "preventing the opponent's idea with the pawn on g6." Different reason. |
| 18 | 32...Na6 gives the rook for the knight but keeps b8 blocked; a practical choice; only Nxb8 keeps the advantage. | 32...Na6 (63) | PARTIAL | "only Nxb8 keeps the advantage" | L219: "The 4.1-point loss is under the inaccuracy band." L226-L227: "This is the top-listed move (cp 605). Ke1 (79.1%) and f4 (51.7%) are the alternatives." Critical Nxb8 identified; "only" and practical framing absent. |
| 19 | 36.Rc8: the rook goes after the knight that guards b8, so the pawn can promote. | 36.Rc8 (70) | PARTIAL | "the rook goes after the knight that guards b8, so that the pawn can promote to a queen" | L244: "This is the top-listed move (cp 706)." L244: "Black would lose a knight and a pawn." Knight target matches; promotion purpose absent. |
| 20 | 37.Rxc6: rook sacrifice for the knight that sees b8; b8=Q gives White a queen. | 37.Rxc6 (72) | PARTIAL | "Rook sacrifice for the knight that sees b8: promoting at once ... leaves only a rook" | L250: "This is the top-listed move (cp 697)." L251: "preventing the opponent's idea with the knight on c6." Weak match: sacrifice logic absent. |
| 21 | 47.Qb3+ missed 47.Qa6#, mate in one. | 47.Qb3+ (92) | FULL | "Missed 47.Qa6# (mate in one)." | L314-L315: "The top move is 47. Qa6# (mate in 1)... The played Qb3+ is not mate." Caveat: blind labels Qb3+ "good" because win % is unchanged. |

## Totals

- Points: 21
- FULL: 1
- PARTIAL: 14
- NONE: 6
- FULL or PARTIAL: 15 of 21 = 71.4%
- FULL only: 1 of 21 = 4.8%

Counting only FULL gives the stricter figure. Most PARTIAL verdicts match the notes on the move and on good or bad, but the blind analysis gives a different reason or none.

## EXTRA: moves the blind analysis flags that the notes do not mention

1. Ply 15, 8...Nc6 (blind: missed win, mistake band, loss 10.8). L64: "the top move 8...cxd4 (61.2%, cp 124) would have kept that level". Notes do not discuss Nc6.
2. Ply 33, 17...Rfc8 (missed win, loss 6.8). L126: "The top move is 17...Nd7 (62.9%, cp 143)". Notes skip this move.
3. Ply 30, 16.Rfb1 (inaccuracy, loss 5.5). L113: "The top move is 16. Rfc1 (41.3%, cp -95)". Notes skip it.
4. Ply 26, 14.Qa4 (good, loss 4.8). L101: "The top move is 14. Kg2 (42.7%, cp -80)". Notes skip it.
5. Ply 35, 18...Qxb7 (good, loss 4.6). L132: "The top move is 18...Qxc5 (56.2%, cp 68)". Notes skip it.
6. Ply 27, 14...Qc7 (good, loss 3.5). L104: "The top move is 14...Nd7 (61.6%, cp 128)". Notes skip it.
7. Ply 42, 22.Bxg6 (good, loss 2.3). L153: "The top move is 22. Nb3 (52.3%, cp 25)". Notes skip it.
8. Ply 6, 4.Nbd2 (good, loss 2.8). L37: "The top move is 4. Ne5 (54.5%, cp 49)". Notes skip it.
9. Ply 59, 30...f6 (good). L208: "The position after f6 (19.7%) is higher than the listed value of every move in the facts' list". Notes skip Black's reply here. The blind file's own ordering is inconsistent at this ply.
10. Ply 61, 31...Kf7 (good, loss 1.0). L214: "The top move is 31...e5 (14.7%, cp -478)". Notes skip it.
11. Plies 86 and 88, 44.Qc3+ and 45.Qxd3+ (mate one move later than the top line). L297: "The played line 44...Ka2 45. Qb4 e4 46. Kc3 exf3 47. Qb2# mates one move later". Notes skip both.

## Where the blind analysis is weak

- The "purpose" field is templated. It repeats "The facts record the purpose as preventing the opponent's idea with the X pawn" many times, so the reason is an engine tag and not a chess explanation. Most PARTIAL verdicts rest on this.
- It cannot give positional or plan reasons: development and pins (row 1), structure (rows 10, 11), the Nd6 plan (rows 12, 13), the Rb7 plan (row 15), and the majority plan (row 7). It ranks by win percentage, so it calls several plan moves "good" or "best" with no reason.
- It misses practical and human points: deliberate demonstration (row 16), "only move" framing (row 18), and the sacrifice logic of rows 19 and 20.
- It has internal inconsistencies. At ply 59 the played move's value is higher than every listed move. At ply 71 the list is not ordered by win %. At ply 92, Qb3+ is labelled "good" even though it misses mate in one (row 21).
- Its "missed win" band is a rule it set for itself (L11), not an engine fact. It flags 8...Nc6, 17...Rfc8 and 12...Nxf3+ on that rule, and the notes do not share that framing.
