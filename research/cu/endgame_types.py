"""Endgame types: what kind of ending is on the board, how it usually ends and the plan for each side.

Own words, based on standard endgame theory (Capablanca, Averbakh, Dvoretsky, Shereshevsky). The classifier looks
only at the material (and a few board facts: bishop colours, rook pawns, passed pawns, pawn wings), most specific
type first, so every type shown can be checked on the board.
"""
from __future__ import annotations

import chess

P, N, B, R, Q = chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN


def _mat(b: chess.Board, c: bool) -> dict:
    return {pt: len(b.pieces(pt, c)) for pt in (P, N, B, R, Q)}


def _pieces(m: dict) -> tuple:
    return (m[N], m[B], m[R], m[Q])


def _sq_color(sq: int) -> int:
    return (chess.square_file(sq) + chess.square_rank(sq)) % 2


def facts(b: chess.Board) -> dict:
    w, k = _mat(b, chess.WHITE), _mat(b, chess.BLACK)
    pw, pb = list(b.pieces(P, chess.WHITE)), list(b.pieces(P, chess.BLACK))
    files = {chess.square_file(s) for s in pw + pb}
    f = dict(w=w, b=k, pw=len(pw), pb=len(pb))
    bw, bb = list(b.pieces(B, chess.WHITE)), list(b.pieces(B, chess.BLACK))
    f["opp_bishops"] = len(bw) == 1 and len(bb) == 1 and _sq_color(bw[0]) != _sq_color(bb[0])
    f["same_bishops"] = len(bw) == 1 and len(bb) == 1 and _sq_color(bw[0]) == _sq_color(bb[0])
    f["one_wing"] = bool(files) and (max(files) - min(files) <= 3)
    f["both_wings"] = bool(files) and min(files) <= 2 and max(files) >= 5
    f["rook_pawn_only"] = bool(pw + pb) and all(chess.square_file(s) in (0, 7) for s in pw + pb)
    f["passed_w"] = sum(_passed(b, s, chess.WHITE) for s in pw)
    f["passed_b"] = sum(_passed(b, s, chess.BLACK) for s in pb)
    f["bishops"] = (bw, bb)
    return f


def _side(f: dict) -> tuple:
    """(stronger, weaker) material dicts by simple count, and which colour is stronger."""
    val = lambda m: m[P] + 3 * m[N] + 3 * m[B] + 5 * m[R] + 9 * m[Q]
    return (chess.WHITE, f["w"], f["b"]) if val(f["w"]) >= val(f["b"]) else (chess.BLACK, f["b"], f["w"])


def _is(m: dict, n=0, b=0, r=0, q=0) -> bool:
    return _pieces(m) == (n, b, r, q)


# Each type: id, name, test(f, strong, weak) -> bool, usual result, plan for the stronger side, plan for the defender.
TYPES = []


def T(id_, name, test, result, attack, defend):
    TYPES.append(dict(id=id_, name=name, test=test, result=result, attack=attack, defend=defend))


# ---------------- basic mates
T("kqk", "Queen against bare king", lambda f, s, w: _is(s, q=1) and s[P] == 0 and _is(w) and w[P] == 0, "win",
  "Push the king to the edge with the queen a knight's move away, bring your own king, then mate. Watch for stalemate.",
  "Stay in the centre as long as possible and hope for stalemate.")
T("krk", "Rook against bare king", lambda f, s, w: _is(s, r=1) and s[P] == 0 and _is(w) and w[P] == 0, "win",
  "Make a box with the rook and shrink it, using your king to take away squares; mate on the edge.",
  "Keep the king in the middle of the box and attack the rook when it is unprotected.")
T("kbbk", "Two bishops against bare king", lambda f, s, w: _is(s, b=2) and _is(w) and w[P] == 0 and s[P] == 0, "win",
  "Bishops side by side form a wall; drive the king to a corner and mate with the king's help.",
  "Head for the centre; any corner is lost, but it takes time.")
T("kbnk", "Bishop and knight against bare king", lambda f, s, w: _is(s, n=1, b=1) and _is(w) and w[P] == 0 and s[P] == 0, "win",
  "Drive the king to a corner of the bishop's colour (the W-manoeuvre with the knight); mate within 33 moves of perfect play.",
  "Run to the corner of the other colour; the attacker must know the method and the 50-move rule counts.")
T("knnk", "Two knights against bare king", lambda f, s, w: _is(s, n=2) and _is(w) and w[P] == 0 and s[P] == 0, "draw",
  "No forced mate: the defender is only mated by a blunder.", "Avoid the corner squares where a mate in one is possible.")
T("kminork", "A single minor piece against bare king", lambda f, s, w: (_is(s, n=1) or _is(s, b=1)) and s[P] == 0 and _is(w) and w[P] == 0,
  "draw", "Not enough material to mate.", "Nothing to fear.")

# ---------------- pawn endings
T("kpk_rook", "King and rook pawn against king", lambda f, s, w: _is(s) and _is(w) and s[P] == 1 and w[P] == 0 and f["rook_pawn_only"],
  "draw (often)", "Only wins if the defending king cannot reach the corner in front of the pawn; push with the king shouldering the defender away.",
  "Get the king to the corner square in front of the pawn: then it is a draw.")
T("kpk", "King and pawn against king", lambda f, s, w: _is(s) and _is(w) and s[P] == 1 and w[P] == 0, "win or draw",
  "Get your king in front of the pawn onto a key square (for a pawn on its 2nd to 4th rank, the squares two ranks in front of it; once it has crossed the middle, the squares one rank in front); use the opposition.",
  "Stand in front of the pawn and take the opposition; if the king is pushed back, step straight back, not sideways.")
T("kppk", "Two pawns against bare king", lambda f, s, w: _is(s) and _is(w) and s[P] == 2 and w[P] == 0, "win (nearly always)",
  "Connected pawns protect each other and win by themselves; separated pawns win too because the king cannot hold both.",
  "Only two rook pawns on the same file or an a-pawn with a wrong-coloured bishop draw.")
T("kpkp", "King and pawn against king and pawn", lambda f, s, w: _is(s) and _is(w) and s[P] == 1 and w[P] == 1, "draw or win by one tempo",
  "Count the moves: the king that wins the enemy pawn first, or promotes with check, decides. The square rule shows if a king catches a pawn.",
  "Race to the enemy pawn or to the square in front of your own pawn; count every tempo.")
T("pawn_outside", "Pawn ending with an outside passed pawn", lambda f, s, w: _is(s) and _is(w) and w[P] and f["both_wings"] and (f["passed_w"] or f["passed_b"]) and s[P] > 1,
  "win for the side with the outside passer (usually)",
  "Push the outside passed pawn to pull the enemy king away, then take the pawns on the other wing with your king.",
  "Keep the king near the passer only if the other wing is safe; otherwise race to the other wing.")
T("pawn_majority", "Pawn ending with a pawn majority", lambda f, s, w: _is(s) and _is(w) and s[P] > w[P] and s[P] >= 2, "win (usually)",
  "Create a passed pawn from the majority (the pawn with no opponent goes first), keep the king active and win the race.",
  "Use the king to stop the passer and keep your own pawns safe from the attacking king.")
T("pawn_equal", "Pawn ending with equal pawns", lambda f, s, w: _is(s) and _is(w) and s[P] == w[P] and s[P] >= 2, "decided by the kings",
  "The more active king wins: march to the enemy pawns, use the opposition and zugzwang; keep a spare tempo (a pawn move in reserve).",
  "Keep the king active too; avoid pawn moves that give the enemy king entry squares.")
T("pawn_down", "Pawn ending, a pawn down", lambda f, s, w: _is(s) and _is(w) and s[P] > w[P] and w[P] >= 1, "win (usually)",
  "Trade into a won king-and-pawn ending or create a passed pawn; every pawn trade helps you.",
  "Keep pawns on the board, block the passer with the king and look for a counter-passer.")

# ---------------- rook endings
T("lucena", "Rook and pawn against rook (pawn far advanced, Lucena type)",
  lambda f, s, w: _is(s, r=1) and _is(w, r=1) and s[P] == 1 and w[P] == 0 and not f["rook_pawn_only"], "win if the pawn is supported by its king",
  "Lucena method: get your king in front of the pawn, cut the enemy king off by a file, then 'build a bridge' with the rook on the 4th rank to block the checks.",
  "Philidor defence: keep your rook on your third rank until the pawn advances, then give checks from behind; keep your king in front of the pawn.")
T("krpkr_rook", "Rook and rook pawn against rook", lambda f, s, w: _is(s, r=1) and _is(w, r=1) and s[P] == 1 and w[P] == 0 and f["rook_pawn_only"],
  "draw (often)", "Win only if the defending king is cut off far away; bring the king to shelter from checks.",
  "Vančura idea when the pawn is on the 6th: attack the pawn from the side so it needs the rook's protection; or get the king in front.")
T("rook_2v1_one_wing", "Rook ending, two pawns against one on the same wing", lambda f, s, w: _is(s, r=1) and _is(w, r=1) and s[P] == 2 and w[P] == 1 and f["one_wing"],
  "draw (often) or win", "Create a passed pawn with the king's support; avoid trading the last pawns.", "Trade pawns: rook against rook and pawn on one wing is often a draw.")
T("rook_3v3_one_wing", "Rook ending, all pawns on one wing", lambda f, s, w: _is(s, r=1) and _is(w, r=1) and f["one_wing"] and s[P] - w[P] == 1 and w[P] >= 2,
  "draw (usually)", "Push the majority slowly with the king in front; try to create a passed pawn and keep the enemy king passive.",
  "Keep the pawns on the same wing, keep the king in front of them and the rook active; 4 against 3 on one side is usually a draw.")
T("rook_both_wings", "Rook ending, extra pawn with pawns on both wings", lambda f, s, w: _is(s, r=1) and _is(w, r=1) and s[P] > w[P] and f["both_wings"],
  "win (often)", "Rook behind the passed pawn, king active; use the passer to tie the enemy rook down and win pawns on the other wing with the king.",
  "Keep the rook active and behind the passed pawn if you can; activity is worth more than a pawn in rook endings.")
T("rook_equal", "Rook ending with equal pawns", lambda f, s, w: _is(s, r=1) and _is(w, r=1) and s[P] == w[P] and s[P] >= 1, "draw (usually)",
  "Rook activity decides: rook to the 7th rank or behind a passed pawn, king to the centre; target weak pawns.",
  "Keep the rook active, never passive on the back rank; trade the opponent's most dangerous pawn.")
T("rook_down", "Rook ending, material up", lambda f, s, w: _is(s, r=1) and _is(w, r=1) and s[P] > w[P], "win or draw",
  "Rook behind your passed pawn, king supports it, cut the enemy king off from it.",
  "Rook behind the passer, active king; 'all rook endings are drawn' is a joke with some truth.")
T("double_rook", "Double rook ending", lambda f, s, w: _is(s, r=2) and _is(w, r=2), "depends on activity",
  "Double on an open file or on the 7th rank; two rooks on the 7th often decide.", "Contest the open files and keep the back rank safe.")
T("krkb", "Rook against bishop", lambda f, s, w: _is(s, r=1) and _is(w, b=1) and s[P] == 0 and w[P] == 0, "draw (usually)",
  "Win only if the defending king goes to the wrong corner (the corner of the bishop's colour is safe).",
  "Head for the corner that is not the colour of your bishop.")
T("krkn", "Rook against knight", lambda f, s, w: _is(s, r=1) and _is(w, n=1) and s[P] == 0 and w[P] == 0, "draw (usually)",
  "Separate the knight from its king; a lone knight far away is lost.", "Keep king and knight together, away from the corners.")
T("rook_vs_minor_pawns", "Rook against a minor piece, with pawns", lambda f, s, w: _is(s, r=1) and (_is(w, b=1) or _is(w, n=1)) and s[P] + w[P] > 0,
  "usually a win for the rook", "The exchange up: open files for the rook, avoid blocked positions; giving the exchange back into a won pawn ending is a key idea.",
  "Build a fortress: pawns on the colour of your bishop, no open files, king near the pawns.")
T("rook_vs_two_minors", "Rook against two minor pieces", lambda f, s, w: (_is(s, n=1, b=1) or _is(s, b=2) or _is(s, n=2)) and _is(w, r=1),
  "the two pieces are often better", "Coordinate the two pieces against a target and avoid rook checks; the bishop pair is especially strong.",
  "Pick off pawns with the rook and keep the pieces apart.")
T("rook_minor_vs_rook", "Rook and minor piece against rook", lambda f, s, w: (_is(s, r=1, b=1) or _is(s, n=1, r=1)) and _is(w, r=1) and w[P] == 0 and s[P] == 0,
  "draw (mostly)", "Philidor's winning positions exist with rook and bishop, but most cases are drawn with correct defence.",
  "Keep the king away from the edge, use the Cochrane or second-rank defence.")

# ---------------- minor piece endings
T("wrong_bishop", "Bishop and rook pawn of the wrong colour", lambda f, s, w: _is(s, b=1) and _is(w) and w[P] == 0 and s[P] >= 1 and f["rook_pawn_only"],
  "draw if the defending king reaches the corner", "Keep the defending king out of the corner in front of the pawn.",
  "Get to the corner: if the bishop does not control the promotion square, it is a draw.")
T("kbpk", "Bishop and pawn against king", lambda f, s, w: _is(s, b=1) and _is(w) and w[P] == 0 and s[P] >= 1, "win", "Escort the pawn with king and bishop; the bishop controls the squares the king cannot.",
  "Blockade in front of the pawn on a square the bishop does not control.")
T("knpk", "Knight and pawn against king", lambda f, s, w: _is(s, n=1) and _is(w) and w[P] == 0 and s[P] >= 1, "win (usually)",
  "King escorts the pawn; with a rook pawn on the 7th there are drawing traps.", "Blockade in front of the pawn; knights are clumsy against a well-placed king.")
T("opp_bishops", "Opposite-coloured bishops", lambda f, s, w: _is(s, b=1) and _is(w, b=1) and f["opp_bishops"], "draw (often), even two pawns down",
  "Win needs two passed pawns far apart, or pawns the enemy bishop cannot stop; put your pawns on squares your bishop does not cover.",
  "Blockade with the king on one passer and the bishop on the other; put pawns on the colour of your bishop.")
T("same_bishops", "Bishops of the same colour", lambda f, s, w: _is(s, b=1) and _is(w, b=1) and f["same_bishops"], "the better bishop and king decide",
  "Fix enemy pawns on the colour of the bishops so they become targets; centralise the king; zugzwang often wins.",
  "Keep pawns off the bishop's colour and the king active.")
T("bishop_vs_knight", "Bishop against knight", lambda f, s, w: (_is(s, b=1) and _is(w, n=1)) or (_is(s, n=1) and _is(w, b=1)),
  "depends on the pawns", "The bishop is better with pawns on both wings and an open position; the knight is better with pawns on one wing, blocked pawns or an outpost.",
  "With the knight: blockade and keep pawns together; with the bishop: open the position and create play on both wings.")
T("knight_ending", "Knight ending", lambda f, s, w: _is(s, n=1) and _is(w, n=1), "like a pawn ending",
  "Knight endings play like pawn endings: an extra pawn usually wins, an outside passer is very strong because the knight cannot cover both wings.",
  "Keep the knight near your king and the enemy passer; knights find drawing forks.")
T("minor_vs_pawns", "Minor piece against pawns", lambda f, s, w: (_is(s, b=1) or _is(s, n=1)) and _is(w) and w[P] >= 1,
  "the pawns can be dangerous", "Stop the pawns with the piece and pick them off with the king; two connected passed pawns on the 6th beat a minor piece.",
  "Push connected passers together, supported by the king; a rook pawn against a knight is hardest to stop.")
T("bishop_pair", "Bishop pair in the endgame", lambda f, s, w: s[B] == 2 and w[B] < 2 and s[R] == w[R] and s[Q] == w[Q] == 0, "the bishop pair is an advantage",
  "Open the position, put the bishops on long diagonals and create play on both wings.",
  lambda x: "Keep the position closed and trade one bishop." if sum(x.w[:2]) else "Keep the pawns together and look for a chance to give the last piece for the last pawns.")

# ---------------- queen endings
T("kqkp", "Queen against pawn", lambda f, s, w: _is(s, q=1) and _is(w) and w[P] == 1 and s[P] == 0, "win, except with a rook or bishop pawn on the 7th",
  "Force the king in front of the pawn with checks, then bring your king one step closer each time.",
  "With an a-, c-, f- or h-pawn on the 7th: stalemate tricks can draw if the enemy king is far away.")
T("kqkr", "Queen against rook", lambda f, s, w: _is(s, q=1) and _is(w, r=1) and s[P] == 0 and w[P] == 0, "win (difficult)",
  "Philidor's method: push king and rook to the edge, reach a zugzwang position, then fork or separate the rook from the king.",
  "Keep the rook close to the king, look for stalemate and skewer tricks.")
T("kqkminor", "Queen against a minor piece", lambda f, s, w: _is(s, q=1) and (_is(w, b=1) or _is(w, n=1)), "win",
  "Separate the piece from the king and win it with a fork or a pin.", "Keep the piece next to the king.")
T("queen_ending", "Queen ending", lambda f, s, w: _is(s, q=1) and _is(w, q=1), "the king's safety decides",
  "A far-advanced passed pawn and a king that is safe from checks decide; use the king as a shield, centralise the queen.",
  "Perpetual check is the main resource: keep your queen active and checking.")
T("q_vs_two_rooks", "Queen against two rooks", lambda f, s, w: (_is(s, r=2) and _is(w, q=1)) or (_is(s, q=1) and _is(w, r=2)), "two rooks are often better",
  "Rooks: double up on targets and protect each other. Queen: hunt loose rooks and look for perpetual check.", "")
T("queen_vs_rook_minor", "Queen against rook and minor piece", lambda f, s, w: _is(s, q=1) and (_is(w, b=1, r=1) or _is(w, n=1, r=1)), "roughly equal",
  "The queen needs open lines and targets; pawns decide.", "Keep rook and piece protected and coordinated.")

# ---------------- general fall-backs (pieces still on)
T("rooks_minors", "Rook and minor pieces ending", lambda f, s, w: s[R] >= 1 and w[R] >= 1 and (s[N] + s[B] + w[N] + w[B]) >= 1 and s[Q] == w[Q] == 0,
  "depends on activity", "Trade into an ending your extra pawn or better structure wins; keep the pieces active and the king close to the centre.",
  "Trade pawns, not pieces, when you are worse; aim for a rook ending or opposite bishops.")


from .divide import phase
from .basics import passed as _passed
from . import endgame_types_more as _M    # noqa: E402

TYPES[:0] = _M.MORE                              # decided by the position: tried before the material-only types


def _outside_square(b: chess.Board, col: chess.Color) -> str | None:
    """A passed pawn of `col` that the enemy king cannot catch (rule of the square, side to move counted)."""
    ek = b.king(not col)
    if ek is None:
        return None
    for p in b.pieces(chess.PAWN, col):
        f, r = chess.square_file(p), chess.square_rank(p)
        if any(chess.square_file(x) == f and (chess.square_rank(x) > r if col == chess.WHITE else chess.square_rank(x) < r)
               for x in b.piece_map() if x != p):
            continue                                        # something stands in front of it
        prom = chess.square(f, 7 if col == chess.WHITE else 0)
        n = abs(chess.square_rank(prom) - r) - (1 if r == (1 if col == chess.WHITE else 6) else 0)
        dk = chess.square_distance(ek, prom) - (1 if b.turn != col else 0)
        if dk > n:
            return chess.FILE_NAMES[f]
    return None


def classify(b: chess.Board) -> dict | None:
    """The most specific endgame type for this position (None when it is no endgame by the Lichess rule), with its words explained."""
    t = _classify(b)
    for k in ("attack", "defend") if t else ():
        if "opposition" in t[k]:
            t[k] = t[k].replace("the opposition", "the opposition (the kings face each other with one square between them, and the one who has to move must give way)", 1)
            break
    return t


def _classify(b: chess.Board) -> dict | None:
    if phase(b) != "endgame":
        return None
    f = facts(b)
    col, s, w = _side(f)
    val = lambda m: m[P] + 3 * m[N] + 3 * m[B] + 5 * m[R] + 9 * m[Q]
    even = val(f["w"]) == val(f["b"])
    views = [_M.View(b, col)] + ([_M.View(b, not col)] if even else [])
    for t in TYPES:
        try:
            x = next((v for v in views if t["vtest"](v)), None) if "vtest" in t else views[0]
            if x is not None if "vtest" in t else t["test"](f, s, w):
                t = {k: (v(x) if callable(v) and k in ("result", "attack", "defend") else v) for k, v in t.items()}
                d_ = t["defend"]
                if "colour of your bishop" in d_ and w[B] == 0:
                    d_ = "Keep the knight next to your king and pawns, block passed pawns and avoid open files for the rook."
                at_ = t["attack"]
                if t["id"] in ("kpk", "kqk", "kpk_front") or (t["id"] in ("pawn_outside", "pawn_majority", "pawn_equal", "pawn_down", "pawn_up_one_wing") and len(b.pieces(chess.PAWN, col)) >= 1):
                    sq_ = _outside_square(b, col)          # the rule of the square: the pawn runs on its own
                    if sq_:
                        return dict(id=t["id"], name=t["name"], result="the pawn queens by itself",
                                    attack=f"Just push the {sq_}-pawn: the enemy king is outside its square and cannot catch it.",
                                    defend="", stronger=("White" if col == chess.WHITE else "Black"))
                if t["id"] == "rooks_minors":          # say what the material really is
                    pc = lambda m: 3 * m[N] + 3 * m[B] + 5 * m[R]
                    if pc(s) > pc(w):
                        at_ = ("With the extra exchange or piece: trade pieces, not pawns, make a passed pawn and use the rook "
                               "on open files; the king joins in once the pieces are traded.")
                        d_ = "Keep pawns on the board, keep your pieces together and avoid rook trades; look for a fortress."
                    elif s[P] > w[P]:
                        d_ = "Trade pawns, not pieces; activate your rook and aim for counterplay against the pawns."
                    else:
                        at_ = "Material is level: the more active rook and king decide; create a target and a passed pawn."
                        d_ = ""
                return dict(id=t["id"], name=t["name"], result=t["result"], attack=at_, defend=d_,
                            stronger=(("White" if x.c else "Black") if t["id"] in ("pawn_breakthrough", "bad_bishop") else "both sides" if even else "White" if col == chess.WHITE else "Black"))
        except Exception:    # noqa: BLE001
            continue
    return None


def through_game(plies: list, min_plies: int = 4) -> list:
    """The endgame types the game went through: [{idx, type...}], each kept for at least min_plies plies. Only where the endgame of
    this game has begun (the phase of the ply)."""
    seq = []
    for i, q in enumerate(plies):
        if q.get("phase") != "endgame":
            seq.append(None)
            continue
        b = chess.Board(q["fen"])
        b.push(chess.Move.from_uci(q["uci"]))
        t = classify(b)
        seq.append(t["id"] if t else None)
    out, i = [], 0
    while i < len(seq):
        j = i
        while j < len(seq) and seq[j] == seq[i]:
            j += 1
        if seq[i] and j - i >= min_plies and (not out or out[-1]["id"] != seq[i]):
            k = min(i + 2, j - 1)                 # after any recapture: who is really ahead
            b = chess.Board(plies[k]["fen"])
            b.push(chess.Move.from_uci(plies[k]["uci"]))
            t = classify(b) or {}
            if t.get("id") != seq[i]:
                b = chess.Board(plies[i]["fen"])
                b.push(chess.Move.from_uci(plies[i]["uci"]))
                t = classify(b)
            t["idx"] = i
            out.append(t)
        i = j
    return out
