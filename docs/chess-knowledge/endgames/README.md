# Endgames (29 concepts)

Generated from `knowledge/concepts/*.yaml` by `research/scripts/gen_knowledge_docs.py`. Edit the YAML, not this file.

## General endgame principles (`endgame-principles`)

**Definition.** In the endgame the king becomes an attacking piece, passed pawns gain value and every tempo counts.

Activate the king, create passed pawns, put rooks behind passed pawns, avoid pawn moves that create weaknesses, and "do not hurry" when the opponent has no counterplay (a maxim associated with Shereshevsky's later teaching; the idea is older).

**Preconditions:** few pieces left
**How it is identified:** Non-pawn material low (Lichess Divider "endgame" rule).
**Decision-making:** Centralise the king first.
**Misconceptions:** The engine's evaluation of many endgames is unreliable without tablebases (e.g. K+B+N vs K shows only about +1.5).
**Related:** king-activity, passed-pawn, zugzwang, rook-behind-passed-pawn
**Sources:** J. R. Capablanca Chess Fundamentals (1921, public domain in the US)

## King activity in the endgame (`king-activity`)

**Definition.** Bringing the king to the centre or towards the pawns where it attacks and defends.

With few pieces left the king is worth about as much as a minor piece in activity; an active king often decides pawn endings.

**Preconditions:** queens off or few pieces
**How it is identified:** King distance to the centre / to the passed pawns.
**Decision-making:** Get the king to the action before pushing pawns.
**Related:** endgame-principles, opposition
- Example `8/5k2/8/p4p2/5P2/1P2K3/8/8 w - - 0 1` — claim: win (engine_checked, OK) — White's king goes to the queenside and wins the a-pawn (outside passer for Black, but White's king is faster)

## Rule of the square (`square-rule`)

**Definition.** A king catches a passed pawn (without help) if it can step into the square whose side is the pawn's distance to promotion.

Count from the pawn to the promotion square; draw the square; if the defending king is inside (after its move) it catches the pawn.

**Preconditions:** K+P vs K race; no other pieces interfering
**How it is identified:** Distance check: king to promotion square vs pawn to promotion square.
**Decision-making:** Count before you go after other pawns.
**Misconceptions:** A pawn on its starting square moves two squares: count it from the third rank.
**Related:** passed-pawn, outside-passed-pawn
- Example `7k/8/8/8/p7/8/8/4K3 w - - 0 1` — claim: draw (syzygy, OK) — the king steps into the square (Kd2) and catches the pawn
- Example `7k/8/8/8/p7/8/8/5K2 w - - 0 1` — claim: loss (syzygy, OK) — one file too far: the pawn promotes (White to move loses... claim is for the side to move)

## Opposition (`opposition`)

**Definition.** Kings on the same file (or rank) with one square between them; the side NOT to move "has the opposition".

In king and pawn endings the side with the opposition can make the other king give way, which decides whether the pawn promotes. With the pawn on the 6th rank or the king in front of the pawn, the attacker usually wins regardless.

**Preconditions:** K+P endings
**How it is identified:** Same position wins with one side to move and draws with the other (tablebase).
**Decision-making:** In K+P endings count who has the opposition before moving the pawn.
**Misconceptions:** Opposition is a tool to reach key squares; having it is not the goal by itself.
**Related:** distant-opposition, corresponding-squares, zugzwang, key-squares
- Example `8/8/4k3/8/4K3/4P3/8/8 w - - 0 1` — claim: draw (syzygy, OK) — White to move must give way: draw
- Example `8/8/4k3/8/4K3/4P3/8/8 b - - 0 1` — claim: loss (syzygy, OK) — Black to move must give way: White's king reaches a key square and wins
- Example `8/8/3k4/8/8/3K4/3P4/8 w - - 0 1` — claim: win (syzygy, OK) — White to move takes the opposition with Ke4/Kd4 ideas and wins
- Example `8/8/3k4/8/8/3K4/3P4/8 b - - 0 1` — claim: draw (syzygy, OK) — Black to move keeps the opposition: draw

## Distant opposition (`distant-opposition`)

**Definition.** Kings on the same file with an odd number of squares (3 or 5) between them; the side not to move holds the distant opposition and can convert it into the direct opposition.

Used to win or hold K+P endings from a distance.

**Preconditions:** K+P endings with kings far apart
**How it is identified:** Same position, result changes with the side to move, kings far apart.
**Decision-making:** Count the squares between the kings.
**Related:** opposition, corresponding-squares, → opposition
- Example `4k3/8/8/8/8/8/4P3/4K3 w - - 0 1` — claim: win (syzygy, OK) — White to move: kings on e1/e8 have 5 squares between them (odd); White takes the distant opposition and wins
- Example `4k3/8/8/8/8/8/4P3/4K3 b - - 0 1` — claim: draw (syzygy, OK) — Black to move takes the distant opposition (...Ke7) and holds

## Key squares (`key-squares`)

**Definition.** Squares that, once reached by the attacking king, guarantee promotion (or another goal) regardless of the move.

For a pawn on the 2nd–4th rank the key squares are two ranks in front of it (and the adjacent files); for a pawn on the 5th–6th rank, one rank in front.

**Preconditions:** K+P vs K
**How it is identified:** Tablebase win from every position where the attacking king stands on the square.
**Decision-making:** Aim the king at the key squares, use the opposition to get there.
**Related:** opposition, corresponding-squares

## Corresponding squares (`corresponding-squares`)

**Definition.** Pairs of squares where, if one king stands on one and the other king on its partner, the side to move is in zugzwang.

A generalisation of the opposition used in complex pawn endings (blocked pawns, several key squares).

**Preconditions:** blocked pawn endings
**How it is identified:** Tablebase mutual-zugzwang positions.
**Decision-making:** Map the critical squares before moving the king.
**Related:** opposition, triangulation, zugzwang

## Triangulation (`triangulation`)

**Definition.** Losing a tempo with the king by moving around a triangle of squares, to give the move back to the opponent in a mutual zugzwang.

Works when the attacking king has a triangle available and the defending king does not (it is limited to two squares).

**Preconditions:** mutual zugzwang; one king with more room
**How it is identified:** Engine/tablebase line where the attacking king makes a three-move triangle.
**Decision-making:** When you need to pass, look for a triangle.
**Related:** corresponding-squares, zugzwang, tempo

## Zugzwang (`zugzwang`)

**Definition.** A position in which the side to move would be better off not moving: every move worsens its position.

Decisive in pawn endings; also appears in middlegames with blocked positions. Engines' null-move pruning can misjudge zugzwang positions, so the pass test in this project is not used for them.

**Preconditions:** few useful moves
**How it is identified:** Same position, different result for the two sides to move (tablebase), or pass value > best move value. (detector `zugzwang`)
**Decision-making:** Keep spare tempo moves; count them for both sides.
**Related:** opposition, triangulation, tempo

## Outside passed pawn (`outside-passed-pawn`)

**Definition.** A passed pawn far from the other pawns.

In pawn endings it decoys the enemy king to the edge, after which the attacker's king takes the other pawns.

**Preconditions:** pawn ending with pawns on both wings
**How it is identified:** passed pawn with distance >= 3 files from the nearest other pawn.
**Decision-making:** Keep it for the moment when the enemy king must chase it.
**Related:** passed-pawn, king-activity

## Protected passed pawn (`protected-passed-pawn`)

**Definition.** A passed pawn defended by another pawn.

The enemy king cannot take it while the defending pawn stands; in pawn endings it often ties the enemy king down permanently.

**How it is identified:** passed pawn with an own pawn diagonally behind.
**Decision-making:** Value it highly in pawn endings.
**Related:** passed-pawn

## Pawn breakthrough (`breakthrough`)

**Definition.** Sacrificing pawns to force a passed pawn through a pawn wall.

The classic three-against-three on the 5th vs 7th rank: b6! wins whatever Black does.

**Preconditions:** advanced pawns facing enemy pawns; kings far away
**How it is identified:** Engine line with pawn sacrifices leading to promotion.
**Decision-making:** Before playing a pawn ending, check for breakthroughs on both sides.
**Related:** passed-pawn, promotion-tactic, → passed-pawn
- Example `7k/ppp5/8/PPP5/8/8/8/7K w - - 0 1` — claim: win (engine_checked, OK) — b6! breaks through

## Réti manoeuvre (`reti-manoeuvre`)

**Definition.** A king move along the diagonal that pursues two goals at once (catch a pawn and support its own), from Réti's 1921 study.

The king's diagonal path is as short as the straight path, so it can head for both aims.

**Preconditions:** king far from both pawns
**How it is identified:** Tablebase draw where the king's first move is diagonal.
**Decision-making:** When the king seems too far, look for a path that serves two goals.
**Related:** square-rule, king-activity
- Example `7K/8/k1P5/7p/8/8/8/8 w - - 0 1` — claim: draw (syzygy, OK) — Kg7! Kh6/Kf6 heads for the h-pawn and the c-pawn at once

## Lucena position (building a bridge) (`lucena`)

**Definition.** Rook and pawn vs rook with the pawn on the 7th, the attacking king in front of it and the defending king cut off: a win.

The winning method is to bring the rook to the 4th rank ("building a bridge") so it can block checks once the king leaves the queening square. Named after Lucena (1497), though the position appears first in Salvio (1634).

**Preconditions:** K+R+P vs K+R; pawn on 7th; defending king cut off by at least one file
**How it is identified:** Material KRPvKR, pawn on 7th rank, defending king cut off.
**Decision-making:** Cut the king off first, then build the bridge.
**Related:** philidor, rook-activity, rook-endings
- Example `1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1` — claim: win (engine_checked, OK) — Rd1+ to cut off the king, then Rd4 and Rb4 to block the checks
**Sources:** G. Salvio Il Puttino (1634, public domain (historical position))

## Philidor position (third-rank defence) (`philidor`)

**Definition.** Rook and pawn vs rook where the defending king is on the queening square and the defending rook holds the third rank (sixth from the attacker's view) until the pawn advances, then checks from behind.

Once the pawn reaches the 6th rank the attacking king has no shelter from checks from behind: a draw.

**Preconditions:** defending king in front of the pawn
**How it is identified:** KRPvKR, defending king on the pawn's file in front of it.
**Decision-making:** Keep the rook on the third rank until the pawn advances.
**Related:** lucena, rook-endings
- Example `4k3/8/1r6/4PK2/8/8/8/R7 b - - 0 1` — claim: draw (engine_checked, OK) — Black's rook keeps the 6th rank (Rb6 already there)
- Example `4k3/R7/4PK2/8/8/8/8/7r b - - 0 1` — claim: draw (engine_checked, OK) — second phase: Rf1+ and checks from behind
**Sources:** F.-A. D. Philidor Analyse du jeu des Échecs (1777 edition, public domain)

## Vančura position (`vancura`)

**Definition.** Rook vs rook and an a-pawn (rook's pawn) on the 6th with the attacking rook in front of the pawn: the defending rook attacks the pawn from the side and holds.

The defending rook on the 6th rank guards the pawn's path sideways and stops the attacking king from approaching.

**Preconditions:** K+R+a-pawn vs K+R; attacking rook in front of the pawn
**How it is identified:** KRPvKR with rook pawn on the 6th and the attacker's rook in front.
**Decision-making:** Defend from the side, not passively from in front.
**Related:** rook-endings, rook-behind-passed-pawn
- Example `R7/6k1/P4r2/8/3K4/8/8/8 w - - 0 1` — claim: draw (engine_checked, OK) — Black's rook on f6 attacks the pawn from the side
**Sources:** J. Vančura Vančura 1924 (study) (1924, historical position)

## Rook endings (`rook-endings`)

**Definition.** Endings with rooks (and pawns); the most common endgame type.

Activity is worth more than a pawn; "all rook endings are drawn" (a maxim attributed to Tartakower) describes how often the defender holds.

**How it is identified:** Material: only rooks and pawns.
**Decision-making:** Prefer an active rook to an extra passive pawn.
**Related:** lucena, philidor, vancura, rook-activity, rook-behind-passed-pawn

## Rook activity (`rook-activity`)

**Definition.** The rook belongs where it attacks pawns or confines the enemy king, not where it passively defends.

A passive rook (defending a pawn from the front or side) usually loses; giving a pawn for activity is common.

**How it is identified:** Rook mobility and attacked enemy pawns.
**Decision-making:** Activate the rook even at the cost of a pawn.
**Related:** rook-endings, seventh-rank

## Rook behind passed pawns (Tarrasch rule) (`rook-behind-passed-pawn`)

**Definition.** Rooks belong behind passed pawns, both your own and the opponent's.

Behind its own pawn the rook gains scope as the pawn advances; behind the enemy pawn it attacks it more and more while the opposing rook in front gets more passive.

**Preconditions:** passed pawn and rooks
**How it is identified:** Rook on the file of a passed pawn, behind it.
**Decision-making:** Put the rook behind the passed pawn early.
**Misconceptions:** Exceptions exist (Vančura); the rule is a guideline.
**Related:** rook-endings, passed-pawn, vancura

## Opposite-coloured bishops (`opposite-coloured-bishops`)

**Definition.** Each side has one bishop, on different colours.

In pure bishop endings they are very drawish (the defender blockades on its bishop's colour, even two pawns down); in the middlegame they favour the attacker, because the defending bishop cannot cover the attacked colour.

**Preconditions:** one bishop each; different colours
**How it is identified:** Material: bishops of opposite colours.
**Decision-making:** When defending, trade into an opposite-coloured bishop ending; when attacking, keep other pieces on.
**Related:** colour-complex, fortress, same-coloured-bishops, → fortress
- Example `8/8/4k3/8/3PP3/2K5/1B6/5b2 b - - 0 1` — claim: draw (engine_checked, OK) — two pawns up, but Black blockades the light squares

## Same-coloured bishop endings (`same-coloured-bishops`)

**Definition.** Endings where both bishops run on the same colour.

Much more decisive than opposite colours: the attacker can use zugzwang and the bishop can fight for the blockading square.

**Preconditions:** bishops on the same colour
**How it is identified:** Material: bishops of the same colour.
**Decision-making:** Put pawns on the other colour; use zugzwang.
**Related:** good-bad-bishop

## Bishop versus knight endings (`bishop-knight-endings`)

**Definition.** Endgames with one minor piece each of different type.

The bishop is better with pawns on both wings and an open board; the knight with pawns on one wing, blocked pawns or a bad bishop.

**How it is identified:** Material: B vs N.
**Decision-making:** As knight, fix the pawns on the bishop's colour; as bishop, create play on both wings.
**Related:** knight-vs-bishop, good-bad-bishop

## Wrong bishop and rook pawn (`wrong-bishop`)

**Definition.** K+B+rook pawn vs K is a draw when the bishop does not control the promotion square and the defending king reaches the corner.

A standard fortress; it also matters when trading into such endings from a larger material advantage.

**Preconditions:** K+B+a/h-pawn vs K
**How it is identified:** KBPvK with a rook pawn and the bishop not covering the queening square.
**Decision-making:** As the defender, run to the corner.
**Related:** fortress
- Example `7k/8/6KP/8/8/8/8/5B2 b - - 0 1` — claim: draw (syzygy, OK) — light-squared bishop cannot control h8

## Queen vs pawn on the 7th (`queen-vs-pawn`)

**Definition.** A queen normally beats a pawn on the 7th, except a rook or bishop pawn supported by its king when the attacking king is far away (stalemate defence).

With a b-, d-, e- or g-pawn the queen forces the king in front of the pawn and gains time for her own king. With an a- or c-pawn (and h/f) the defender can use stalemate.

**Preconditions:** K+Q vs K+P on the 7th
**How it is identified:** KQvKP with the pawn on the 7th.
**Decision-making:** Count the file of the pawn and the distance of the attacking king.
**Related:** queen-endings, fortress
- Example `7K/8/8/8/8/8/1pk5/6Q1 w - - 0 1` — claim: win (syzygy, OK) — b-pawn: the queen wins
- Example `7K/8/8/8/8/8/2pk4/6Q1 w - - 0 1` — claim: draw (syzygy, OK) — c-pawn: stalemate defence

## Queen endings (`queen-endings`)

**Definition.** Endings with queens (and pawns), and queen against rook.

Perpetual check is the main defensive resource; passed pawns far advanced matter more than numbers. Queen vs rook is a win, but technically hard (Philidor's position).

**How it is identified:** Material: queens only, or KQvKR.
**Decision-making:** Keep the king sheltered from checks.
**Related:** perpetual-check, queen-vs-pawn
- Example `k7/1r6/6K1/8/8/8/3Q4/8 w - - 0 1` — claim: win (syzygy, OK) — queen vs rook: a technical win

## Rook vs minor piece (no pawns) (`minor-piece-vs-rook`)

**Definition.** Rook vs bishop or rook vs knight without pawns is usually a draw with correct defence.

With the bishop, the defending king goes to the corner of the opposite colour to the bishop ("safe corner"); with the knight, king and knight stay together.

**Preconditions:** no pawns
**How it is identified:** Material KRvKB or KRvKN.
**Decision-making:** Defender: right corner, pieces together.
**Related:** fortress
- Example `k7/8/1K6/8/8/8/7b/3R4 b - - 0 1` — claim: draw (syzygy, OK) — the safe corner (a8 is light, the bishop dark)
- Example `8/8/8/3k4/4n3/8/8/K3R3 w - - 0 1` — claim: draw (syzygy, OK) — king and knight together

## Basic mates (K+Q, K+R, K+B+N vs K) (`basic-mates`)

**Definition.** The elementary checkmates every player must know.

Q and R mates drive the king to the edge ("shrinking the box"); B+N mates force the king to a corner of the bishop's colour and take up to 33 moves.

**How it is identified:** Material K+Q/K+R/K+B+N vs K.
**Decision-making:** Shrink the box, bring the king, watch stalemate.
**Misconceptions:** Beware of stalemate when the king is boxed in.
**Related:** mating-attack
- Example `8/8/8/4k3/8/8/8/3QK3 w - - 0 1` — claim: win (syzygy, OK)
- Example `8/8/8/4k3/8/8/8/R3K3 w - - 0 1` — claim: win (syzygy, OK)
- Example `8/8/8/4k3/8/8/8/1NB1K3 w - - 0 1` — claim: win (syzygy, OK)

## Fortress (`fortress`)

**Definition.** A defensive setup that the stronger side cannot break, despite a material advantage.

Engines often show a large advantage in fortresses; tablebases (when available) or long searches reveal the draw. Examples: wrong bishop + rook pawn, opposite-coloured bishop blockades, some Q vs R+pawn setups.

**Preconditions:** material deficit; but no way in for the attacker
**How it is identified:** Tablebase draw with material imbalance; for >7 pieces, an engine eval that stays flat over many moves.
**Decision-making:** When losing, look for an impenetrable setup instead of active play.
**Misconceptions:** An engine advantage of +3 can still be a draw.
**Related:** wrong-bishop, opposite-coloured-bishops, minor-piece-vs-rook

## Stalemate tricks (`stalemate-tricks`)

**Definition.** Defensive ideas where the weaker side reaches a position with no legal moves (stalemate) for a draw.

Typical with K+P vs K+Q (c- and a-pawns), and with a "desperado" rook that keeps offering itself.

**Preconditions:** weaker side's king boxed in
**How it is identified:** Tablebase draw where the defending side has a stalemate resource.
**Decision-making:** When winning, check that the opponent has a legal move after yours.
**Related:** queen-vs-pawn, defensive-resources, → draw
