"""Concept detectors: explicit, testable board rules over a position and an engine line.

Each detector answers "is concept X present in this line, and where?" and returns evidence (squares,
pieces, the ply) so every claim can be checked. They are written from the definitions in
knowledge/concepts/*.yaml, independently of the Lichess tagger (which is used only as ground truth;
tests/test_independence.py checks that this module never imports it).

Conventions:
  board  : the root position (side to move = "us")
  line   : list of UCI moves starting with our move (engine PV, settled)
  Evidence(concept, ply, squares, detail)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import chess

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook",
        chess.QUEEN: "queen", chess.KING: "king"}
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


@dataclass
class Evidence:
    concept: str
    ply: int
    squares: list[str] = field(default_factory=list)
    detail: str = ""

    def as_dict(self):
        return dict(concept=self.concept, ply=self.ply, squares=self.squares, detail=self.detail)


# ---------------------------------------------------------------------------- helpers
def material(b: chess.Board, color: chess.Color) -> int:
    return sum(VAL[p.piece_type] for p in b.piece_map().values() if p.color == color and p.piece_type != chess.KING)


def balance(b: chess.Board, us: chess.Color) -> int:
    return material(b, us) - material(b, not us)


def boards_along(board: chess.Board, line: list[str]) -> list[chess.Board]:
    """[board before ply 0, after ply 0, after ply 1, ...] (stops at an illegal move)."""
    out = [board.copy()]
    b = board.copy()
    for u in line:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        b.push(m)
        out.append(b.copy())
    return out


def is_defended(b: chess.Board, sq: int) -> bool:
    p = b.piece_at(sq)
    return bool(p and b.attackers(p.color, sq))


def real_target(b: chess.Board, attacker_sq: int, target_sq: int) -> bool:
    """A target worth attacking: king, undefended unit, or a unit worth more than the attacker."""
    a, t = b.piece_at(attacker_sq), b.piece_at(target_sq)
    if not a or not t or a.color == t.color:
        return False
    if t.piece_type == chess.KING:
        return True
    return (not is_defended(b, target_sq)) or VAL[t.piece_type] > VAL[a.piece_type]


def can_be_taken_safely(b: chess.Board, sq: int) -> bool:
    """The unit on sq (side NOT to move... we ask from the side to move's view) can be captured profitably."""
    p = b.piece_at(sq)
    if not p:
        return False
    att = b.attackers(not p.color, sq)
    if not att:
        return False
    cheapest = min(VAL[b.piece_type_at(s)] for s in att)
    return (not b.attackers(p.color, sq)) or cheapest < VAL[p.piece_type]


def ray_beyond(a: int, s: int) -> list[int]:
    """Squares on the ray from a through s, beyond s, ordered by distance."""
    ray = chess.SquareSet(chess.ray(a, s))
    if not ray:
        return []
    between = chess.SquareSet(chess.between(a, s))
    beyond = [x for x in ray if x not in between and x != a and x != s
              and s in chess.SquareSet(chess.between(a, x))]   # the far side of s only (not behind the attacker)
    return sorted(beyond, key=lambda x: chess.square_distance(x, a))


def first_on_ray(b: chess.Board, a: int, s: int) -> int | None:
    for x in ray_beyond(a, s):
        if b.piece_at(x):
            return x
    return None


def slider_hits(b: chess.Board, sq: int) -> bool:
    p = b.piece_at(sq)
    return bool(p and p.piece_type in SLIDERS)


# ---------------------------------------------------------------------------- tactical detectors
def det_pin(board, line, boards, us):
    """After one of OUR moves, an enemy unit is pinned against the king or a more valuable unit by our slider,
    and the pin matters: the pinned unit is attacked again in the line or cannot recapture."""
    out = []
    for i in range(0, min(len(boards) - 1, 6), 2):
        b = boards[i + 1]
        for s in chess.SquareSet(b.occupied_co[not us]):
            t = b.piece_at(s)
            if t.piece_type == chess.KING:
                continue
            for a in b.attackers(us, s):
                if not slider_hits(b, a):
                    continue
                x = first_on_ray(b, a, s)
                if x is None:
                    continue
                behind = b.piece_at(x)
                if behind and behind.color != us and (behind.piece_type == chess.KING or VAL[behind.piece_type] > VAL[t.piece_type]):
                    # created by this move (not already there before)
                    prev = boards[i]
                    pa = prev.piece_at(a)
                    if pa and pa.color == us and prev.piece_at(s) == t and first_on_ray(prev, a, s) == x:
                        continue
                    if t.piece_type == chess.PAWN and chess.square_file(a) == chess.square_file(s):
                        continue   # a pawn 'pinned' along its own file can still advance: no pin
                    later_caps = [chess.Move.from_uci(u).to_square for u in line[i + 2:i + 8:2]]
                    defended_by_pinned = [c for c in later_caps if c in b.attacks(s)]
                    if s not in later_caps and not defended_by_pinned and x not in later_caps:
                        continue
                    out.append(Evidence("pin", i, [chess.square_name(a), chess.square_name(s), chess.square_name(x)],
                                        f"{NAME[b.piece_type_at(a)]} on {chess.square_name(a)} pins the {NAME[t.piece_type]} on "
                                        f"{chess.square_name(s)} to the {NAME[behind.piece_type]} on {chess.square_name(x)}"))
    return out[:2]


def det_skewer(board, line, boards, us):
    out = []
    for i in range(0, min(len(boards) - 1, 6), 2):
        b = boards[i + 1]
        mv = chess.Move.from_uci(line[i])
        a = mv.to_square
        if not slider_hits(b, a):
            continue
        for s in b.attacks(a):
            t = b.piece_at(s)
            if not t or t.color == us:
                continue
            x = first_on_ray(b, a, s)
            if x is None:
                continue
            behind = b.piece_at(x)
            if behind and behind.color != us and (t.piece_type == chess.KING or VAL[t.piece_type] > VAL[behind.piece_type]) \
                    and behind.piece_type != chess.KING:
                # the rear unit is taken later in the line
                later = [chess.Move.from_uci(u).to_square for u in line[i + 2:i + 5:2]]
                if x in later:
                    out.append(Evidence("skewer", i, [chess.square_name(a), chess.square_name(s), chess.square_name(x)],
                                        f"the {NAME[t.piece_type]} on {chess.square_name(s)} must move and the "
                                        f"{NAME[behind.piece_type]} on {chess.square_name(x)} behind it falls"))
    return out[:1]


def det_fork(board, line, boards, us):
    """Our moved unit attacks >= 2 real targets (pieces or the king); one of them is captured later in the line."""
    out = []
    for i in range(0, min(len(boards) - 1, 8), 2):
        b = boards[i + 1]
        mv = chess.Move.from_uci(line[i])
        a = mv.to_square
        targets = [s for s in b.attacks(a) if real_target(b, a, s) and b.piece_type_at(s) != chess.PAWN]
        if len(targets) < 2:
            continue
        later = [chess.Move.from_uci(u) for u in line[i + 2:i + 6:2]]
        hit = [m.to_square for m in later if m.from_square == a and m.to_square in targets] or \
              [m.to_square for m in later if m.to_square in targets]
        if hit:
            if True:
                out.append(Evidence("fork", i, [chess.square_name(a)] + [chess.square_name(s) for s in targets],
                                    f"the {NAME[b.piece_type_at(a)]} on {chess.square_name(a)} attacks "
                                    + " and ".join(f"the {NAME[b.piece_type_at(s)]} on {chess.square_name(s)}" for s in targets)))
    return out[:1]


def det_discovered(board, line, boards, us):
    out = []
    for i in range(0, min(len(boards) - 1, 6), 2):
        pre, b = boards[i], boards[i + 1]
        mv = chess.Move.from_uci(line[i])
        for s in chess.SquareSet(b.occupied_co[not us]):
            for a in b.attackers(us, s):
                if a == mv.to_square or not slider_hits(b, a):
                    continue
                if mv.from_square in chess.SquareSet(chess.between(a, s)) and a not in pre.attackers(us, s):
                    t = b.piece_at(s)
                    if t.piece_type == chess.KING or real_target(b, a, s):
                        kind = "discovered check" if t.piece_type == chess.KING else "discovered attack"
                        out.append(Evidence("discovered-attack", i, [chess.square_name(mv.from_square), chess.square_name(a), chess.square_name(s)],
                                            f"{kind}: moving off {chess.square_name(mv.from_square)} unmasks the "
                                            f"{NAME[b.piece_type_at(a)]} on {chess.square_name(a)} against the {NAME[t.piece_type]} on {chess.square_name(s)}"))
    return out[:1]


def det_double_check(board, line, boards, us):
    for i in range(0, min(len(boards) - 1, 10), 2):
        b = boards[i + 1]
        if b.is_check() and len(b.checkers()) >= 2:
            return [Evidence("double-check", i, [chess.square_name(s) for s in b.checkers()], "two pieces give check at once")]
    return []


def det_sacrifice(board, line, boards, us):
    """Material drops by >= 2 within our first 3 moves (net, after their recapture), yet the line ends at least level."""
    if len(boards) < 3:
        return []
    b0 = balance(boards[0], us)
    worst, at = 0, None
    for k in range(2, min(len(boards), 7), 2):  # after the opponent's reply
        # an exchange in progress (we take back on the same square next) is not a sacrifice
        if k < len(line) and chess.Move.from_uci(line[k]).to_square == chess.Move.from_uci(line[k - 1]).to_square \
                and boards[k].is_capture(chess.Move.from_uci(line[k])):
            continue
        d = balance(boards[k], us) - b0
        if d < worst:
            worst, at = d, k
    end = balance(boards[-1], us) - b0
    mate = boards[-1].is_checkmate() and boards[-1].turn != us
    gave = False
    for k in range(0, min(len(line) - 1, 6), 2):
        ours, theirs = chess.Move.from_uci(line[k]), chess.Move.from_uci(line[k + 1])
        recap = k + 2 < len(line) and chess.Move.from_uci(line[k + 2]).to_square == theirs.to_square
        if theirs.to_square == ours.to_square and boards[k + 1].is_capture(theirs) and not recap:
            took = VAL.get(boards[k].piece_type_at(ours.to_square), 0) if boards[k].is_capture(ours) and boards[k].piece_at(ours.to_square) else 0
            lost = VAL[boards[k + 1].piece_type_at(theirs.to_square)]
            if lost - took >= 2:
                gave = True
    if worst <= -2 and gave and (end >= 0 or mate):
        return [Evidence("sacrifice", at - 2 if at else 0, [], f"gives up {-worst} points of material first, "
                         + ("then mates" if mate else f"and ends {end:+d}"))]
    return []


def det_mate(board, line, boards, us):
    end = boards[-1]
    if end.is_checkmate() and end.turn != us:
        n = (len(boards) - 1 + 1) // 2
        k = end.king(end.turn)
        pattern = []
        rank = chess.square_rank(k)
        if rank in (0, 7):
            nxt = [s for s in chess.SquareSet(chess.BB_KING_ATTACKS[k]) if chess.square_rank(s) != rank]
            own_block = nxt if nxt and all(end.piece_at(s) and end.color_at(s) == end.turn for s in nxt) else []
            chk = list(end.checkers())
            if chk and all(end.piece_type_at(c) in (chess.ROOK, chess.QUEEN) and chess.square_rank(c) == rank for c in chk) \
                    and own_block:
                pattern.append("back-rank")
        chk = list(end.checkers())
        if chk and end.piece_type_at(chk[0]) == chess.KNIGHT and all(
                end.piece_at(s) and end.color_at(s) == end.turn for s in chess.SquareSet(chess.BB_KING_ATTACKS[k])):
            pattern.append("smothered")
        return [Evidence("mating-attack", len(boards) - 2, [chess.square_name(k)],
                         f"forced mate in {n}" + (f" ({', '.join(pattern)} mate)" if pattern else ""))]
    return []


def det_back_rank(board, line, boards, us):
    m = det_mate(board, line, boards, us)
    if m and "back-rank" in m[0].detail:
        return [Evidence("back-rank", m[0].ply, m[0].squares, "mate on the back rank; the king is shut in by its own units")]
    return []


def det_promotion(board, line, boards, us):
    for i in range(0, len(boards) - 1, 2):
        mv = chess.Move.from_uci(line[i])
        if mv.promotion:
            return [Evidence("promotion-tactic", i, [chess.square_name(mv.to_square)],
                             f"the pawn promotes on {chess.square_name(mv.to_square)}")]
    return []


def det_hanging(board, line, boards, us):
    """Our first move captures an enemy unit that was undefended, and the material gain survives the settled line."""
    if not line:
        return []
    mv = chess.Move.from_uci(line[0])
    if not board.is_capture(mv) or not board.piece_at(mv.to_square):
        return []
    victim = board.piece_at(mv.to_square)
    attacker = board.piece_at(mv.from_square)
    free = not board.attackers(not us, mv.to_square)
    gain = balance(boards[-1], us) - balance(boards[0], us)
    if free and gain >= 1:
        return [Evidence("hanging-piece", 0, [chess.square_name(mv.to_square)],
                         f"the {NAME[victim.piece_type]} on {chess.square_name(mv.to_square)} was "
                         + "undefended")]
    return []


def det_trapped(board, line, boards, us):
    """An enemy piece (not pawn/king) that has no safe square is captured later in the line."""
    out = []
    for i in range(0, min(len(boards) - 1, 6), 2):
        b = boards[i + 1]
        if b.is_check():
            continue
        for s in chess.SquareSet(b.occupied_co[not us]):
            p = b.piece_at(s)
            if p.piece_type in (chess.PAWN, chess.KING) or not can_be_taken_safely(b, s):
                continue
            escapes = [m for m in b.legal_moves if m.from_square == s]
            safe = False
            for m in escapes:
                if b.is_capture(m) and VAL[b.piece_type_at(m.to_square) or 1] >= VAL[p.piece_type]:
                    safe = True
                    break
                bb = b.copy()
                bb.push(m)
                if not can_be_taken_safely(bb, m.to_square):
                    safe = True
                    break
            later = [chess.Move.from_uci(u).to_square for u in line[i + 2:i + 6:2]]
            if not safe and (s in later or any(chess.Move.from_uci(u).from_square == s for u in line[i + 1:i + 2])):
                out.append(Evidence("trapped-piece", i, [chess.square_name(s)],
                                    f"the {NAME[p.piece_type]} on {chess.square_name(s)} has no safe square"))
    return out[:1]


def det_deflection(board, line, boards, us):
    """Our forcing move (capture/check) makes an enemy unit leave a square from which it guarded something that
    we then take or use (mate square, capture) on our next move."""
    out = []
    for i in range(0, min(len(boards) - 3, 6), 2):
        pre, b1, b2 = boards[i], boards[i + 1], boards[i + 2]
        ours = chess.Move.from_uci(line[i])
        theirs = chess.Move.from_uci(line[i + 1])
        nxt = chess.Move.from_uci(line[i + 2]) if len(line) > i + 2 else None
        if not nxt or not (pre.is_capture(ours) or b1.is_check() or pre.gives_check(ours)):
            continue
        d = theirs.from_square
        if b1.piece_type_at(d) in (None, chess.KING):
            continue
        # the square our next move uses was guarded by the defender before it moved, and not after
        if not (b2.is_capture(nxt) or b2.gives_check(nxt)):
            continue
        tgt = nxt.to_square
        guarded_before = d in b1.attackers(not us, tgt)
        guarded_after = theirs.to_square in b2.attackers(not us, tgt) and b2.attackers(not us, tgt)
        if guarded_before and not guarded_after and theirs.to_square != tgt:
            out.append(Evidence("deflection", i, [chess.square_name(d), chess.square_name(tgt)],
                                f"the {NAME[b1.piece_type_at(d)]} on {chess.square_name(d)} is pulled away from "
                                f"guarding {chess.square_name(tgt)}"))
    return out[:1]


def det_decoy(board, line, boards, us):
    """Our sacrifice is captured on square X; our next move attacks the capturing unit on X decisively
    (check on a king lured to X, fork including X, or mate)."""
    out = []
    for i in range(0, min(len(boards) - 3, 6), 2):
        ours, theirs = chess.Move.from_uci(line[i]), chess.Move.from_uci(line[i + 1])
        if theirs.to_square != ours.to_square or not boards[i + 1].is_capture(theirs):
            continue
        b2 = boards[i + 2]
        x = theirs.to_square
        lured = b2.piece_at(x)
        if not lured or lured.piece_type not in (chess.KING, chess.QUEEN, chess.ROOK):
            continue
        if len(boards) > i + 3:
            b3 = boards[i + 3]
            nxt = chess.Move.from_uci(line[i + 2])
            if x in b3.attacks(nxt.to_square) or (lured.piece_type == chess.KING and b3.is_check()):
                out.append(Evidence("decoy", i, [chess.square_name(x)],
                                    f"the {NAME[lured.piece_type]} is lured to {chess.square_name(x)}, where it is hit by "
                                    f"{boards[i + 2].san(nxt)}"))
    return out[:1]


def det_remove_defender(board, line, boards, us):
    """Our capture removes the unit that defended the square our next move exploits."""
    out = []
    for i in range(0, min(len(boards) - 3, 6), 2):
        pre = boards[i]
        ours = chess.Move.from_uci(line[i])
        if not pre.is_capture(ours) or pre.piece_type_at(ours.to_square) in (None, chess.PAWN):
            continue
        nxt = chess.Move.from_uci(line[i + 2]) if len(line) > i + 2 else None
        if not nxt or nxt.to_square == ours.to_square:
            continue
        victim_sq = ours.to_square
        b2 = boards[i + 2]
        if not (b2.is_capture(nxt) or b2.gives_check(nxt)):
            continue
        if victim_sq in pre.attackers(not us, nxt.to_square) and len(pre.attackers(not us, nxt.to_square)) == 1:
            out.append(Evidence("removing-the-defender", i, [chess.square_name(victim_sq), chess.square_name(nxt.to_square)],
                                f"capturing on {chess.square_name(victim_sq)} removes the only guard of {chess.square_name(nxt.to_square)}"))
    return out[:1]


def det_overloading(board, line, boards, us):
    """Before our move, one enemy unit is the only defender of two attacked units/squares."""
    b = board
    duty = {}
    for s in chess.SquareSet(b.occupied_co[not us]):
        if b.piece_type_at(s) == chess.KING or not b.attackers(us, s):
            continue
        defs = list(b.attackers(not us, s))
        if len(defs) == 1:
            duty.setdefault(defs[0], []).append(s)
    for d, tasks in duty.items():
        if len(tasks) >= 2 and b.piece_type_at(d) != chess.KING:
            later = [chess.Move.from_uci(u).to_square for u in line[:6:2]]
            if any(t in later for t in tasks):
                return [Evidence("overloading", 0, [chess.square_name(d)] + [chess.square_name(t) for t in tasks],
                                 f"the {NAME[b.piece_type_at(d)]} on {chess.square_name(d)} alone guards "
                                 + " and ".join(chess.square_name(t) for t in tasks))]
    return []


def det_clearance(board, line, boards, us):
    """Our first move vacates a square/line that our next move uses (not a capture-recapture)."""
    if len(line) < 3:
        return []
    m0, m2 = chess.Move.from_uci(line[0]), chess.Move.from_uci(line[2])
    pre2 = boards[2]
    if board.is_capture(m0) or not (pre2.is_capture(m2) or pre2.gives_check(m2)):
        return []
    if m2.to_square == m0.from_square or (m0.from_square in chess.SquareSet(chess.between(m2.from_square, m2.to_square))):
        if m2.from_square != m0.to_square and board.piece_at(m2.from_square) is not None:
            return [Evidence("clearance", 0, [chess.square_name(m0.from_square)],
                             f"{board.san(m0)} clears {chess.square_name(m0.from_square)} for {pre2.san(m2)}")]
    return []


def det_zwischenzug(board, line, boards, us):
    """The opponent just captured (in the root position history) or a recapture is available, but our first move is
    a check/threat elsewhere, and we recapture later in the line."""
    if not line or not board.move_stack:
        return []
    last = board.peek()
    pb = board.copy()
    pb.pop()
    if not pb.is_capture(last):
        return []
    recap = [m for m in board.legal_moves if m.to_square == last.to_square]
    m0 = chess.Move.from_uci(line[0])
    if not recap or m0.to_square == last.to_square:
        return []
    later = [chess.Move.from_uci(u).to_square for u in line[2:6:2]]
    if last.to_square in later and (board.gives_check(m0) or board.is_capture(m0)):
        return [Evidence("zwischenzug", 0, [chess.square_name(last.to_square)],
                         f"{board.san(m0)} first, the recapture on {chess.square_name(last.to_square)} comes later")]
    return []


def det_quiet(board, line, boards, us, gap_cp: int | None = None):
    if not line or board.is_check():
        return []   # a move out of check is forced, not a quiet move
    m0 = chess.Move.from_uci(line[0])
    if board.is_capture(m0) or board.gives_check(m0) or m0.promotion:
        return []
    b1 = boards[1]
    if any(b1.piece_at(t) and b1.color_at(t) != us and b1.piece_type_at(t) != chess.PAWN for t in b1.attacks(m0.to_square)):
        return []   # a direct threat, not a quiet move
    gain = balance(boards[-1], us) - balance(boards[0], us)
    mate = boards[-1].is_checkmate() and boards[-1].turn != us
    if gain >= 2 or mate:
        return [Evidence("quiet-move", 0, [chess.square_name(m0.to_square)],
                         f"{board.san(m0)} is neither a check nor a capture, but it creates a threat that cannot be met")]
    return []


def det_defensive(board, line, boards, us, eval_cp: int | None = None, gap_cp: int | None = None):
    if eval_cp is None or gap_cp is None:
        return []
    m0 = chess.Move.from_uci(line[0]) if line else None
    if m0 is None or board.is_capture(m0) or board.gives_check(m0):
        return []
    if abs(eval_cp) <= 150 and gap_cp >= 150:
        return [Evidence("defensive-resources", 0, [], "the only move that keeps the balance; the others lose")]
    return []


def det_perpetual(board, line, boards, us, eval_cp: int | None = None):
    if eval_cp is None or abs(eval_cp) > 30 or len(line) < 6:
        return []
    ours = [boards[k + 1].is_check() for k in range(0, len(boards) - 1, 2)]
    if len(ours) >= 3 and all(ours[:3]):
        return [Evidence("perpetual-check", 0, [], "checks that cannot be escaped: a draw by repetition")]
    return []


DETECTOR_ERRORS: list[str] = []   # inspected by tests and the benchmark scripts

# det_remove_defender and det_clearance are kept for research but not used in output: the audit found
# removing-the-defender 0/15 correct on the test set and clearance firing on plain recaptures.
EXPERIMENTAL = [det_remove_defender, det_clearance]
TACTICAL = [det_mate, det_back_rank, det_double_check, det_discovered, det_fork, det_pin, det_skewer, det_trapped,
            det_deflection, det_decoy, det_overloading, det_zwischenzug,
            det_promotion, det_sacrifice, det_hanging, det_quiet]


def detect_tactics(board: chess.Board, line: list[str], eval_cp: int | None = None, gap_cp: int | None = None) -> list[Evidence]:
    us = board.turn
    boards = boards_along(board, line)
    out: list[Evidence] = []
    for f in TACTICAL:
        try:
            out += f(board, line, boards, us)
        except Exception as e:  # noqa: BLE001 - a detector bug must not kill the pipeline, but it is recorded
            DETECTOR_ERRORS.append(f"{f.__name__}: {type(e).__name__}: {e}")
            continue
    out += det_defensive(board, line, boards, us, eval_cp, gap_cp)
    out += det_perpetual(board, line, boards, us, eval_cp)
    seen, uniq = set(), []
    for e in out:
        if e.concept not in seen:
            uniq.append(e)
            seen.add(e.concept)
    return uniq


# ---------------------------------------------------------------------------- positional / structural detectors
def pawn_facts(b: chess.Board, color: chess.Color) -> dict:
    files = {}
    for sq in b.pieces(chess.PAWN, color):
        files.setdefault(chess.square_file(sq), []).append(sq)
    fs = sorted(files)
    isolated = [sq for f in fs for sq in files[f] if f - 1 not in files and f + 1 not in files]
    doubled = [chess.FILE_NAMES[f] for f in fs if len(files[f]) > 1]
    passed = []
    for sq in b.pieces(chess.PAWN, color):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        ahead = [s for s in b.pieces(chess.PAWN, not color) if abs(chess.square_file(s) - f) <= 1
                 and (chess.square_rank(s) > r if color else chess.square_rank(s) < r)]
        if not ahead:
            passed.append(sq)
    islands = sum(1 for i, f in enumerate(fs) if i == 0 or fs[i - 1] != f - 1)
    return dict(isolated=isolated, doubled=doubled, passed=passed, islands=islands)


def structure(b: chess.Board) -> dict:
    """Named structure detection (Carlsbad, IQP) + per-side pawn facts."""
    w, bl = pawn_facts(b, chess.WHITE), pawn_facts(b, chess.BLACK)
    wp = {chess.square_name(s) for s in b.pieces(chess.PAWN, chess.WHITE)}
    bp = {chess.square_name(s) for s in b.pieces(chess.PAWN, chess.BLACK)}
    names = []
    if "d4" in wp and not any(s.startswith("c") for s in wp) and "d5" in bp and ("c6" in bp or "c7" in bp) \
            and not any(s.startswith("e") for s in bp):
        names.append("carlsbad")
    for col, pf in ((chess.WHITE, w), (chess.BLACK, bl)):
        if any(chess.square_file(s) == 3 for s in pf["isolated"]):
            names.append(f"iqp-{'white' if col else 'black'}")
    return dict(white=w, black=bl, named=names)


def det_pawn_lever(board: chess.Board, mv: chess.Move) -> Evidence | None:
    if board.piece_type_at(mv.from_square) != chess.PAWN or board.is_capture(mv):
        return None
    b = board.copy()
    b.push(mv)
    tg = [s for s in b.attacks(mv.to_square) if b.piece_type_at(s) == chess.PAWN and b.color_at(s) != board.turn]
    if tg:
        return Evidence("pawn-break", 0, [chess.square_name(mv.to_square), chess.square_name(tg[0])],
                        f"{board.san(mv)} attacks the pawn on {chess.square_name(tg[0])}")
    return None
