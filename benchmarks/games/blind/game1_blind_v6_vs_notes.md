# Comparison: blind analysis vs Netognos's notes (alvieupnext - Netognos, 2026-12-06)

Files compared:
- Blind: /home/claude/blind_run3/blind_analysis.md
- Notes: /home/claude/chess-training/benchmarks/games/netognos_2026-12-06_notes.json

The 19 note entries were split into 34 distinct points. The aside "played deliberately to show the idea" (28...Rxb7) is a remark about the player's intent, not a chess claim, so it is not scored.

## Points table

| # | Point (from notes) | Notes move | Verdict | Notes evidence | Blind evidence |
|---|---|---|---|---|---|
| 1 | Bishop develops before ...e6 locks it in | 3...Bg4 | NONE | "Develops the bishop before ...e6 locks it in" | "expects 4. Ne5 Bd7, with the knight gaining a tempo on the bishop" (only a drawback is given) |
| 2 | Pins Nf3 to the queen once e3 is played | 3...Bg4 | NONE | "pins the f3 knight to the queen as soon as e3 is played" | No mention of a pin anywhere in the 3...Bg4-7.Bd3 entries |
| 3 | Critical alternative is ...c5, hitting d4 before White's setup is complete | 3...Bg4 | PARTIAL | "The critical alternative against the London is ...c5 (hits d4...)" | "The engine prefers 3... c5 or 3... e6." (same move, no reason) |
| 4 | ...Bd6 asks White whether to trade; each recapture changes the structure | 5...Bd6 | NONE | "Asks White whether to trade; each recapture changes the structure" | "The engine expects 6. Bxd6." (the recaptures are not discussed) |
| 5 | Bg3 moves the bishop twice, a lost tempo that matters for castling | 6.Bg3 | NONE | "Moves the bishop twice (lost tempo), relevant for the castling decision" | "The purpose is to keep the f4 bishop from being exchanged." (tempo not mentioned) |
| 6 | Doubtful whether avoiding ...Bxf4 exf4 is worth the tempo | 6.Bg3 | PARTIAL | "question whether avoiding ...Bxf4 exf4 is worth the tempo" | "keep the f4 bishop from being exchanged. The engine prefers 6. Bxd6" (same doubt, but the tempo/structure reason is missing) |
| 7 | Bd3 ignores the pin on f3; Be2 was better | 7.Bd3 | PARTIAL | "Does nothing about the pin on f3 ...; Be2 was better." | "The engine prefers 7. Be2 ... The facts do not say why e2 is a better square" |
| 8 | Bd3 placement later lets ...dxc4 come with tempo | 7.Bd3 | NONE | "Its placement later allows ...dxc4 with tempo." | Not stated; the 8...Nc6 line contains dxc4 but no tempo on d3 |
| 9 | c4 stops ...c4 | 8.c4 | NONE | "Stops ...c4" | "c4 fits White's listed queenside plan" (no ...c4 idea) |
| 10 | c4 runs into ...dxc4 with tempo on Bd3; d4 becomes weak | 8.c4 | PARTIAL | "with the bishop on d3, ...dxc4 comes with tempo and d4 becomes weak" | "8. c4 ... mistake (11.6 lost) ... Slow play gives the opponent time" (verdict right, generic reason) |
| 11 | Castling is a missed tactic: d4 falls | 9.O-O | FULL | "A missed tactic, not a strategic error: d4 falls" | "9... cxd4 10. exd4 Nxd4 ... White loses a pawn" |
| 12 | Reason: Nf3 is pinned, so it defends d4 only on paper | 9.O-O | NONE | "the f3 knight is pinned and only defends on paper" | "The overloaded d2 knight (guarding f3 and c4) is the reason" (different reason) |
| 13 | Castling itself is not the error; passing would cost about the same | 9.O-O | PARTIAL | "(passing costs about the same)" | "The facts' threat_if_pass shows what castling ignores: 9... cxd4" (uses the pass threat, does not say castling is neutral) |
| 14 | c5 has a clear plan: 3-vs-2 queenside majority for a passed pawn | 12.c5 | NONE | "queenside majority 3 vs 2 to make a passed pawn" | "c5 stops ...b5 but 'gives the enemy side a passed pawn on d5'" |
| 15 | c5 is refuted at once by ...Qa5 (wins material) | 12.c5 | NONE | "Black's ...Qa5 refutes it at once (wins material)" | "12. c5 (White): 34.8 to 33.1, good (1.7 lost)" (contradicts) |
| 16 | ...Nxf3+ trades the active knight for nothing | 12...Nxf3+ | PARTIAL | "Trades the active knight for nothing" | "the check-and-trade gives up most of Black's edge" (verdict matches; frames the knight as attacked, not active) |
| 17 | gxf3 gains a tempo on the g4 bishop | 13.gxf3 | FULL | "gxf3 gains a tempo on the bishop" | "the f3 pawn now attacks the bishop on g4" |
| 18 | gxf3 fixes White's king/structure | 13.gxf3 | NONE | "fixes White's king/structure" | "It doubles White's f-pawns." (presents it as damage; the notes' wording is ambiguous) |
| 19 | 12...Qa5 was the strong move | 12...Nxf3+ | FULL | "12...Qa5 was the strong move." | "The engine's choices were the calm 12... Qa5 (13. Qc1 Bxf3 14. b4 Qxb4" |
| 20 | ...a5 is a lever from the side with fewer pawns that breaks White's connected pawns and creates weaknesses | 15...a5 | PARTIAL | "breaks White's connected queenside pawns and creates weaknesses" | "This lever hits b4 ... the queen is overloaded guarding b4 and d7." (tactical reason, not the structural one) |
| 21 | ...Ne8 prepares ...Nd6, covering b5/c4 against Bb5 | 20...Ne8 | PARTIAL | "Prepares ...Nd6, covering b5/c4 (against Bb5)" | "The facts give no plan link. The engine's line has the knight heading for d6" |
| 22 | Rb6 stops the ...Nd6 plan | 21.Rb6 | NONE | "Stops the ...Nd6 plan (the rook covers d6)." | "21. Rb6 ... The facts give no purpose." |
| 23 | ...Bg6 misses White's Bb5-Bc6 idea | 21...Bg6 | NONE | "misses White's Bb5-Bc6 idea" | "It threatens the bishop on d3 ('White would lose a bishop')." |
| 24 | The engine prefers ...g5; this needs explaining | 21...Bg6 | PARTIAL | "why the engine prefers ...g5 needs explaining" | "The engine prefers 21... g5 22. Nb3 (51.7)" (same move, no explanation) |
| 25 | Kg2 prepares Rb7: after ...Rxb7 axb7, ...Rxa1 is no longer check | 27.Kg2 | NONE | "...Rxa1 is no longer check, so the pawn promotes" | "Kg2 goes the other way at almost no cost." (contradicts) |
| 26 | ...Rxb7 is wrong: axb7 puts a pawn on the 7th | 28...Rxb7 | FULL | "axb7 puts a pawn on the 7th" | "turns White's a-pawn into a far-advanced passed pawn on b7" |
| 27 | 28...d2 was the real move | 28...Rxb7 | FULL | "28...d2 was the real move." | "The engine's choices were 28... d2 29. Ne4 e5 30. Nxd2 f6 (51.1)" |
| 28 | The king itself stops the d-pawn | 30.Kf1 | FULL | "The king itself stops the d-pawn." | "It brings the king toward the d-pawn, in line with the blockade" |
| 29 | ...Na6 gives the rook for the knight but keeps b8 blocked: a practical try | 32...Na6 | PARTIAL | "keep b8 blocked: a practical choice that asks White to be accurate" | "the engine's line is 33. Nxb8 Nxb8, leaving the b7 pawn alive." (no practical point; calls it a 4.1 loss) |
| 30 | Only Nxb8 keeps the advantage | 33.Nxb8 | FULL | "only Nxb8 keeps the advantage" | "33. Ke1 (79.1) and 33. f4 (51.7) are much worse." |
| 31 | Rc8 is an in-between move against the knight that guards b8, so the pawn can queen | 36.Rc8 | FULL | "the rook goes after the knight that guards b8, so that the pawn can promote" | "attacks the undefended knight on c6 ... 37. Rxc6 Kxc6 38. b8=Q" |
| 32 | Rxc6 gives the rook for the knight that sees b8 | 37.Rxc6 | FULL | "Rook sacrifice for the knight that sees b8" | "White gives the rook for the knight so the b-pawn can promote." |
| 33 | Promoting at once (b8=Q Nxb8 Rxb8) leaves only a rook; this way White gets a queen | 37.Rxc6 | NONE | "promoting at once (b8=Q Nxb8 Rxb8) leaves only a rook" | Not compared; only "overloaded (guarding b8 and d8)" |
| 34 | Missed 47.Qa6# | 47.Qb3+ | FULL | "Missed 47.Qa6# (mate in one)." | "47. Qa6# mated at once." |

## Totals

| Verdict | Count |
|---|---|
| FULL | 10 |
| PARTIAL | 10 |
| NONE | 14 |
| **Total points** | **34** |

FULL or PARTIAL: 20 of 34 = **58.8%** (FULL alone: 29.4%).

## EXTRA: moves the blind analysis flags that the notes do not mention (top 15)

1. **8...Nc6** (mistake, 10.8): Black missed 8...cxd4 9.exd4 dxc4 10.Nxc4 Bb4+, or 8...Bxg3.
2. **9...Bxg3**: rated best, played to stop 10.cxd5.
3. **10.hxg3**: the structure facts (doubled g-pawns, half-open h-file, broken king shelter).
4. **10...cxd4 / 11...Nxd4**: the d2 knight is overloaded (guarding f3 and c4).
5. **14.Qa4**: 4.8 lost; 14.Kg2 was better, to guard the king.
6. **14...Qc7**: the engine wanted 14...Nd7 heading for c5.
7. **16.Rfb1** (inaccuracy): the rook belonged on c1.
8. **17...Rfc8** (inaccuracy): allows 18.Qxb7, winning back the b7 pawn.
9. **18...Qxb7**: the engine preferred 18...Qxc5.
10. **22.Bxg6**: the engine preferred 22.Nb3, ignoring the bishop threat.
11. **26...d4**: the engine preferred 26...g5.
12. **31...Kf7**: the engine preferred 31...e5, giving back the exchange.
13. **35...Nc6**: the engine preferred 35...Kd7/Kd6, giving up the knight for the b-pawn.
14. **39.Qb5+**: 39.Qd8+ wins the d-pawn at once.
15. **40...Kc3**: allows a forced mate in 21.

## Where the blind analysis is weak

The blind analysis is strong on concrete calculation. It catches the tactic on d4 after 9.O-O, the strength of 12...Qa5, the axb7 disaster, Kf1 against the d-pawn, the Rc8/Rxc6 promotion idea and the missed 47.Qa6#. It is weak on reasons. Where the source facts give no motive, the entries say only "the engine prefers X" or "the facts do not say why" (3...c5, 7.Be2, 20...Ne8, 21.Rb6, 21...g5). Elsewhere they fill the gap with templated plan text: "slow play gives the opponent time... the solution is forcing", "serves White's listed plan", "pushes the passed pawn". As a result it misses most of the positional and prophylactic ideas the player saw: the f3 pin as the real reason d4 falls (it names a d2-knight overload instead), the tempo cost of Bg3, ...dxc4 gaining a tempo on Bd3, the purpose of Rb6, the Bb5-Bc6 idea, and the queenside-majority plan behind 12.c5. Its loss-threshold labels also lead it to contradict the player on two moves. It calls 12.c5 "good" although ...Qa5 refutes it, and it describes 27.Kg2 as aimless when it actually prepares Rb7 by taking the king off the back-rank check. A purely numerical scale also cannot express ideas like the practical value of 32...Na6 or why 37.Rxc6 beats promoting at once.
