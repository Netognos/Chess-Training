# Openings (11 concepts)

Generated from `knowledge/concepts/*.yaml` by `research/scripts/gen_knowledge_docs.py`. Edit the YAML, not this file.

## Opening principles (`opening-principles`)

**Definition.** Develop pieces quickly toward the centre, fight for the central squares, castle early, do not move the same piece twice without a reason, do not bring the queen out early.

These guidelines save time; theory knows many exceptions, each justified by a concrete reason (a pawn grab that cannot be punished, a tempo-gaining queen move).

**Preconditions:** first 10–15 moves
**How it is identified:** Principle tags per move (research/nnue_explain/teach.py principle_tags). (detector `principles`)
**Decision-making:** When out of book, choose the principled move and check it tactically.
**Misconceptions:** Book moves that break a principle are justified by concrete play not exceptions to "understanding".
**Related:** development, centre-control, castling, tempo
**Sources:** J. R. Capablanca Chess Fundamentals (1921, public domain in the US)

## Carlsbad structure (`carlsbad`)

**Definition.** White pawns d4 and e3 (c-pawn exchanged), Black pawns d5 and c7/c6 (e-pawn exchanged on d5), typical of the Queen's Gambit Declined Exchange Variation.

White's main plan is the minority attack (b4–b5) to leave Black a weak c-pawn; alternatives are central play with f3 and e4, or a kingside attack. Black looks for kingside play (…Ne4, …f5) or the …c5 break.

**How it is identified:** White pawn d4 and no c-pawn; Black pawns d5 and c6/c7, no e-pawn. (detector `structure_carlsbad`)
**Decision-making:** White: Rb1, b4, b5; Black: Ne4/f5 or a timely …b5.
**Plans:** minority attack b4-b5; central break e4 after f3; kingside attack
**Breaks:** b4-b5; e3-e4; ...c6-c5; ...f7-f5
**Tactics:** Ne5 jumps; sacrifices on h7 when Black's knight leaves f6
**Mistakes:** Black allowing b5xc6 with a backward c-pawn and no counterplay
**Middlegame:** heavy pieces on the c- and e-files
**Endgame:** the weak c6/c-pawn decides rook endings
**Related:** minority-attack, pawn-break, backward-pawn, → minority-attack
- Example `rnbqkb1r/ppp2ppp/5n2/3p4/3P4/2N5/PP2PPPP/R1BQKBNR w KQkq - 0 5`

## Isolated queen's pawn structure (`iqp-structure`)

**Definition.** One side has an isolated d-pawn (usually on d4 or d5) after an exchange on d5 or c5.

The IQP side has space, open files and outposts on e5/c5; it attacks (d4-d5 break, kingside). The other side blockades d5/d4, trades pieces and aims for an endgame where the pawn is weak.

**How it is identified:** Isolated d-pawn on the board. (detector `structure_iqp`)
**Decision-making:** With the IQP keep pieces and attack; against it trade and blockade.
**Plans:** d4-d5 break; kingside attack with Bd3/Qd3 battery; rook lift
**Breaks:** d4-d5
**Tactics:** d5 break opening lines; sacrifices on e6/f7
**Mistakes:** trading pieces as the IQP side without reason
**Middlegame:** pieces on e5 and c5 outposts
**Endgame:** the isolated pawn becomes a target
**Related:** isolated-pawn, blockade, initiative, → isolated-pawn
- Example `rnbqk2r/pp2bppp/4p3/3n4/3P4/2N2N2/PP3PPP/R1BQKB1R w KQkq - 0 8`

## London System setup (`london-pyramid`)

**Definition.** White plays d4, Bf4, e3, Nf3, c3, Bd3, Nbd2 regardless of Black's setup, the bishop developed outside the pawn chain.

Solid and easy to learn. Black's most testing answer is an early …c5 (often with …Nc6, …Qb6 against b2), before White completes the setup; …Bd6 challenges the f4 bishop. In the project's reference game Black used …Bg4 (pinning Nf3 once e3 is played) and …Bd6.

**How it is identified:** Opening name from the Lichess list or the move pattern d4 + Bf4 early.
**Decision-making:** As Black hit d4 early with ...c5; as White meet ...Qb6 with Qb3 or Qc1/Nbd2 preparations.
**Misconceptions:** The London is not "safe against everything": ...c5 and ...Qb6 create concrete problems.
**Plans:** White: e4 or Ne5 + f4 kingside play; Black: ...c5, ...Nc6, ...Qb6, ...Bd6
**Breaks:** ...c5; ...e5; White e3-e4
**Tactics:** ...Qb6 hitting b2; ...Bxf4 exf4 doubled pawns; pins with ...Bg4
**Mistakes:** White moving the f4 bishop twice (Bg3) when not needed; Bd3 before c3 allowing ...c4/...dxc4 with tempo
**Middlegame:** queenside majority play after an early c5 exchange
**Related:** opening-principles, pawn-chain
- Example `rnbqkb1r/pp2pppp/5n2/2pp4/3P1B2/5N2/PPP1PPPP/RN1QKB1R w KQkq - 0 4`

## French Advance structure (`french-advance-chain`)

**Definition.** White pawns d4–e5 (chain), Black pawns e6–d5.

White has kingside space; Black attacks the base d4 with ...c5, ...Nc6, ...Qb6 and sometimes the head e5 with ...f6.

**How it is identified:** White pawns d4 e5, Black pawns d5 e6.
**Decision-making:** Black: attack the base; White: support d4 and play on the kingside.
**Plans:** Black: ...c5, ...Nc6, ...Qb6, ...f6; White: c3, Nf3, Bd3, kingside play
**Breaks:** ...c5; ...f6
**Tactics:** Bxh7+ ideas when Black's knight leaves f6; ...Qb6 against b2/d4
**Mistakes:** Black's light-squared bishop stuck behind e6 with no plan
**Middlegame:** opposite-wing play
**Endgame:** Black's bad light-squared bishop
**Related:** pawn-chain, pawn-break, good-bad-bishop, → pawn-break
- Example `r1b1kbnr/pp3ppp/1qn1p3/2ppP3/3P4/2P2N2/PP3PPP/RNBQKB1R w KQkq - 3 6`

## Open Sicilian structure (`sicilian-open`)

**Definition.** After 1.e4 c5 2.Nf3 and 3.d4 cxd4 4.Nxd4: Black has a central pawn majority (d- and e-pawns) and a half-open c-file; White has a lead in development and space.

Typical dynamic imbalance: White often attacks on the kingside (f4, g4), Black counterattacks on the queenside along the c-file (...b5, ...Rc8, exchange sacrifice on c3).

**How it is identified:** Black c-pawn exchanged for White d-pawn early.
**Decision-making:** Opposite-wing races; count tempi.
**Plans:** White: f4/g4/f5 attack; Black: ...b5, ...Rc8, ...Rxc3
**Breaks:** ...d5; ...b5; White f5/e5
**Tactics:** ...Rxc3 exchange sacrifice; Nd5 sacrifices
**Mistakes:** slow moves in opposite-castling races
**Middlegame:** race of attacks
**Endgame:** Black's central majority is an asset
**Related:** open-file, exchange-sacrifice, initiative
- Example `rnbqkb1r/1p2pppp/p2p1n2/8/3NP3/2N5/PPP2PPP/R1BQKB1R w KQkq - 0 6`

## King's Indian closed centre (`kings-indian-structure`)

**Definition.** White pawns c4, d5, e4; Black pawns d6, e5 (after d4-d5), with Black's bishop on g7.

Locked centre, play on the wings: White on the queenside (c5 break), Black on the kingside (...f5, ...f4, ...g5).

**How it is identified:** White pawns d5 e4, Black d6 e5.
**Decision-making:** Play on the wing your chain points to.
**Plans:** White c5 break; Black ...f5-f4-g5 attack
**Breaks:** c4-c5; ...f7-f5
**Tactics:** ...f4 and ...g4 sacrifices against White's king
**Mistakes:** opening the side where the opponent is stronger
**Middlegame:** race
**Endgame:** Black's "bad" g7 bishop can become strong after ...f5 exchanges
**Related:** pawn-chain, pawn-break, space
- Example `r1bq1rk1/ppp1npbp/3p1np1/3Pp3/2P1P3/2N2N2/PP2BPPP/R1BQ1RK1 w - - 1 9`

## Maróczy bind (`maroczy-bind`)

**Definition.** White pawns c4 and e4 against a Sicilian structure without Black's c-pawn, restricting ...b5 and ...d5.

Space advantage for White; Black plays slowly (...a5, ...Nd7-c5) and hopes for a later ...b5 or ...d5 break.

**How it is identified:** White pawns c4 e4, no d-pawn for White, Black d6 without c-pawn.
**Decision-making:** Black trades pieces to reduce the cramping effect.
**Plans:** White: keep the bind, Nd5; Black: ...a5, ...Nc5, piece trades
**Breaks:** ...b5; ...d5; ...f5
**Mistakes:** Black playing ...d5 too early when it loses a pawn
**Middlegame:** manoeuvring
**Endgame:** White's space often persists
**Related:** space, restriction
- Example `r1bqkbnr/pp1ppp1p/2n3p1/8/2PNP3/8/PP3PPP/RNBQKB1R b KQkq - 0 5`

## Stonewall structure (`stonewall`)

**Definition.** Pawns on d5, e6, f5, c6 (Black) or d4, e3, f4, c3 (White).

Strong grip on e4 (e5), but a weak e5 (e4) square and a bad light-squared (dark-squared) bishop.

**How it is identified:** The four-pawn pattern.
**Decision-making:** The side with the Stonewall occupies e4 (e5) with a knight; the opponent trades the good bishop and occupies the hole.
**Plans:** Ne4/Ne5 outpost; kingside attack
**Breaks:** ...c5; ...e5 (or c4; e4)
**Mistakes:** leaving the bad bishop without a role
**Middlegame:** outpost battles
**Endgame:** bad bishop vs good knight
**Related:** outpost, good-bad-bishop, weak-square
- Example `rnbqkb1r/pp4pp/2p1pn2/3p1p2/2PP4/5NP1/PP2PPBP/RNBQK2R w KQkq - 0 6`

## Caro-Kann / Slav structure (`caro-slav-structure`)

**Definition.** Black pawns c6 and d5 with the light-squared bishop developed outside the chain before ...e6.

Solid; Black's minor pieces are fine, but counterplay needs the ...c5 or ...e5 break.

**How it is identified:** Black pawns c6 d5 with the c8 bishop developed.
**Decision-making:** Develop the bishop first, then ...e6; prepare ...c5.
**Plans:** ...Bf5/...Bg4; ...e6; ...Nd7; ...c5
**Breaks:** ...c5; ...e5
**Mistakes:** ...e6 before the bishop is out
**Middlegame:** solid manoeuvring
**Endgame:** often good for Black's structure
**Related:** good-bad-bishop, pawn-break
- Example `rn1qkbnr/pp2pppp/2p5/5b2/3PN3/8/PPP2PPP/R1BQKBNR w KQkq - 1 5`

## Hedgehog (`hedgehog`)

**Definition.** Black pawns a6, b6, d6, e6 behind White's c4/e4 pawns.

Black accepts less space but keeps the ...b5 and ...d5 breaks; White must avoid over-pressing.

**How it is identified:** The pawn pattern.
**Decision-making:** Black waits and strikes with ...b5/...d5 at the right moment.
**Plans:** ...b5; ...d5 breaks
**Breaks:** ...b5; ...d5
**Tactics:** sudden breaks opening lines against White's centre
**Mistakes:** White pushing pawns and creating weaknesses
**Middlegame:** manoeuvring
**Related:** space, pawn-break, maroczy-bind
- Example `rn1qk2r/1b2bppp/pp1ppn2/8/2PQP3/2N2NP1/PP3PBP/R1B2RK1 w kq - 0 10`
