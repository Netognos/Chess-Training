# Strategy (36 concepts)

Generated from `knowledge/concepts/*.yaml` by `research/scripts/gen_knowledge_docs.py`. Edit the YAML, not this file.

## Development (`development`)

**Definition.** Bringing pieces from their starting squares to squares where they take part in the game.

In the opening every move should usually develop a piece, fight for the centre or prepare castling. Moving the same piece twice, early queen raids and many pawn moves cost development time (tempi).

**Preconditions:** opening phase; pieces on their starting squares
**How it is identified:** Count minor pieces off their home squares, castling done, rooks connected. (detector `development`)
**Decision-making:** In the opening, prefer moves that develop with a purpose; justify any second move of the same piece.
**Misconceptions:** Development is not counting pieces off the back rank; a piece developed to a bad square still has to move again.
**Related:** tempo, initiative, king-safety, centre-control, → initiative
**Sources:** J. R. Capablanca Chess Fundamentals (1921, public domain in the US)

## Tempo (`tempo`)

**Definition.** A unit of time (one move). Gaining a tempo means making a useful move while forcing the opponent to spend a move on something unproductive.

Attacking a piece so it must move, developing with a threat, or making the opponent waste moves gains time. Losing a tempo (moving a piece twice without need) gives the opponent time. In endgames, tempo moves (spare pawn moves) decide zugzwang battles.

**How it is identified:** After our move the opponent's best reply is moving an attacked piece back (or defending it) without improving. (detector `tempo`)
**Decision-making:** Look for developing moves that also attack.
**Misconceptions:** A tempo is only worth something if the extra move is useful.
**Related:** development, initiative, zugzwang, → initiative

## Centre control (`centre-control`)

**Definition.** Occupying or attacking the central squares (d4, d5, e4, e5 and the surrounding ring).

Pieces in the centre reach both wings; a strong centre restricts the opponent. Control can be by occupation (classical) or by attacking it from a distance (hypermodern: Nimzowitsch, Réti).

**How it is identified:** Count attacks and occupation of d4/d5/e4/e5 for both sides. (detector `centre`)
**Decision-making:** In the opening, fight for the centre with pawns and pieces; if the opponent builds a big centre, prepare a break against it.
**Misconceptions:** A big pawn centre that cannot be supported becomes a target.
**Related:** space, development, pawn-break, → space, → initiative
**Sources:** A. Nimzowitsch My System (1925, public domain in the US (English 1929))

## Space advantage (`space`)

**Definition.** Having more room behind one's own pawn chain, usually because one's pawns are further advanced.

More space means more squares for manoeuvring; the cramped side should trade pieces or break with a pawn lever.

**Preconditions:** pawns advanced past the middle
**How it is identified:** Count safe squares in the opponent's half behind/among own pawns (the space feature in research/nnue_explain/features.py). (detector `space`)
**Decision-making:** With more space avoid trades; with less space trade pieces and prepare a break.
**Misconceptions:** Space without a plan does not win; overextended pawns can become weak.
**Related:** centre-control, pawn-break, restriction, → restriction

## King safety (`king-safety`)

**Definition.** How well the king is shielded from attack (pawn shelter, defenders, open lines towards it).

A king in the centre with open files, or a shelter with pawns moved forward, invites tactics. In the reference game, castling was the critical safety decision.

**Preconditions:** middlegame with queens
**How it is identified:** Shelter pawns in front of the king, number of enemy attackers on the king zone, open/half-open files towards the king. (detector `king_safety`)
**Decision-making:** Castle early in open positions; do not push the shelter pawns without a reason.
**Misconceptions:** A king without a pawn shield is not lost if the opponent has no pieces to attack it.
**Related:** castling, mating-attack, initiative, → mating-attack

## Castling and the choice of side (`castling`)

**Definition.** Moving king and rook in one move to bring the king to safety and the rook towards the centre.

Castle on the side where the pawn shelter is intact and where the opponent is not about to attack; opposite-side castling usually means a race of pawn storms.

**Preconditions:** king and rook unmoved; no checks on the path
**How it is identified:** Castling rights and shelter on both wings.
**Decision-making:** Look at where the opponent's pieces and pawn levers point before choosing a side.
**Related:** king-safety, development, → king-safety

## Initiative (`initiative`)

**Definition.** The ability to make threats that the opponent must answer, so that one side dictates the course of the game.

The side with the initiative chooses the plan; the defender reacts. It is temporary and must be converted (into material, a better structure or an attack) before it runs out.

**Preconditions:** active pieces; targets in the opponent's camp
**How it is identified:** Pass test (null move) shows the opponent would gain a lot if we passed; our moves keep creating threats. (detector `initiative`)
**Decision-making:** Keep making threats; avoid slow moves that let the opponent consolidate.
**Misconceptions:** Initiative is not material; it fades if not used.
**Related:** tempo, development, sacrifice, → mating-attack, → winning-material
**Sources:** W. Steinitz The Modern Chess Instructor (1889, public domain)

## Prophylaxis (`prophylaxis`)

**Definition.** A move that prevents the opponent's plan or threat before it happens.

Ask "what does my opponent want to do?" and stop it. In the reference game 21.Rb6 stopped ...Nd6 (the rook covers d6). Nimzowitsch made it a central idea.

**Preconditions:** an identifiable opponent plan
**How it is identified:** Pass test: the opponent's best move if we passed is worth much less after our move. (detector `prophylaxis`)
**Decision-making:** Before choosing your plan, find the opponent's plan.
**Misconceptions:** Prophylaxis is not passivity: it removes the opponent's only good plan.
**Related:** restriction, quiet-move, defensive-resources, → restriction
**Sources:** A. Nimzowitsch My System (1925, public domain in the US (English 1929))

## Restriction (`restriction`)

**Definition.** Limiting the mobility and plans of enemy pieces and pawns.

Blockading pawns, taking away squares from a knight, fixing pawns on the colour of the opponent's bishop.

**How it is identified:** Mobility of enemy pieces drops after our move and stays low in the line.
**Decision-making:** Take squares away before attacking.
**Related:** prophylaxis, blockade, good-bad-bishop, trapped-piece, → winning-material

## Piece activity and coordination (`piece-activity`)

**Definition.** How many useful squares a piece controls and how well the pieces work together towards a goal.

Active pieces attack targets and defend from a distance; coordinated pieces protect each other and aim at the same sector. The worst-placed piece is usually the one to improve.

**How it is identified:** Mobility and attacks on the opponent's half/king zone; pieces defending each other. (detector `activity`)
**Decision-making:** Improve the worst piece when no concrete action exists.
**Misconceptions:** Mobility counts squares activity asks whether the squares matter.
**Related:** outpost, open-file, worst-piece, → initiative

## Improve the worst piece (`worst-piece`)

**Definition.** A planning heuristic: find the least active piece and bring it into play.

In quiet positions this often is the best plan. The research layer measures piece value by removing the piece (engine), and a piece that contributes much less than its normal value is a candidate.

**Preconditions:** no forcing play
**How it is identified:** Piece with the lowest contribution relative to its normal value (removal test), or the lowest mobility.
**Decision-making:** In quiet positions, start with the worst piece.
**Related:** piece-activity, outpost, → piece-activity

## Outpost (`outpost`)

**Definition.** A square in or near the opponent's half that cannot be attacked by an enemy pawn, preferably supported by an own pawn.

Knights benefit most; an outpost knight on the 5th or 6th rank can be worth more than a rook.

**Preconditions:** a hole in the enemy pawn structure
**How it is identified:** Square on ranks 4–6 (from our side), not attackable by enemy pawns now or later, supported by our pawn. (detector `outpost`)
**Decision-making:** Create and occupy outposts; trade the enemy piece that could challenge it.
**Related:** weak-square, piece-activity, knight-vs-bishop, → piece-activity

## Weak squares and holes (`weak-square`)

**Definition.** Squares that can no longer be defended by a pawn.

Created by pawn advances; they become outposts for the opponent. A complex of weak squares of one colour is especially serious when the bishop of that colour is gone.

**Preconditions:** pawns advanced or exchanged
**How it is identified:** For each square, check whether any own pawn on an adjacent file can still reach a covering square. (detector `weak_squares`)
**Decision-making:** Think before moving pawns: every pawn move leaves squares behind.
**Related:** outpost, colour-complex, pawn-structure, → outpost

## Colour complex (`colour-complex`)

**Definition.** A group of weak squares of one colour, usually after the bishop of that colour has been traded.

The side with the bishop (or knight) for those squares can occupy them freely.

**Preconditions:** missing bishop of one colour; pawns on the other colour
**How it is identified:** Count weak squares by colour near the king or centre; check which bishops remain.
**Decision-making:** Keep pawns on the opposite colour of your remaining bishop's weaknesses.
**Related:** weak-square, good-bad-bishop, opposite-coloured-bishops, → outpost

## Open and half-open files (`open-file`)

**Definition.** An open file has no pawns; a half-open file has only enemy pawns (for the side looking at it).

Rooks and queens belong on open and half-open files; doubling rooks on them and entering the 7th rank are standard plans. Half-open files point at enemy pawn targets (minority attack, pressure on backward pawns).

**Preconditions:** pawn exchanges have opened files
**How it is identified:** Files without own pawns; heavy pieces placed on them. (detector `open_file`)
**Decision-making:** Fight for the open file; contest it before the opponent doubles on it.
**Related:** rook-activity, seventh-rank, minority-attack, → seventh-rank, → piece-activity

## Rook (or queen) on the 7th rank (`seventh-rank`)

**Definition.** A heavy piece on the opponent's second rank, attacking pawns from the side and confining the king.

Two rooks on the 7th often create mating threats or win pawns.

**Preconditions:** an open file to enter
**How it is identified:** Rook on rank 7 (from its side) with targets there or the king on the 8th.
**Decision-making:** Prepare the entry square; check it cannot be challenged at once.
**Related:** open-file, rook-activity, → winning-material

## Pawn structure (`pawn-structure`)

**Definition.** The arrangement of both sides' pawns; it changes slowly and therefore decides plans and piece placement.

Weaknesses (isolated, doubled, backward, hanging pawns), majorities, chains and levers are features of the structure. Philidor's remark that pawns are the soul of chess refers to this.

**How it is identified:** Pawn islands, isolated/doubled/backward/passed pawns per side (research/nnue_explain/teach3.py pawn_facts). (detector `pawn_structure`)
**Decision-making:** Plan by structure: which pawn breaks exist, which squares and files they open.
**Related:** isolated-pawn, doubled-pawns, backward-pawn, passed-pawn, pawn-majority, pawn-chain, pawn-break, → plan
**Sources:** F.-A. D. Philidor Analyse du jeu des Échecs (1749, public domain)

## Isolated pawn (IQP) (`isolated-pawn`)

**Definition.** A pawn with no friendly pawns on adjacent files.

It cannot be defended by pawns, and the square in front of it is a natural blockade/outpost for the opponent. In the middlegame an isolated queen's pawn gives space and open files for an attack; in the endgame it is usually a weakness.

**How it is identified:** pawn_facts.isolated (detector `pawn_structure`)
**Decision-making:** Against an IQP blockade the square in front and trade pieces; with an IQP attack before the endgame arrives.
**Misconceptions:** An IQP is not simply bad: with pieces on the board it gives activity.
**Related:** pawn-structure, blockade, outpost, → weak-square
- Example `rnbqk2r/pp2bppp/4p3/3n4/3P4/2N2N2/PP3PPP/R1BQKB1R w KQkq - 0 8` — Panov structure after the trade on d5: White's d4 pawn is isolated

## Doubled pawns (`doubled-pawns`)

**Definition.** Two pawns of the same side on one file.

Usually a static weakness (less mobile, cannot protect each other), sometimes compensated by an open file or central control.

**How it is identified:** pawn_facts.doubled (detector `pawn_structure`)
**Decision-making:** Accept doubled pawns only for something concrete (an open file, the bishop pair, development).
**Misconceptions:** Doubled pawns that control key central squares can be an asset.
**Related:** pawn-structure
- Example `r1bqkbnr/1pp2ppp/p1p5/4p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 5` — Exchange Ruy Lopez: Black's doubled c-pawns, compensated by the bishop pair

## Backward pawn (`backward-pawn`)

**Definition.** A pawn that has fallen behind its neighbours and cannot advance safely, because the square in front is controlled by an enemy pawn.

Typical target on a half-open file; the square in front is an outpost for the opponent.

**How it is identified:** Pawn whose advance square is attacked by an enemy pawn and which no own pawn can defend.
**Decision-making:** Fix it, attack it on the half-open file, occupy the square in front.
**Related:** pawn-structure, outpost, open-file, → weak-square

## Passed pawn (`passed-pawn`)

**Definition.** A pawn with no enemy pawn in front of it or on adjacent files ahead of it.

Its power grows as pieces are traded. A protected passed pawn (defended by a pawn) and an outside passed pawn (far from the other pawns) are especially strong. "Passed pawns must be pushed" (a saying attributed to Nimzowitsch's circle) and blockading them is the main defence.

**How it is identified:** pawn_facts.passed (detector `pawn_structure`)
**Decision-making:** Push it with support; against it, blockade with a piece (ideally a knight) on the square in front.
**Misconceptions:** A passed pawn that is firmly blockaded may be a weakness.
**Related:** blockade, outside-passed-pawn, protected-passed-pawn, promotion-tactic, → promotion-tactic

## Pawn majority (`pawn-majority`)

**Definition.** More pawns than the opponent on one wing.

A healthy majority can create a passed pawn by advancing (candidate pawn first). In the reference game White's queenside majority (3 vs 2) after 12.c5 was the strategic plan.

**How it is identified:** Pawn counts on files a–c and f–h. (detector `pawn_structure`)
**Decision-making:** Advance the majority with the candidate pawn (the one without an opposing pawn on its file) first.
**Related:** passed-pawn, minority-attack, pawn-break, → passed-pawn

## Minority attack (`minority-attack`)

**Definition.** Advancing fewer pawns against a pawn majority on a wing to create weaknesses there (e.g. b4–b5 against a6/b7/c6 in the Carlsbad structure).

The goal is not a passed pawn but a weak enemy pawn (isolated or backward on a half-open file) that becomes a long-term target. In the reference game 15...a5 was a lever of this kind that broke up White's connected queenside pawns.

**Preconditions:** fewer pawns on a wing; a half-open file behind them
**How it is identified:** Pawn lever by the side with fewer pawns on that wing; after the exchanges the opponent's pawn islands increase. (detector `pawn_lever`)
**Decision-making:** In a Carlsbad structure White plays Rb1, b4, b5; Black counters in the centre or on the kingside.
**Misconceptions:** It is not about winning a pawn at once; it is about creating a permanent target.
**Related:** pawn-break, backward-pawn, isolated-pawn, open-file, → isolated-pawn, → backward-pawn
- Example `r1bqrnk1/pp2bppp/2p2n2/3p2B1/3P4/2NBPN2/PPQ2PPP/1R3RK1 b - - 10 11` — Carlsbad structure, Rab1 prepares b4-b5 (minority attack)

## Pawn break (lever) (`pawn-break`)

**Definition.** A pawn move that attacks an enemy pawn, to open lines or change the structure.

The main way to change a closed or semi-closed position. Timing matters: the side that opens the position should have its pieces ready for the files and diagonals that open.

**Preconditions:** pawns in contact or about to be
**How it is identified:** A non-capturing pawn move whose destination attacks an enemy pawn. (detector `pawn_lever`)
**Decision-making:** Identify the breaks in the structure first (e.g. ...c5 and ...f6 against a French chain); prepare them with pieces.
**Related:** pawn-structure, open-file, minority-attack, → open-file, → initiative

## Pawn chain (`pawn-chain`)

**Definition.** Diagonally connected pawns, each protecting the next.

Attack the base of the chain (Nimzowitsch). The chain points to the wing where its owner should play.

**How it is identified:** Sequences of own pawns on adjacent files, each defended by the previous one.
**Decision-making:** Play on the side the chain points to; attack the opponent's chain at its base.
**Related:** pawn-break, space, → pawn-break
- Example `rnbqkbnr/pp3ppp/4p3/2ppP3/3P4/8/PPP2PPP/RNBQKBNR w KQkq - 0 4` — French Advance: White's chain d4-e5, Black attacks the base with ...c5
**Sources:** A. Nimzowitsch My System (1925, public domain in the US (English 1929))

## Blockade (`blockade`)

**Definition.** Placing a piece on the square directly in front of an enemy passed or isolated pawn.

The blockader stops the pawn and often enjoys a safe square. Knights are the best blockaders.

**Preconditions:** an enemy pawn to stop
**How it is identified:** Own piece on the square in front of an enemy passed/isolated pawn.
**Decision-making:** Blockade first, attack later.
**Related:** passed-pawn, isolated-pawn, outpost, → restriction
**Sources:** A. Nimzowitsch My System (1925, public domain in the US (English 1929))

## Good and bad bishop (`good-bad-bishop`)

**Definition.** A bishop is "bad" when its own central pawns are fixed on its colour and block it, "good" when they stand on the other colour.

A bad bishop can still be useful defending those pawns or when it gets outside the chain (London: Bf4 before e3). In endgames a bad bishop against a good knight or bishop is often decisive.

**Preconditions:** fixed central pawns
**How it is identified:** Share of own pawns (central first) on the bishop's square colour; bishop mobility. (detector `bad_bishop`)
**Decision-making:** Trade your bad bishop or get it outside the chain before fixing the pawns.
**Misconceptions:** A "bad" bishop outside the pawn chain is active.
**Related:** knight-vs-bishop, colour-complex, opposite-coloured-bishops

## Knight versus bishop (`knight-vs-bishop`)

**Definition.** The relative value of the two minor pieces depends on the structure.

Bishops prefer open positions and pawns on both wings; knights prefer closed positions, outposts and pawns on one wing. The bishop pair is an advantage in open positions.

**Preconditions:** one side with a knight; the other with a bishop
**How it is identified:** Imbalance B vs N with structure features.
**Decision-making:** With the knight keep the position closed; with the bishop open it and create play on both wings.
**Related:** good-bad-bishop, outpost, bishop-pair

## Bishop pair (`bishop-pair`)

**Definition.** Having both bishops when the opponent has given one up.

Worth around half a pawn in open positions; the two bishops cover both colours and work well together in the endgame.

**Preconditions:** two bishops vs bishop+knight or two knights
**How it is identified:** Two bishops against at most one.
**Decision-making:** Open the position; avoid trading one bishop without a reason.
**Related:** knight-vs-bishop

## Piece exchanges (when to trade) (`exchanges`)

**Definition.** Choosing which pieces to trade and when.

Trade when ahead in material, when cramped, when the opponent's attacking pieces are dangerous, or to remove a strong enemy piece; avoid trades when attacking or when the opponent is cramped. A trade that leads to a winning or drawn pawn ending must be calculated, not guessed.

**How it is identified:** Equal-value trade offers; engine comparison with the trade forced. (detector `trade_offer`)
**Decision-making:** Ask which remaining pieces benefit from the trade.
**Misconceptions:** Not every trade "simplifies": trading the wrong piece hands over the key squares.
**Related:** transformation, space, endgame-principles, → transformation

## Transformation of advantages (`transformation`)

**Definition.** Converting one type of advantage into another (initiative into material, material into a won endgame, space into a weak pawn).

Dynamic advantages (initiative, development lead) disappear if not used; they are usually transformed into static ones (material, structure).

**Preconditions:** an advantage of some kind
**How it is identified:** Along the engine line, material or structure improves while initiative disappears.
**Decision-making:** Convert a temporary advantage before it fades.
**Related:** static-dynamic, exchanges, initiative

## Static versus dynamic advantages (`static-dynamic`)

**Definition.** Static advantages last (material, structure, bishop pair); dynamic ones are temporary (development, initiative, attack).

The side with dynamic advantages must act quickly; the side with static ones must neutralise the activity and reach a calm position.

**How it is identified:** Engine eval vs material balance; pass test (initiative).
**Decision-making:** Name your type of advantage and choose the plan that fits it.
**Related:** initiative, transformation, positional-sacrifice

## Positional sacrifice (`positional-sacrifice`)

**Definition.** Giving material for long-term compensation without a forced return.

Exchange sacrifices for a dominant minor piece, pawn sacrifices for development or for opening lines.

**How it is identified:** Sacrifice with no forced material return within the settled line.
**Decision-making:** Name the compensation and check it lasts.
**Related:** sacrifice, exchange-sacrifice, static-dynamic, → initiative

## Candidate moves and calculation (`candidate-moves`)

**Definition.** Listing the reasonable moves (checks, captures, threats first) before calculating any of them deeply.

Prevents tunnel vision. Calculation should end in a quiet position that can be evaluated.

**How it is identified:** Not detectable from a position; used in the coach's thinking routine.
**Decision-making:** Checks, captures, threats for both sides; then plans.
**Related:** quiet-move, blunder-check

## Blunder check (`blunder-check`)

**Definition.** Before playing, look at the opponent's forcing replies (checks, captures, threats) to the intended move.

Most club-level losses come from one-move oversights; a fixed routine prevents most of them.

**How it is identified:** Not detectable; used in coaching.
**Decision-making:** Make it a habit for every move.
**Related:** candidate-moves, hanging-piece

## Strategic plan (`strategic-plan`)

**Definition.** A series of moves aimed at one goal derived from the structure (e.g. queenside majority, attack on a weak pawn, kingside pawn storm).

Several engine moves can serve the same plan; explaining a move means naming the plan it serves. The project's "shared idea" check looks for a theme common to several near-equal moves.

**How it is identified:** Themes shared by several close engine lines (research/nnue_explain/coach.py). (detector `shared_plan`)
**Decision-making:** Choose a plan from the structure, then the move.
**Misconceptions:** The engine's top move is one expression of a plan; others may serve it equally.
**Related:** pawn-structure, worst-piece, prophylaxis
