"""More endgame types, decided by where the pieces stand and not only by the material. Tested before the general list.

Own words, standard theory. `x` is the position seen from the stronger side (see View). A text may be a function of x,
so that the plan names the real squares.
"""
from __future__ import annotations

import chess

P, N, B, R, Q, K = chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING
sq, fl = chess.square_name, chess.square_file


class View:
    def __init__(self, b: chess.Board, c: bool):
        self.b, self.c = b, c
        self.sp, self.wp = sorted(b.pieces(P, c), key=lambda s: -self.r(s)), sorted(b.pieces(P, not c), key=lambda s: -self.r(s, not c))
        self.sk, self.wk = b.king(c), b.king(not c)
        cnt = lambda col: tuple(len(b.pieces(t, col)) for t in (N, B, R, Q))
        self.s, self.w = cnt(c), cnt(not c)
        self.spass, self.wpass = [p for p in self.sp if self.passed(p, c)], [p for p in self.wp if self.passed(p, not c)]
        fs = {fl(p) for p in self.sp + self.wp}
        self.one_wing = bool(fs) and max(fs) - min(fs) <= 3
        self.both_wings = bool(fs) and min(fs) <= 2 and max(fs) >= 5

    def r(self, s: int, c: bool | None = None) -> int:
        """Rank 1-8 seen from colour c (default: the stronger side)."""
        c = self.c if c is None else c
        return chess.square_rank(s) + 1 if c else 8 - chess.square_rank(s)

    def passed(self, p: int, c: bool) -> bool:
        return not any(abs(fl(q) - fl(p)) <= 1 and self.r(q, c) > self.r(p, c) for q in self.b.pieces(P, not c))

    def mat(self, s: tuple, w: tuple) -> bool:
        return self.s == s and self.w == w

    def pawns(self, s: int, w: int) -> bool:
        return len(self.sp) == s and len(self.wp) == w

    def in_front(self, k: int, p: int, c: bool) -> bool:
        """King k stands before pawn p of colour c: same or next file, further up."""
        return abs(fl(k) - fl(p)) <= 1 and self.r(k, c) > self.r(p, c)

    def one(self, t: int, c: bool) -> int:
        return next(iter(self.b.pieces(t, c)))

    def dark(self, s: int) -> bool:
        return (fl(s) + chess.square_rank(s)) % 2 == 0

    def promo(self, p: int, c: bool) -> int:
        return chess.square(fl(p), 7 if c else 0)


PAWN, ROOK, BIS, KN = (0, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (1, 0, 0, 0)
QU = (0, 0, 0, 1)
MORE = []


def T(id_, name, test, result, attack, defend):
    MORE.append(dict(id=id_, name=name, vtest=test, result=result, attack=attack, defend=defend))


def _key(x) -> bool:
    p = x.sp[0]
    r, k = x.r(p), x.sk
    want = {r + 2} if r <= 4 else {r + 1, r + 2}
    return fl(p) not in (0, 7) and abs(fl(k) - fl(p)) <= 1 and x.r(k) in want and chess.square_distance(x.wk, p) >= 3


def _conn(ps: list) -> bool:
    return any(abs(fl(a) - fl(b)) == 1 for a in ps for b in ps)


def _blocked(x) -> bool:
    """Every pawn is stopped by an enemy pawn right in front of it and cannot take anything."""
    up = 8 if x.c else -8
    return bool(x.sp) and all(p + up in x.wp for p in x.sp) and all(p - up in x.sp for p in x.wp) and not any(
        x.b.attacks(p) & x.b.pieces(P, not x.c) for p in x.sp)


def _breakthrough(x) -> bool:
    """Three pawns on the 5th against three on their start squares, same three files next to each other, kings away."""
    s, w = [p for p in x.sp if x.r(p) == 5], [p for p in x.wp if x.r(p, not x.c) == 2]
    fs = sorted(fl(p) for p in s)
    return len(x.sp) == len(x.wp) == 3 and len(s) == len(w) == 3 and fs == sorted(fl(p) for p in w) and fs[2] - fs[0] == 2 and \
        min(chess.square_distance(x.wk, p) for p in w) >= 4 and x.b.turn == x.c


# ---------------- pawn endings
T("kpk_key", "King and pawn against king: the king is on a key square", lambda x: x.mat(PAWN, PAWN) and x.pawns(1, 0) and _key(x), "win, whoever moves",
  lambda x: f"The king on {sq(x.sk)} already controls the way: keep the king ahead of the {sq(x.sp[0])}-pawn and push only when the king has cleared the next square.",
  "Take the opposition and hope for a pawn move that comes too early.")
T("kpk_front", "King and pawn against king: the defender stands in front", lambda x: x.mat(PAWN, PAWN) and x.pawns(1, 0) and x.in_front(x.wk, x.sp[0], x.c)
  and not x.in_front(x.sk, x.sp[0], x.c) and fl(x.sp[0]) not in (0, 7), "draw with correct defence",
  "Bring the king in front of the pawn before you push; every early pawn move helps the defender.",
  lambda x: f"Stay in front of the {sq(x.sp[0])}-pawn; when you must go back, go straight back, so you can take the opposition when the king comes forward.")
T("kppk_doubled", "Two doubled pawns against a bare king", lambda x: x.mat(PAWN, PAWN) and x.pawns(2, 0) and fl(x.sp[0]) == fl(x.sp[1]) and fl(x.sp[0]) not in (0, 7),
  "win (nearly always)", "The rear pawn gives a spare move: use it to win the opposition at the right moment.", "Attack the front pawn before the king supports it.")
T("kppk_connected", "Two connected pawns against a bare king", lambda x: x.mat(PAWN, PAWN) and x.pawns(2, 0) and _conn(x.sp), "win",
  "Bring the king; the pawns guard each other: if the rear one is taken, the front one runs.", "Stand in front of the pawns and look for stalemate at the edge.")
T("kppk_split", "Two separated pawns against a bare king", lambda x: x.mat(PAWN, PAWN) and x.pawns(2, 0) and not _conn(x.sp) and fl(x.sp[0]) != fl(x.sp[1]), "win (nearly always)",
  "When one pawn is attacked, push the other: the king cannot be on both sides. Bring your own king if there is time.", "Take one pawn while the other is still inside your king's reach.")
T("kpkp_blocked", "One pawn each, blocked against each other", lambda x: x.mat(PAWN, PAWN) and x.pawns(1, 1) and _blocked(x), "decided by the opposition",
  lambda x: f"Attack the pawn on {sq(x.wp[0])} from the side; whoever reaches a square next to it first, without having to step back, wins it.",
  "Give the pawn up if you must, but be in front of the enemy pawn with the opposition: that still draws.")
T("kpkp_race", "One passed pawn each: a race", lambda x: x.mat(PAWN, PAWN) and len(x.sp) == len(x.wp) == len(x.spass) == 1, "one tempo decides",
  "Count both pawns to promotion. Queening first with check, or so that your queen covers the other promotion square, wins.",
  "Use king moves that come closer to both pawns at the same time.")
T("pawn_breakthrough", "Pawn ending with a breakthrough", lambda x: x.mat(PAWN, PAWN) and _breakthrough(x), "win by a pawn sacrifice",
  "Push the middle pawn; whichever pawn takes it, push the pawn on the other side: one of the three gets through.",
  "Prevent it in time: move the middle pawn before the enemy pawns reach the 5th rank.")
T("pawn_blocked", "Pawn ending with blocked pawns", lambda x: x.mat(PAWN, PAWN) and len(x.sp) >= 2 and _blocked(x), "decided by the entry squares",
  "Only the kings can move: find the square where your king breaks in and lose a move on the way (triangle) so that the opponent has to give way.",
  "Know which square you must be on when the enemy king stands at the door, and arrive there at the right moment.")
T("pawn_protected", "Pawn ending with a protected passed pawn", lambda x: x.mat(PAWN, PAWN) and any(x.b.is_attacked_by(x.c, p) and any(q in x.sp for q in x.b.attackers(x.c, p)) for p in x.spass)
  and len(x.wp) >= 1, "win (usually)",
  "The enemy king must stay near the protected passer: walk with your king to the other pawns.", "Get counterplay on the other wing or a passed pawn of your own.")
T("pawn_both_passed", "Pawn ending, both sides have a passed pawn", lambda x: x.mat(PAWN, PAWN) and x.spass and x.wpass and len(x.sp) + len(x.wp) > 2, "tempo decides",
  "Compare the passers: the one further forward or further from the enemy king is worth more. Stop theirs with the king while yours keeps their king busy.",
  "Keep your king inside the square of the enemy passer first, count the race second.")
T("pawn_up_doubled", "Pawn ending, the extra pawn is doubled", lambda x: x.mat(PAWN, PAWN) and len(x.sp) == len(x.wp) + 1 and x.wp and not x.spass and
  len({fl(p) for p in x.sp}) == len({fl(p) for p in x.wp}) and len({fl(p) for p in x.sp}) < len(x.sp), "win or draw",
  "The doubled pawn makes no passer by itself, but it gives spare moves: use them to win the opposition.", "Keep the pawns blocked: the majority is not real.")
T("pawn_up_one_wing", "Pawn ending, a pawn up on one wing", lambda x: x.mat(PAWN, PAWN) and len(x.sp) == len(x.wp) + 1 and len(x.wp) >= 1 and x.one_wing and not x.spass,
  "often a win", "King first, then the pawns: get the king in front, then trade pawns until one passed pawn with the king ahead of it is left.",
  "Keep the king in front of the pawns and trade down only into a drawn king-and-pawn ending.")

# ---------------- rook endings
_rp = lambda x: x.mat(ROOK, ROOK) and x.pawns(1, 0)
T("rook_rook", "Rook against rook without pawns", lambda x: x.mat(ROOK, ROOK) and x.pawns(0, 0), "draw", "There is nothing to win.", "Keep the king away from the edge.")
T("lucena_exact", "Lucena position", lambda x: _rp(x) and x.r(x.sp[0]) == 7 and x.sk == x.promo(x.sp[0], x.c) and fl(x.sp[0]) not in (0, 7) and abs(fl(x.wk) - fl(x.sp[0])) >= 2, "win",
  "Build the bridge: check the king one file further away, put the rook on your 4th rank, step out with the king and block the last check with the rook.",
  "Keep checking and wait for a mistake: with correct play it is lost.")
T("philidor", "Philidor defence (rook ending)", lambda x: _rp(x) and x.in_front(x.wk, x.sp[0], x.c) and x.r(x.sp[0]) <= 5 and x.r(x.sk) <= 5, "draw with correct defence",
  "Try to get the king to the 6th rank before the defender's rook has taken it.",
  lambda x: f"Rook to your 3rd rank (the {'6th' if x.c else '3rd'} rank of the board) and wait there; as soon as the pawn steps onto that rank, go behind it with the rook and check from far away.")
T("rook_pawn_cut", "Rook and pawn against rook, the king is cut off", lambda x: _rp(x) and x.r(x.sp[0]) >= 4 and fl(x.sp[0]) not in (0, 7) and
  abs(fl(x.wk) - fl(x.sp[0])) >= 3 and min(fl(x.wk), fl(x.sp[0])) < fl(x.one(R, x.c)) < max(fl(x.wk), fl(x.sp[0])) and chess.square_distance(x.sk, x.sp[0]) <= 2, "win (usually)",
  lambda x: f"The rook on {sq(x.one(R, x.c))} keeps the king away: leave it there, walk the king and the pawn up together to the Lucena position.",
  "Check from the side with as much distance as possible (at least three files between rook and pawn).")
T("rook_fh", "Rook with f- and h-pawn against rook", lambda x: x.mat(ROOK, ROOK) and x.pawns(2, 0) and {fl(p) for p in x.sp} in ({5, 7}, {0, 2})
  and x.r(x.wk) > x.r(x.sp[0]) and min(abs(fl(x.wk) - fl(p)) for p in x.sp) <= 1, "draw (often)",
  "Keep both pawns together with the king and wait for the defending king to be cut off on the back rank.", "Keep the king near the corner and the rook far away, ready for checks from the side and from behind.")
T("rook_2conn", "Rook and two connected pawns against rook", lambda x: x.mat(ROOK, ROOK) and x.pawns(2, 0) and _conn(x.sp), "win",
  "Push the pawns together with the king next to them, and hide the king from the checks in front of the pawns.", "Blockade in front of the pawns with king and rook.")
T("rook_2split", "Rook and two separated pawns against rook", lambda x: x.mat(ROOK, ROOK) and x.pawns(2, 0) and not _conn(x.sp), "win (usually)",
  "Give one pawn at the right moment to bring the other into a Lucena position.", "Win one pawn and reach the Philidor defence against the other.")
T("rook_3v2", "Rook ending, 3 against 2 on one wing", lambda x: x.mat(ROOK, ROOK) and x.pawns(3, 2) and x.one_wing and not x.spass and not x.wpass, "draw (usually)",
  "Get the king and pawns forward together; do not rush the pawns, every trade brings the draw closer.", "Active rook behind or beside the king, trade pawns whenever you can.")
T("rook_4v3", "Rook ending, 4 against 3 on one wing", lambda x: x.mat(ROOK, ROOK) and x.pawns(4, 3) and x.one_wing and not x.spass and not x.wpass, "draw (usually), but hard to hold",
  "Gain space with the e- and f-pawns, fix a weak pawn and bring the king in.",
  lambda x: "Put the h-pawn two steps forward (h5 for Black, h4 for White): it stops the attacker from gaining space there." if max(fl(p) for p in x.sp + x.wp) >= 6 else "Stop the pawns from gaining space, keep the rook active.")
T("rook_both_passers", "Rook ending, both sides have a passed pawn", lambda x: x.mat(ROOK, ROOK) and x.spass and x.wpass, "the faster pawn decides",
  "Rook behind a passed pawn, king towards the enemy one; often you give the rook for their pawn and win with yours.", "The same: count who has to give the rook first.")
T("rook_behind", "Rook ending, the rook is behind its own passed pawn", lambda x: x.mat(ROOK, ROOK) and any(fl(x.one(R, x.c)) == fl(p) and x.r(x.one(R, x.c)) < x.r(p) for p in x.spass) and len(x.sp) >= 1 and x.wp,
  "good winning chances", "Every step of the pawn gives your rook more room and theirs less: push it, then walk the king to the other pawns.",
  "Block the pawn with the king, not with the rook, so that the rook stays active.")
T("rook_front", "Rook ending, the rook is in front of its own passed pawn", lambda x: x.mat(ROOK, ROOK) and len(x.spass) == 1 and x.wp and fl(x.one(R, x.c)) == fl(x.spass[0]) and x.r(x.one(R, x.c)) > x.r(x.spass[0]),
  "harder to win than with the rook behind the pawn", "The rook has no moves of its own: try to bring it behind or beside the pawn, or use the king to free it.",
  "Rook behind the pawn; keep the king where checks cannot free the enemy rook (on the 2nd rank near the corner).")
T("rook_two_up", "Rook ending, two pawns up", lambda x: x.mat(ROOK, ROOK) and len(x.sp) - len(x.wp) >= 2 and x.wp, "win (usually)",
  "Take no risks: keep the king safe from checks, trade a pair of pawns if it makes a passed pawn, trade rooks only into a won pawn ending.", "Active rook, attack pawns from behind.")
T("rook_vs_pawn", "Rook against one pawn", lambda x: x.mat(ROOK, PAWN) and x.pawns(0, 1), "win if the king is close, otherwise a draw",
  "Bring your king; if the enemy king stands apart from its pawn, cut it off with the rook on your 5th rank.", "Use your king to keep the other king away (shoulder) while the pawn runs.")
T("rook_vs_pawns", "Rook against pawns", lambda x: x.mat(ROOK, PAWN) and x.wp, "depends on how far the pawns are",
  "Stop the pawns early, from behind or with the king. Two connected pawns on the 6th rank beat a rook on its own.", "Push connected pawns together, supported by the king.")
T("rook_pawns_vs_king", "Rook and pawns against a bare king", lambda x: x.mat(ROOK, PAWN) and x.sp and not x.wp, "win", "Cut the king off with the rook and queen the pawn, or mate with rook and king.", "Hope for stalemate.")
T("two_rooks_vs_rook", "Two rooks against one rook", lambda x: x.mat((0, 0, 2, 0), ROOK), "win", "Trade one pair of rooks or attack the king with both; watch out for perpetual checks.", "Keep checking.")
T("two_rooks_vs_rook_minor", "Two rooks against rook and minor piece", lambda x: x.s == (0, 0, 2, 0) and x.w in ((1, 0, 1, 0), (0, 1, 1, 0)), "the exchange up: better for the rooks",
  "Open a file and trade one pair of rooks: the last rook then has no opponent.", "Keep your rook, keep the position closed and give the minor piece a protected square.")
_opp = lambda x: x.dark(x.one(B, x.c)) != x.dark(x.one(B, not x.c))
T("rook_opp_bishops", "Rooks and opposite-coloured bishops", lambda x: x.mat((0, 1, 1, 0), (0, 1, 1, 0)) and _opp(x), "the attacker has real chances",
  "With rooks on, opposite bishops help the side that attacks: play on the squares your bishop controls and theirs cannot, against the king or a fixed pawn.",
  "Trade the rooks: the bishop ending alone is usually a draw.")
T("rook_same_bishops", "Rooks and bishops of the same colour", lambda x: x.mat((0, 1, 1, 0), (0, 1, 1, 0)) and not _opp(x), "structure and activity decide",
  "Fix enemy pawns on the colour of the bishops, take the open file.", "Trade the bad bishop or put the pawns on the other colour.")
T("rook_knights", "Rook and knight each", lambda x: x.mat((1, 0, 1, 0), (1, 0, 1, 0)), "activity decides", "Knight on a protected central square, rook on the open file: then go for the weak pawns.", "Drive the knight away with a pawn, contest the file.")
T("rook_bishop_v_knight", "Rook and bishop against rook and knight", lambda x: x.s != x.w and {x.s, x.w} == {(0, 1, 1, 0), (1, 0, 1, 0)}, "rook and bishop usually work better together",
  "Rook and bishop: open the position and play on both wings. Rook and knight: keep it closed and find a square no pawn can attack.", "")

# ---------------- minor pieces
T("bishop_vs_pawn", "Bishop against one pawn", lambda x: x.mat(BIS, PAWN) and x.pawns(0, 1), "draw", "Give the bishop for the pawn if necessary.", "Push with the king in support.")
T("knight_vs_pawn", "Knight against one pawn", lambda x: x.mat(KN, PAWN) and x.pawns(0, 1), lambda x: "draw if the knight is in time" if fl(x.wp[0]) in (0, 7) else "draw (usually)",
  lambda x: "Rook pawns are the hardest for a knight: reach the square in front of the pawn before it gets to the 7th rank." if fl(x.wp[0]) in (0, 7) else "Control the square in front of the pawn; the knight stops it even without the king.",
  "Use the king to keep the knight away from the square in front of the pawn.")
_bb = lambda x: x.mat(BIS, BIS)
T("opp_one_pawn", "Opposite-coloured bishops, one pawn up", lambda x: _bb(x) and _opp(x) and len(x.sp) - len(x.wp) == 1 and len(x.wp) == 0, "draw", "Nothing can be forced.", "Give the bishop for the pawn or block it.")
T("opp_two_conn", "Opposite-coloured bishops, two connected pawns", lambda x: _bb(x) and _opp(x) and x.pawns(2, 0) and _conn(x.sp), "win if the pawns reach the 6th rank",
  "Keep the pawns side by side on the 5th and push the one the enemy bishop cannot stop; bring the king first.", "Put the bishop where it attacks one pawn and guards the square in front of the other.")
T("opp_two_split", "Opposite-coloured bishops, two separated pawns", lambda x: _bb(x) and _opp(x) and x.pawns(2, 0) and not _conn(x.sp), "win with three or more files between the pawns (rule of thumb)",
  "The further apart the pawns, the better: the king goes to the pawn that the enemy bishop has to stop.", "King in front of one pawn, bishop on the diagonal of the other.")
T("same_one_pawn", "Bishops of the same colour, one pawn", lambda x: _bb(x) and not _opp(x) and x.pawns(1, 0), "draw if the defending king gets in front",
  "Drive the bishop off the pawn's diagonal: offer your bishop on it.", "King in front of the pawn on a square of the other colour than the bishops: then it is a draw.")
T("bad_bishop", "Bishops of the same colour: one bishop is blocked by its own pawns", lambda x: _bb(x) and not _opp(x) and len(x.wp) >= 3 and
  sum(x.dark(p) == x.dark(x.one(B, not x.c)) for p in x.wp) >= len(x.wp) - 1 and sum(x.dark(p) == x.dark(x.one(B, x.c)) for p in x.sp) <= len(x.sp) - 2, "usually better for the side with the free bishop",
  "Tie the bishop to the defence of its pawns, then go in with the king or put the opponent in zugzwang.", "Move the pawns to the other colour while you can.")
T("bp_vs_n", "Bishop and pawn against knight", lambda x: x.mat(BIS, KN) and x.pawns(1, 0), "draw if the king is in front of the pawn", "Take squares away from the knight with the bishop, push when the king is cut off.", "King in front of the pawn; keep the knight close to it.")
T("np_vs_b", "Knight and pawn against bishop", lambda x: x.mat(KN, BIS) and x.pawns(1, 0), "draw (usually)", "Block the bishop's diagonal with the knight.", "Keep the bishop on the diagonal in front of the pawn; with enough room it is a draw.")
T("np_vs_n", "Knight and pawn against knight", lambda x: x.mat(KN, KN) and x.pawns(1, 0), "win or draw", "Bring the king to the pawn and drive off or trade the knight.", "Stay near the pawn; give the knight for it at the last moment.")
T("b_v_n_one", "Bishop against knight, pawns on one wing", lambda x: x.s != x.w and {x.s, x.w} == {BIS, KN} and x.one_wing and len(x.sp) + len(x.wp) >= 3, "the knight is not worse here",
  "On one wing the long range of the bishop counts for little; the knight can attack both colours.", "")
T("b_v_n_two", "Bishop against knight, pawns on both wings", lambda x: x.s != x.w and {x.s, x.w} == {BIS, KN} and x.both_wings, "the bishop is usually better",
  "Bishop: play on both wings, put pawns on the colour the bishop does not cover and keep the knight away from protected squares. Knight: block the position and find a protected square in the middle.", "")
T("knights_one", "Knight ending, pawns on one wing", lambda x: x.mat(KN, KN) and x.one_wing and len(x.sp) + len(x.wp) >= 3, "an extra pawn often wins, but less easily", "King and knight in front of the pawns, create a passed pawn.", "Trade pawns; giving the knight for the last pawn draws.")
T("nn_vs_pawn", "Two knights against a pawn", lambda x: x.mat((2, 0, 0, 0), PAWN) and len(x.wp) >= 1 and not x.sp, "win only if the pawn is stopped early enough",
  "Block the pawn with one knight, drive the king to a corner with the other: the pawn move takes the stalemate away.", "Get the pawn past its middle rank, or keep the king out of the corner.")
T("bb_vs_n", "Two bishops against a knight", lambda x: x.mat((0, 2, 0, 0), KN) and x.pawns(0, 0), "win, but it takes a long time", "Separate knight and king and push them to the edge.", "Keep king and knight together.")
T("bb_vs_b", "Two bishops against a bishop", lambda x: x.mat((0, 2, 0, 0), BIS) and x.pawns(0, 0), "draw", "Nothing can be forced.", "Stay off the edge.")
T("minor_up", "A minor piece up", lambda x: x.s[2:] == x.w[2:] == (0, 0) and sum(x.s) == sum(x.w) + 1 and x.wp and x.sp and sum(x.w) >= 1, "win (usually)",
  "Trade pieces, not pawns: with fewer pieces the extra one counts for more. Then win pawns with it.", "Trade pawns, not pieces.")
T("two_minors_each", "Two minor pieces each", lambda x: x.s[2:] == x.w[2:] == (0, 0) and sum(x.s) == sum(x.w) == 2 and x.s[1] < 2 and x.w[1] < 2, "structure and king decide",
  "Improve the worst piece, bring the king to the centre and trade the piece that guards the weak pawns.", "Trade the attacker's best piece.")

# ---------------- queens
T("q_vs_pawn_draw", "Queen against a rook or bishop pawn on the 7th", lambda x: x.mat(QU, PAWN) and x.pawns(0, 1) and x.r(x.wp[0], not x.c) == 7 and fl(x.wp[0]) in (0, 2, 5, 7) and chess.square_distance(x.wk, x.wp[0]) <= 1
  and chess.square_distance(x.sk, x.wp[0]) >= 5, "draw: the king is too far away", "Only wins when your king is close enough to help with the mate.",
  lambda x: "Go into the corner in front of the pawn: if the queen guards the pawn's square, you are stalemated." if fl(x.wp[0]) in (0, 7) else "Go into the corner next to the pawn: taking the pawn is stalemate.")
T("q_vs_pawn_win", "Queen against a pawn on the 7th", lambda x: x.mat(QU, PAWN) and x.pawns(0, 1) and x.r(x.wp[0], not x.c) == 7 and fl(x.wp[0]) in (1, 3, 4, 6)
  and x.b.turn == x.c, "win",
  "Check until the king has to step in front of its pawn, then bring your king one step closer; repeat.", "Keep the king next to the pawn and off the square in front of it.")
T("qp_vs_q_rook", "Queen and rook pawn against queen", lambda x: x.mat(QU, QU) and x.pawns(1, 0) and fl(x.sp[0]) in (0, 7), "draw (often)", "Hide the king from the checks near the enemy king.", "King in the corner far from the pawn or in front of it; keep checking.")
T("qp_vs_q", "Queen and pawn against queen", lambda x: x.mat(QU, QU) and x.pawns(1, 0), "win or draw", "Centralise the queen; answer a check with a check of your own that trades queens.", "King in front of the pawn if you can, otherwise as far from it as possible; keep checking.")
T("q_passer", "Queen ending with a far advanced passed pawn", lambda x: x.mat(QU, QU) and any(x.r(p) >= 6 for p in x.spass), "the passed pawn counts more than extra pawns",
  "The queen alone can bring the pawn home: support it from behind or from the centre, and hide the king.", "Perpetual check; otherwise block the pawn with the queen.")
T("q_vs_rp", "Queen against rook and pawn", lambda x: x.mat(QU, ROOK) and x.pawns(0, 1), "win, or a fortress", "Break the link between rook, king and pawn with checks.",
  "Fortress: the pawn protects the rook, the rook cuts off the king, and your king stays next to the pawn.")
T("q_vs_r_pawns", "Queen against rook, with pawns", lambda x: x.mat(QU, ROOK) and len(x.sp) + len(x.wp) >= 1, "win (usually)", "Attack loose pawns with checks, make a passed pawn; the king helps at the end.", "Put the rook on a square protected by a pawn and build a wall the king cannot cross.")
T("q_vs_2minors", "Queen against two minor pieces", lambda x: x.s == QU and sum(x.w[:2]) == 2 and x.w[2:] == (0, 0), "win with pawns on the board (usually)", "Create a passed pawn or attack two things at once.", "Keep the pieces protected by each other or by pawns.")
T("q_vs_3minors", "Queen against three minor pieces", lambda x: {x.s[3], x.w[3]} == {0, 1} and max(sum(x.s[:3]), sum(x.w[:3])) == 3 and min(sum(x.s[:3]), sum(x.w[:3])) == 0 and x.s[2] == x.w[2] == 0, "roughly equal, often better for the pieces",
  "Pieces: work together against one target. Queen: trade a piece or open the enemy king.", "")
T("q_pawns_vs_pawns", "Queen against pawns", lambda x: x.mat(QU, PAWN) and len(x.wp) >= 2, "win (usually)", "Stop the most advanced pawn first, then pick up the rest with checks.", "Push connected pawns to the 7th rank with the king next to them.")
T("q_minor_each", "Queen and minor piece each", lambda x: x.s[2] == x.w[2] == 0 and x.s[3] == x.w[3] == 1 and sum(x.s[:2]) == sum(x.w[:2]) == 1, "king safety decides", "Attack: bring queen and minor piece together near the enemy king: a bishop works on its own colour, a knight gives the checks that the queen cannot.", "Trade queens if your king is the weaker one.")
