# Tactics (25 concepts)

Generated from `knowledge/concepts/*.yaml` by `research/lab/scripts/gen_knowledge_docs.py`. Edit the YAML, not this file.

## Pin (`pin`)

**Definition.** A line piece attacks an enemy unit that cannot (absolute pin) or should not (relative pin) move, because a more valuable unit stands behind it on the same line.

The pinned unit still exists but has lost part of its function. It often cannot defend, block or recapture, so everything it guards becomes weaker. Pins are exploited by attacking the pinned unit again (especially with pawns) or by using the squares it no longer controls.

**Preconditions:** a bishop; rook or queen on a line with two enemy units; the rear unit worth more than the front one (or the king)
**How it is identified:** After the move, a slider attacks an enemy unit and the first unit behind it on the same ray is the king or a unit of higher value. (detector `det_pin`)
**Decision-making:** Count a pinned defender as half a defender at most; attack it again; do not rely on your own pinned pieces to recapture.
**Misconceptions:** A relatively pinned piece can still move if the resulting loss is smaller than what it wins. A pinned piece still gives check and still attacks squares for the purpose of king moves (it can stop the enemy king).
**Related:** skewer, x-ray, overloading, removing-the-defender, → winning-material, → mating-attack
- Puzzle [3oafd](https://lichess.org/training/3oafd) (rating 583): `r1b3k1/ppp2rpp/8/4R3/2B5/7P/PP1q1PP1/R5K1 w - - 0 18`
- Puzzle [JGaAO](https://lichess.org/training/JGaAO) (rating 1757): `r4rk1/6pp/pq2p3/1p2p1b1/2n1P2P/2N3P1/PPR1QPB1/3R2K1 b - - 0 23`
- Puzzle [4UdEU](https://lichess.org/training/4UdEU) (rating 2283): `rn2k3/3p1pp1/4p1p1/2bB3P/8/pNQ2PB1/qP5P/2KRR3 b q - 0 23`
**Sources:** W. Steinitz The Modern Chess Instructor (1889, public domain (idea origin))

## Skewer (`skewer`)

**Definition.** A line piece attacks a valuable unit which has to move, exposing a less valuable unit behind it on the same line.

The reverse of a pin. Typical with checks along a rank or diagonal; in endgames with a rook or queen against an exposed king and a loose piece.

**Preconditions:** two enemy units on one line; the front one worth more or being the king
**How it is identified:** After the move a slider attacks an enemy unit and the next unit behind it on the ray is enemy and lower in value; the front unit must move (king) or is worth more. (detector `det_skewer`)
**Decision-making:** Keep the king and loose pieces off the same lines in open positions.
**Misconceptions:** A skewer only wins material if the rear unit is not defended or is worth more than the attacker.
**Related:** pin, x-ray, fork, → winning-material
- Puzzle [0wGew](https://lichess.org/training/0wGew) (rating 776): `8/8/p1r2k2/6p1/5pK1/P1p2P2/7R/8 w - - 0 55`
- Puzzle [33fzK](https://lichess.org/training/33fzK) (rating 1111): `8/pp4R1/1b5p/4k3/4P3/1BP5/Pr5P/7K b - - 0 32`
- Puzzle [JVhPe](https://lichess.org/training/JVhPe) (rating 1814): `5rk1/5ppp/rp1q4/1R2nP2/3pp1n1/6P1/P1PBNPK1/1Q5R w - - 0 28`

## Fork (double attack by one unit) (`fork`)

**Definition.** One unit attacks two or more enemy targets at once, so that the opponent cannot save them all.

A target counts only if it is undefended, worth more than the attacker, or the king. Knights and pawns fork most often because their attacks cannot be blocked; queen forks often combine a check with an attack on a loose piece.

**Preconditions:** two or more real targets reachable by one unit; the forking unit not simply captured
**How it is identified:** After the move, the moved unit attacks at least two enemy units that are undefended, more valuable than it, or the king, and it cannot be taken safely. (detector `det_fork`)
**Decision-making:** Before every move, look for squares where your opponent's knight or queen would attack two of your loose units.
**Misconceptions:** Attacking two defended pieces of equal value is not a fork. A forking piece that can simply be captured is a trade offer, not a fork.
**Related:** double-attack, decoy, overloading, → winning-material
- Puzzle [6k8Yl](https://lichess.org/training/6k8Yl) (rating 503): `r1b1r2k/4P3/p4n2/1ppp2n1/8/1P2P3/PBPP2PP/RN4K1 w - - 1 22`
- Puzzle [1Se0z](https://lichess.org/training/1Se0z) (rating 1173): `5R2/4q1pk/3p3p/2pPp3/1pP1P1P1/1Pr5/6K1/5Q2 w - - 4 45`
- Puzzle [24c1D](https://lichess.org/training/24c1D) (rating 1701): `2b2rk1/2Q2ppp/p7/1p1p2q1/8/8/P5PP/4RRK1 w - - 3 27`

## Double attack (`double-attack`)

**Definition.** A single move creates two separate threats (two attacked units, or an attack plus a mate threat), possibly by two different units.

Wider than a fork. A discovered attack is a common way to create one: the moving unit makes one threat, the unmasked piece another.

**Preconditions:** two threats after one move
**How it is identified:** After the move, at least two of the opponent's units are newly attacked and en prise, or a mate threat plus one en prise unit.
**Decision-making:** Look for moves that make two threats at once; defend against the stronger one and check whether the other is real.
**Misconceptions:** A "threat" that can be ignored (because the opponent has a stronger counter-threat) does not count.
**Related:** fork, discovered-attack, → winning-material, → mating-attack

## Discovered attack / discovered check (`discovered-attack`)

**Definition.** A unit moves off a line and thereby unmasks an attack by a line piece behind it.

The moving unit is free to make its own threat or capture; if the unmasked attack is a check (discovered check) the opponent must deal with the check first, and the moving unit can go almost anywhere. A double check is the extreme case: only a king move answers it.

**Preconditions:** own slider behind own unit on a line towards an enemy target
**How it is identified:** After the move, a friendly slider newly attacks an enemy unit through the square the moved unit left. (detector `det_discovered`)
**Decision-making:** Be alert when an enemy slider and your king or queen are on one line with only an enemy unit between them.
**Misconceptions:** The moving piece itself often looks "hanging"; it is not if the discovered threat is bigger.
**Related:** double-attack, double-check, x-ray, → winning-material, → mating-attack
- Puzzle [9sw0i](https://lichess.org/training/9sw0i) (rating 581): `2k2r2/ppp5/6qp/2pP2p1/P1P1rp2/7P/2Q2PPB/R3R1K1 b - - 3 24`
- Puzzle [0STgr](https://lichess.org/training/0STgr) (rating 1421): `5rk1/ppq3p1/3bPn1p/2p2Q2/P1N1p3/2B5/1P3KPP/R3R3 b - - 0 22`
- Puzzle [ORpZH](https://lichess.org/training/ORpZH) (rating 2099): `5Q2/1pk1B3/3p4/2pqp3/8/1P1b2PP/1P5K/8 w - - 2 45`

## Double check (`double-check`)

**Definition.** A move that gives check with two pieces at once.

Neither check can be blocked and both checkers cannot be captured at the same time, so the king must move. That makes double check the strongest forcing move and the base of many mating combinations.

**Preconditions:** discovered check where the moving piece also checks
**How it is identified:** After the move the opponent's king is attacked by two units. (detector `det_double_check`)
**Decision-making:** When a discovered check is available, look first for the version that is also a double check.
**Related:** discovered-attack, mating-attack, → mating-attack
- Puzzle [4HZUe](https://lichess.org/training/4HZUe) (rating 1215): `1rr3k1/6pp/8/3Nqp2/1PQ1p3/P6P/5P2/1K4R1 w - - 1 35`
- Puzzle [AaP1l](https://lichess.org/training/AaP1l) (rating 1337): `2r4r/1p3Nbp/p1n1Q1p1/7n/5k2/8/PqP2BPP/R4RK1 w - - 1 26`
- Puzzle [435tw](https://lichess.org/training/435tw) (rating 1411): `5r1k/pp4pB/2pb3p/3p4/3P3N/6P1/PPQ2qPK/8 w - - 0 26`

## X-ray (attack or defence through a unit) (`x-ray`)

**Definition.** A line piece acts through another unit on the same line, attacking or defending the square behind it once the unit in between is exchanged or moves.

Typical in exchanges on one square along a file: a rook behind its own queen, or a rook "seeing through" an enemy rook to the square behind it.

**Preconditions:** two units on one line with a third behind
**How it is identified:** In an exchange line, a capture is recaptured by a piece that was behind another unit on the same line.
**Decision-making:** Count x-ray attackers and defenders when calculating exchanges on a square.
**Misconceptions:** A square defended "once" can be defended twice by an x-ray.
**Related:** pin, skewer, removing-the-defender, → winning-material
- Puzzle [6pgOB](https://lichess.org/training/6pgOB) (rating 1387): `2r3k1/p1r2pp1/Qp1qp2p/n3N3/P2P4/4P3/5PPP/1RR3K1 w - - 5 21`
- Puzzle [1fUSf](https://lichess.org/training/1fUSf) (rating 1432): `2r1r1k1/p4ppp/8/8/6Q1/3R4/PP3PPP/2R3K1 b - - 0 23`
- Puzzle [iJYcU](https://lichess.org/training/iJYcU) (rating 2702): `4k3/4bp2/4p3/1p1pP3/2pN2Q1/2q1P1P1/r4PP1/3R1K2 w - - 0 22`

## Removing (capturing) the defender (`removing-the-defender`)

**Definition.** Capturing or exchanging the unit that protects a target, so that the target becomes undefended.

The first capture may lose material on its own; the gain comes on the next move when the now unprotected target falls or a mate square becomes unguarded.

**Preconditions:** a target with exactly one real defender
**How it is identified:** Our capture removes the only defender of an enemy unit or mating square, and the next move of ours in the line exploits that square. (detector `det_remove_defender`)
**Decision-making:** For every enemy target ask "who defends it?" and whether that defender can be taken or exchanged.
**Related:** deflection, overloading, pin, → winning-material, → mating-attack
- Puzzle [0KOm6](https://lichess.org/training/0KOm6) (rating 1336): `2kr3r/1b3p1p/1P2p1p1/3p4/P4PPP/2bpP3/3N3R/R3K3 w Q - 0 22`
- Puzzle [2Y93S](https://lichess.org/training/2Y93S) (rating 1722): `r4rk1/2p2qpp/p1n3p1/1P2R1P1/2nP3P/1BB5/1P2QP2/R5K1 b - - 0 25`
- Puzzle [DjUja](https://lichess.org/training/DjUja) (rating 2290): `rn2k2r/1p2bp2/p2p2pp/q1pP1b2/2Q2B2/2NBPN2/PP3PPP/R3K2R b KQkq - 3 13`

## Deflection (`deflection`)

**Definition.** Forcing (by capture, check or threat) an enemy unit away from the square or line it guards.

Unlike capturing the defender, the defender survives but is lured to a square where it no longer does its job. Often a sacrifice that the opponent must accept.

**Preconditions:** an enemy unit with an important defensive duty; a forcing move that makes it leave
**How it is identified:** In the solution line, an enemy unit that guarded a square/unit captures or moves away because it is forced, and the next move exploits what it guarded. (detector `det_deflection`)
**Decision-making:** When a defender has one important duty, look for a forcing move that pulls it elsewhere.
**Related:** decoy, overloading, removing-the-defender, → winning-material, → mating-attack
- Puzzle [0uEyC](https://lichess.org/training/0uEyC) (rating 886): `r3n1k1/1b2bpp1/1q5p/3pNB2/p1pP1PPP/Pn2P3/1PQ5/1R1R2K1 w - - 1 25`
- Puzzle [00UEs](https://lichess.org/training/00UEs) (rating 1567): `8/3R3p/6p1/4k3/2Bnp3/1P5P/P6r/4K3 w - - 2 41`
- Puzzle [MoN3Z](https://lichess.org/training/MoN3Z) (rating 2236): `3bk3/6p1/2pQp2r/4P3/2pP1K2/2Pq1NB1/P5P1/1R3R2 b - - 8 36`

## Decoy (attraction) (`decoy`)

**Definition.** Forcing an enemy unit, usually the king or queen, onto a specific square where it can be attacked (forked, checked, mated).

The decoying move is normally a sacrifice on the target square. Lichess calls this "attraction".

**Preconditions:** a square where an enemy unit would be vulnerable; a forcing way to bring it there
**How it is identified:** In the line, an enemy unit captures onto a square and our next move attacks it there with a decisive threat. (detector `det_decoy`)
**Decision-making:** Ask where you would like the enemy king or queen to stand, and whether a sacrifice can bring it there.
**Related:** deflection, fork, mating-attack, → winning-material, → mating-attack
- Puzzle [6c8RO](https://lichess.org/training/6c8RO) (rating 1215): `r4r1k/2p3pp/4Q3/p2P1p2/Pp4b1/1q4P1/1P6/K4R1R w - - 2 29`
- Puzzle [0qCWx](https://lichess.org/training/0qCWx) (rating 1760): `8/p2R1rk1/2Q2q2/6p1/8/4PB1P/r4PP1/6K1 w - - 0 31`
- Puzzle [1c9QD](https://lichess.org/training/1c9QD) (rating 2206): `2kr2r1/ppp4p/2pb3q/5P2/Q7/2N2N2/PPP2PPP/3R1RK1 b - - 4 14`

## Overloading (`overloading`)

**Definition.** An enemy unit has two defensive tasks at once and cannot fulfil both.

Attacking one of the things it guards forces it to choose; the other task then fails.

**Preconditions:** one defender guarding two units or squares
**How it is identified:** One enemy unit is the only defender of two different units/squares that we attack or can attack. (detector `det_overloading`)
**Decision-making:** Map which enemy unit defends what; a unit with two jobs is a target.
**Related:** deflection, removing-the-defender, → winning-material

## Interference (`interference`)

**Definition.** Placing a unit on the line between an enemy line piece and the square it guards, cutting the connection.

The interposed unit is often sacrificed; whichever way it is captured, one enemy line is blocked.

**Preconditions:** an enemy slider defending along a line; an empty square on that line we can occupy
**How it is identified:** Our move lands between an enemy slider and a unit/square it defended, and that defence matters in the line.
**Decision-making:** When two enemy pieces defend along crossing lines, look for the crossing square.
**Related:** deflection, clearance, → winning-material, → promotion-tactic, → mating-attack
- Puzzle [5NbVr](https://lichess.org/training/5NbVr) (rating 1179): `r5rk/pp5n/2b1p2p/2ppPp1q/P1P2PpP/4P3/1PB1NQPK/3R1R2 b - - 0 27`
- Puzzle [6Q4iv](https://lichess.org/training/6Q4iv) (rating 1633): `3r4/p1Qb2k1/1p3qp1/3B4/NbP2P1p/1P5P/P5P1/3R3K b - - 9 33`
- Puzzle [27Y8z](https://lichess.org/training/27Y8z) (rating 2292): `2k5/ppr3p1/2q4p/8/1P2p3/1Qr5/P4PPP/2R2K2 w - - 0 24`

## Clearance (`clearance`)

**Definition.** Moving a unit away, often with tempo or as a sacrifice, to free a square or line for another unit.

The point of the first move is the second: the vacated square or opened line is what the attack needs.

**Preconditions:** own unit occupying a square/line that another own unit needs
**How it is identified:** In the line, our next move goes to or through the square our first move left. (detector `det_clearance`)
**Decision-making:** If a key square is occupied by your own piece, think about moving it away with tempo.
**Related:** interference, discovered-attack, → mating-attack, → winning-material
- Puzzle [2lSLi](https://lichess.org/training/2lSLi) (rating 1280): `8/3q2kr/4p1b1/1p1pPpP1/p1pP1BpR/P1P1K3/1P5Q/8 w - - 0 61`
- Puzzle [3wWIH](https://lichess.org/training/3wWIH) (rating 2412): `r4rk1/2q1bp2/p1b1p2Q/1pp1n3/4P3/P4NNP/1PP2PP1/R4RK1 w - - 1 19`
- Puzzle [q7QAg](https://lichess.org/training/q7QAg) (rating 2751): `1k1r4/1p3p2/p3pp1R/8/5P2/1P3QP1/P1Pq4/1K6 b - - 0 28`

## Zwischenzug (in-between move) (`zwischenzug`)

**Definition.** Instead of the expected move (usually a recapture), a forcing move is played first, and the expected move follows later under better circumstances.

Typical: a check or a bigger threat before recapturing. The opponent's planned sequence is disturbed.

**Preconditions:** an expected move that can wait; a forcing move available
**How it is identified:** An obvious recapture or reply was available, but the line inserts a check/threat first and then plays it. (detector `det_zwischenzug`)
**Decision-making:** Before recapturing automatically, check for checks and threats that improve the trade.
**Related:** desperado, removing-the-defender, → winning-material
- Puzzle [1yu9m](https://lichess.org/training/1yu9m) (rating 1094): `1k2r3/1pp1n1p1/1q3p2/pP2p2Q/P3P3/B1PP2P1/8/1K1n1R2 w - - 0 29`
- Puzzle [Ba68N](https://lichess.org/training/Ba68N) (rating 1726): `r1b2rk1/pp2qp2/5B2/3Pn3/3PP3/P2B4/6PP/R2QK2R b KQ - 0 17`
- Puzzle [IxKj8](https://lichess.org/training/IxKj8) (rating 2171): `2rr4/4qpk1/3ppbp1/1pn5/4P1pP/1P2NP2/PB1Q2K1/3RR3 w - - 0 27`

## Desperado (`desperado`)

**Definition.** A unit that is lost anyway sells itself as dearly as possible (captures something before being taken).

Common in mutual-attack positions with several pieces en prise.

**Preconditions:** a unit that cannot be saved
**How it is identified:** Our unit is attacked and cannot be saved; the line captures with it first.
**Decision-making:** When two pieces are attacked at once, look at captures by the doomed one.
**Related:** zwischenzug, → winning-material

## Trapped piece (`trapped-piece`)

**Definition.** A piece that is attacked (or can be attacked) and has no safe square to go to.

Bishops on a2/h7-type squares, knights on the rim and queens that grab pawns are frequent victims. A pawn move that cuts off the retreat often decides.

**Preconditions:** a piece with few squares; all of them controlled
**How it is identified:** The enemy piece is attacked by a cheaper unit or is undefended, and every move of it lands on an attacked square. (detector `det_trapped`)
**Decision-making:** Count a piece's safe squares before sending it deep into enemy territory.
**Related:** restriction, → winning-material
- Puzzle [0FAGI](https://lichess.org/training/0FAGI) (rating 1047): `r1r3k1/pQ3p2/2N1pq1p/3p2p1/3n4/7P/P4PP1/R3R1K1 w - - 0 26`
- Puzzle [96t0b](https://lichess.org/training/96t0b) (rating 1782): `4r2k/2p3p1/1p3r1p/2p1n3/4P2q/1B1PB2P/PPP1Q1PK/4R3 w - - 2 23`
- Puzzle [29ehz](https://lichess.org/training/29ehz) (rating 2151): `5r2/7p/p4Bk1/6P1/7P/4K3/PPP1p1r1/4R3 w - - 3 36`

## Hanging (loose) piece (`hanging-piece`)

**Definition.** A unit that is attacked and not (sufficiently) defended, so it can be taken for free.

Taking a hanging piece is the simplest tactic; "loose pieces drop off" (a maxim attributed to John Nunn) describes why undefended units are the raw material of most tactics.

**Preconditions:** an enemy unit attacked more often than defended; or attacked by a cheaper unit
**How it is identified:** Our capture wins material and the settled line keeps the gain. (detector `det_hanging`)
**Decision-making:** Check every capture the opponent leaves you; check that you do not leave any.
**Misconceptions:** A piece is not hanging if taking it loses something bigger (a trap or a back-rank mate).
**Related:** fork, double-attack, → winning-material
- Puzzle [HnKVF](https://lichess.org/training/HnKVF) (rating 411): `r7/R6p/6p1/K1kP4/2P2P2/3n2P1/7P/8 b - - 13 48`
- Puzzle [79IZA](https://lichess.org/training/79IZA) (rating 1268): `4Rrk1/1b4p1/1p5p/p1pP1pq1/2P5/3Q4/PP3PPP/1BR3K1 b - - 0 21`
- Puzzle [1rbCL](https://lichess.org/training/1rbCL) (rating 1853): `r4rk1/pp3pp1/4p2B/q2pb2Q/1n4P1/2N5/PP3P1P/R4RK1 w - - 0 18`

## Back-rank weakness / back-rank mate (`back-rank`)

**Definition.** A king on its first rank shut in by its own pawns can be mated by a rook or queen on that rank.

The defending side needs a piece that guards the back rank, or "luft" (a pawn move that gives the king a square). Many tactics deflect or overload the back-rank defender.

**Preconditions:** king on the back rank; escape squares blocked by own pawns; few defenders of the rank
**How it is identified:** Mate (or a decisive check) on the king's first rank with the king boxed in by own units. (detector `det_back_rank`)
**Decision-making:** In heavy-piece positions, make luft in time; count back-rank defenders before trading.
**Related:** deflection, overloading, mating-attack, → mating-attack
- Puzzle [2Yhfi](https://lichess.org/training/2Yhfi) (rating 405): `4r2k/p2R4/5pQp/6p1/2p5/8/Pb4PP/7K b - - 0 38`
- Puzzle [3xnIZ](https://lichess.org/training/3xnIZ) (rating 461): `2r3k1/1p3ppp/pn4b1/8/2P5/P3R3/7P/4R1K1 w - - 1 32`
- Puzzle [BnxII](https://lichess.org/training/BnxII) (rating 535): `6k1/p1p2ppp/8/1RN1r3/3b4/8/P1P2PPP/5K2 w - - 1 23`

## Promotion tactics (passed pawn on the 7th) (`promotion-tactic`)

**Definition.** Tactics whose point is to promote a pawn: deflecting the blocker, sacrificing a rook for the guard of the queening square, or an in-between move before promoting.

Typical example: a rook is given for the knight that guards the queening square, because promoting at once and letting the knight take would leave only a rook.

**Preconditions:** a passed pawn one or two steps from promotion
**How it is identified:** The line contains a promotion and the first move removes or deflects a guard of the promotion square. (detector `det_promotion`)
**Decision-making:** Count guards of the queening square; remove them first.
**Misconceptions:** Promoting at once is not always best: compare what is left after the recapture.
**Related:** deflection, removing-the-defender, zwischenzug, → winning-material
- Puzzle [3guzo](https://lichess.org/training/3guzo) (rating 607): `8/8/6K1/p7/7P/1k6/8/8 b - - 2 53`
- Puzzle [4XKH3](https://lichess.org/training/4XKH3) (rating 1849): `2r2k1n/p3r1R1/2p1pq1P/1pPp1p2/3PPP2/P2B1P2/1P5Q/2K5 w - - 5 32`
- Puzzle [JFu5l](https://lichess.org/training/JFu5l) (rating 2342): `8/p5pp/5p2/1p2kP2/1P4PP/2P1K3/P7/8 b - - 2 34`

## Sacrifice (`sacrifice`)

**Definition.** Voluntarily giving up material for a concrete or positional gain.

A real sacrifice is not regained by force at once (that is an exchange combination); positional sacrifices give lasting compensation (initiative, king attack, structure).

**Preconditions:** material given up; compensation that the engine confirms
**How it is identified:** Material drops by at least 2 within our first three moves (after the opponent's reply, not in the middle of an exchange), our moved piece is taken without immediate recapture, and the line ends level or better or in mate (the detector does not check the 0.5-pawn condition). (detector `det_sacrifice`)
**Decision-making:** Count the gain concretely; for positional sacrifices name the compensation.
**Misconceptions:** A "sacrifice" that wins the material back by force two moves later is a combination not a positional sacrifice.
**Related:** exchange-sacrifice, initiative, mating-attack, → mating-attack, → initiative
- Puzzle [Taqdf](https://lichess.org/training/Taqdf) (rating 433): `6rk/1b3p2/pq3Prp/1p1pp3/3P3Q/P5PR/1P2B2P/1R4K1 w - - 0 27`
- Puzzle [5E6zV](https://lichess.org/training/5E6zV) (rating 1966): `2kr3r/pppb1Qp1/2n1p2p/q7/4P2P/P6N/1PPR1PP1/2K2B1R b - - 0 15`
- Puzzle [j9YHW](https://lichess.org/training/j9YHW) (rating 2535): `8/4rkp1/1p3p2/3R2pK/p3P2b/3P1Q1R/q6P/8 b - - 5 41`

## Exchange sacrifice (`exchange-sacrifice`)

**Definition.** Giving a rook for a minor piece (bishop or knight).

Played to destroy a pawn structure, remove a key defender, gain a strong minor piece or open the king. Positional exchange sacrifices are judged by the long-term compensation.

**Preconditions:** rook can take a minor piece or be taken by it
**How it is identified:** Our rook captures a minor piece and is recaptured (or is captured by a minor piece) while the evaluation stays acceptable.
**Decision-making:** Ask whether the opponent's rook will ever become active; if not, the exchange may be worth less than the piece it removes.
**Related:** sacrifice, good-bad-bishop, → initiative

## Mating attack and mating patterns (`mating-attack`)

**Definition.** A sequence of forcing moves that ends in checkmate; mating patterns are recurring final positions (back-rank, smothered, Arabian, Anastasia, Boden, hook, dovetail, double-bishop).

Knowing the final pattern lets a player work backwards: which squares must be covered, which defenders removed. Lichess names the patterns and its tagger recognises them from the final position.

**Preconditions:** weakened king; more attackers than defenders near it
**How it is identified:** The engine announces mate; the final position is matched to a named pattern. (detector `det_mate`)
**Decision-making:** When the opponent's king is weak, count attackers versus defenders around it.
**Related:** back-rank, double-check, decoy, king-safety
- Puzzle [nbX5s](https://lichess.org/training/nbX5s) (rating 401): `5rk1/1p5p/p3brp1/2Qp4/8/2P5/P1B3RP/5RK1 b - - 0 31`
- Puzzle [5PPg0](https://lichess.org/training/5PPg0) (rating 618): `8/4pk1p/R1N2pp1/2P5/1P2b1P1/4P3/1r3P1P/6K1 b - - 0 29`
- Puzzle [0Rs8e](https://lichess.org/training/0Rs8e) (rating 941): `4rk1r/pbN2pp1/1p5p/2b3q1/3n4/2PB4/PP3PPP/RN2R1K1 w - - 0 17`
**Sources:** J. R. Capablanca Chess Fundamentals (1921, public domain in the US (idea reference))

## Perpetual check (`perpetual-check`)

**Definition.** A series of checks that the defending side cannot escape, leading to a draw by repetition.

A key defensive resource for the side that is behind in material.

**Preconditions:** exposed king; a checking piece that cannot be blocked or caught
**How it is identified:** Evaluation within 0.3 pawn and our first three moves in the line all give check (the detector does not test repetition). (detector `det_perpetual`)
**Decision-making:** When losing, look for checks on an exposed king; when winning, keep your king covered.
**Related:** defensive-resources, mating-attack, → draw

## Defensive resources (`defensive-resources`)

**Definition.** Moves that save a worse position: counter-attacks, in-between moves, stalemate tricks, perpetual check, fortress, returning material.

Lichess "defensive move" puzzles reward finding the only move that keeps the balance; the hardest defensive moves are quiet ones.

**Preconditions:** the side is under threat
**How it is identified:** The position is worse/threatened and exactly one move keeps the evaluation. (detector `det_defensive`)
**Decision-making:** When under attack, list every forcing move for both sides before choosing a passive defence.
**Related:** perpetual-check, fortress, prophylaxis, → draw
- Puzzle [0GkwE](https://lichess.org/training/0GkwE) (rating 816): `8/8/3R3p/3kp1pP/6P1/5K2/8/8 b - - 0 45`
- Puzzle [gBoOF](https://lichess.org/training/gBoOF) (rating 2118): `8/pp6/2b5/2P1R3/2kB3K/2P5/4rP2/8 b - - 0 47`
- Puzzle [KNTKJ](https://lichess.org/training/KNTKJ) (rating 2588): `8/8/6pp/ppk1pp2/4P3/P1PK1PP1/7P/8 w - - 0 45`

## Quiet move (in a combination) (`quiet-move`)

**Definition.** A move in a tactical sequence that is neither a check nor a capture, yet creates a decisive threat or takes away the defence.

Hard to find because forcing-move search skips it.

**Preconditions:** a threat that the opponent cannot meet
**How it is identified:** The first move is not a capture, check or promotion, does not directly attack an enemy piece, is not a move out of check, and the line wins >= 2 points or mates (the detector does not compare with alternatives). (detector `det_quiet`)
**Decision-making:** After checking captures and checks, look for moves that add an unstoppable second threat.
**Related:** prophylaxis, trapped-piece, → winning-material, → mating-attack
- Puzzle [3guzo](https://lichess.org/training/3guzo) (rating 607): `8/8/6K1/p7/7P/1k6/8/8 b - - 2 53`
- Puzzle [agECu](https://lichess.org/training/agECu) (rating 2390): `2r3k1/5p2/5Qp1/1p6/3RP2p/3P3P/2q3PK/8 w - - 3 45`
- Puzzle [kH6ei](https://lichess.org/training/kH6ei) (rating 2685): `4r2k/2q3nP/p1R2Q2/8/1p2P3/1b3P2/1Pp5/2K3R1 b - - 3 33`
