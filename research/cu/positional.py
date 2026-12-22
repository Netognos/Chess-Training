"""Long-term (positional) ideas of a move, grounded in the engine's own judgement.

How it works
------------
1. Stockfish's `eval` command prints an NNUE-derived value for every piece: how much the network thinks that piece
   is worth where it stands. We read it before and after a move (and after the short forced follow-up).
2. Pieces are tracked through the moves, so we know how each piece's worth changed.
3. The biggest changes are explained with board facts that a player can check: safe squares of a piece (restricted,
   trapped, freed), a strong piece traded for a weak one, pawn-structure changes (passed / weak pawns, majorities,
   space), king shelter, and pawn races (who queens first).
4. Only changes the network also sees (value change above a threshold) become words, so the idea named is the one
   that matters, not a geometric accident.

Public: ideas(fen, uci, line=None) -> list of dict(kind, text, weight, squares).
        race(fen) -> str | None   (a pawn race summary for endgames)
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
from functools import lru_cache

import chess

PN = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
      chess.KING: "king"}
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
SIDE = {chess.WHITE: "White", chess.BLACK: "Black"}


class _Eval:
    """One persistent Stockfish process for `eval` (fast, no search)."""
    _lock = threading.Lock()
    _proc = None

    @classmethod
    def piece_values(cls, fen: str) -> dict[int, float]:
        with cls._lock:
            if cls._proc is None or cls._proc.poll() is not None:
                path = os.environ.get("STOCKFISH", "/home/claude/engines/sf17/src/stockfish")
                cls._proc = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
                cls._proc.stdin.write("uci\n")
                cls._proc.stdin.flush()
                while "uciok" not in cls._proc.stdout.readline():
                    pass
            p = cls._proc
            p.stdin.write(f"position fen {fen}\neval\nisready\n")
            p.stdin.flush()
            lines = []
            while True:
                ln = p.stdout.readline()
                if not ln or "readyok" in ln:
                    break
                lines.append(ln.rstrip("\n"))
        return _parse(lines)


def _parse(lines: list[str]) -> dict[int, float]:
    """The 'NNUE derived piece values' board: 8 ranks, each a piece row and a value row (from White's view)."""
    try:
        i0 = next(i for i, l in enumerate(lines) if "NNUE derived piece values" in l)
    except StopIteration:
        return {}
    rows = [l for l in lines[i0 + 1:i0 + 1 + 26] if l.startswith("|")]
    out = {}
    for r in range(8):
        if 2 * r + 1 >= len(rows):
            break
        vals = rows[2 * r + 1].strip("|").split("|")
        for f, v in enumerate(vals):
            v = v.strip()
            if v and re.match(r"^[+-]?\d", v):
                out[chess.square(f, 7 - r)] = float(v)
    return out


@lru_cache(maxsize=4096)
def piece_values(fen: str) -> tuple:
    """((square, value), ...) with value from the piece owner's point of view (positive = worth more)."""
    b = chess.Board(fen)
    raw = _Eval.piece_values(fen)
    res = []
    for sq, v in raw.items():
        pc = b.piece_at(sq)
        if pc is None or pc.piece_type == chess.KING:
            continue
        res.append((sq, v if pc.color == chess.WHITE else -v))
    return tuple(res)


def safe_squares(b: chess.Board, sq: int) -> list[int]:
    """Squares the piece on sq can go to without being lost for nothing (simple exchange count on the target)."""
    pc = b.piece_at(sq)
    if pc is None:
        return []
    out = []
    bb = b.copy(stack=False)
    bb.turn = pc.color
    for m in bb.pseudo_legal_moves:
        if m.from_square != sq or not bb.is_legal(m):
            continue
        t = m.to_square
        x = bb.copy(stack=False)
        x.push(m)
        att = x.attackers(not pc.color, t)
        if not att:
            out.append(t)
            continue
        low = min(VAL[x.piece_type_at(a)] or 100 for a in att)
        cap = VAL.get(bb.piece_type_at(t), 0) if bb.piece_at(t) else 0
        defended = bool(x.attackers(pc.color, t))
        if low >= VAL[pc.piece_type] and defended or cap >= VAL[pc.piece_type]:
            out.append(t)
    return out


def _track(fen: str, moves: list[str]) -> tuple[chess.Board, dict[int, int]]:
    """Play moves; return final board and a map start-square -> final square (missing = captured)."""
    b = chess.Board(fen)
    where = {sq: sq for sq in b.piece_map()}
    for u in moves:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        inv = {v: k for k, v in where.items()}
        if m.to_square in inv:
            where.pop(inv[m.to_square], None)           # captured
        if b.is_en_passant(m):
            ep = m.to_square + (-8 if b.turn == chess.WHITE else 8)
            if ep in inv:
                where.pop(inv[ep], None)
        if b.is_castling(m):
            rk_from, rk_to = {chess.G1: (chess.H1, chess.F1), chess.C1: (chess.A1, chess.D1),
                              chess.G8: (chess.H8, chess.F8), chess.C8: (chess.A8, chess.D8)}[m.to_square]
            if rk_from in inv:
                where[inv[rk_from]] = rk_to
        if m.from_square in inv:
            where[inv[m.from_square]] = m.to_square
        b.push(m)
    return b, where


def _quiet_end(fen: str, line: list[str], first: str, maxp: int = 6) -> list[str]:
    """The move plus the line until the first quiet moment (no capture, check or promotion pending)."""
    seq = [first] + list(line or [])
    b = chess.Board(fen)
    out = []
    for k, u in enumerate(seq[:maxp]):
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        out.append(u)
        b.push(m)
        nxt = chess.Move.from_uci(seq[k + 1]) if k + 1 < len(seq) else None
        if k >= 1 and not b.is_check() and not (nxt and nxt in b.legal_moves and (b.is_capture(nxt) or nxt.promotion)):
            break
    return out


def _pawn_facts(b: chess.Board, c: chess.Color) -> dict:
    from . import structures as STR
    w = STR.weak_pawns(b, c)
    pas = [p["square"] if isinstance(p, dict) else p for p in STR.passed_pawns(b, c)]
    space = sum(1 for sq in chess.SQUARES if (chess.square_rank(sq) >= 4 if c else chess.square_rank(sq) <= 3)
                and any(b.piece_type_at(a) == chess.PAWN for a in b.attackers(c, sq)))
    return dict(weak={k: set(v if isinstance(v, (list, set, tuple)) else []) for k, v in (w or {}).items()},
                passed=set(pas), space=space)


def _passed(b: chess.Board, sq: int) -> bool:
    c = b.color_at(sq)
    f, r = chess.square_file(sq), chess.square_rank(sq)
    for p in b.pieces(chess.PAWN, not c):
        if abs(chess.square_file(p) - f) <= 1 and (chess.square_rank(p) > r if c == chess.WHITE else chess.square_rank(p) < r):
            return False
    return True


def _isolated(b: chess.Board, sq: int) -> bool:
    c, f = b.color_at(sq), chess.square_file(sq)
    return not any(abs(chess.square_file(p) - f) == 1 for p in b.pieces(chess.PAWN, c))


def _explain(b0, b1, s0, s1, dv, us) -> dict | None:
    """A checkable reason for a piece's change of worth (s0 before, s1 after; dv from its owner's view)."""
    pc = b0.piece_at(s0)
    own = pc.color == us
    nm = f"{PN[pc.piece_type]} on {chess.square_name(s1)}"
    owner = "its" if own else "the enemy"
    if pc.piece_type == chess.PAWN:
        p0, p1 = _passed(b0, s0), _passed(b1, s1)
        if p1 and not p0 and dv > 0:
            return dict(kind="passed" if own else "gives_passed",
                        text=(f"it makes the pawn on {chess.square_name(s1)} a passed pawn" if own else
                              f"it lets the pawn on {chess.square_name(s1)} become passed"))
        if p0 and not p1 and dv < 0:
            return dict(kind="stops_passed", text=f"{SIDE[pc.color]}'s pawn on {chess.square_name(s1)} is no longer passed")
        if _isolated(b1, s1) and not _isolated(b0, s0) and dv < 0:
            return dict(kind="weakness" if not own else "own_weakness",
                        text=f"{SIDE[pc.color]}'s pawn on {chess.square_name(s1)} becomes isolated")
        att1 = b1.is_attacked_by(not pc.color, s1) and not b1.is_attacked_by(pc.color, s1)
        att0 = b0.is_attacked_by(not pc.color, s0) and not b0.is_attacked_by(pc.color, s0)
        if att1 and not att0 and dv < 0:
            return dict(kind="loose_pawn", text=f"{SIDE[pc.color]}'s pawn on {chess.square_name(s1)} is left undefended and attacked")
        return None
    pin0, pin1 = b0.is_pinned(pc.color, s0), b1.is_pinned(pc.color, s1)
    if pin1 and not pin0 and dv < 0:
        return dict(kind="pin", text=(f"the {nm} gets pinned" if own else f"it pins the {nm}"))
    if pin0 and not pin1 and dv > 0:
        return dict(kind="unpin", text=f"the {nm} is no longer pinned")
    n0, n1 = len(safe_squares(b0, s0)), len(safe_squares(b1, s1))
    if dv < 0 and n1 < n0 and n1 <= max(1, n0 - 2) and n1 <= 3:
        if n1 == 0 and b1.is_attacked_by(not pc.color, s1):
            return dict(kind="trap" if not own else "own_trap",
                        text=(f"it leaves the {nm} with no safe square" if not own else f"the {nm} has no safe square"))
        return dict(kind="restrict" if not own else "self_restrict",
                    text=(f"it restricts the {nm} (only {n1} safe square{'s' if n1 != 1 else ''} left, from {n0})" if not own
                          else f"the {nm} becomes passive (only {n1} safe square{'s' if n1 != 1 else ''})"))
    if dv > 0 and n1 >= n0 + 3 and n0 <= 3:
        return dict(kind="activate" if own else "frees",
                    text=(f"it activates its {nm} ({n1} safe squares, from {n0})" if own else
                          f"it frees the enemy {nm} ({n1} safe squares, from {n0})"))
    return None


def _trap_next(b1: chess.Board, us: chess.Color) -> str | None:
    """After the move (opponent to move): is there an enemy piece that one more move of ours would trap?"""
    x = b1.copy(stack=False)
    if x.turn == us:
        return None
    x.push(chess.Move.null())
    if x.is_check():
        return None
    for sq, pc in x.piece_map().items():
        home = {chess.WHITE: (chess.A1, chess.H1, chess.C1, chess.F1, chess.B1, chess.G1, chess.D1),
                chess.BLACK: (chess.A8, chess.H8, chess.C8, chess.F8, chess.B8, chess.G8, chess.D8)}[pc.color]
        if pc.color == us or pc.piece_type in (chess.PAWN, chess.KING) or sq in home or \
                not (1 <= len(safe_squares(x, sq)) <= 2):
            continue
        for m in x.legal_moves:
            if x.is_capture(m) or x.gives_check(m):
                continue
            y = x.copy(stack=False)
            y.push(m)
            if y.piece_at(sq) is None or not y.is_attacked_by(us, sq):
                continue
            if not safe_squares(y, sq):
                low = min(VAL[y.piece_type_at(a)] or 100 for a in y.attackers(us, sq))
                if low < VAL[pc.piece_type] or not y.attackers(not us, sq):
                    return f"{x.san(m)} next would trap the {PN[pc.piece_type]} on {chess.square_name(sq)}"
    return None


def ideas(fen: str, uci: str, line: list[str] | None = None, min_w: float = 0.6, want: str | None = None,
          later: bool = True, compare: list[str] | None = None) -> list[dict]:
    """Ideas of the move `uci` in position `fen` (line = the engine's continuation after the move, optional).
    Two horizons: right after the move and its forced replies, and a few moves into the line (where the plan leads).
    Each idea is a change the network sees (worth >= min_w) with a reason that can be checked on the board."""
    a = _ideas_at(fen, uci, _quiet_end(fen, line or [], uci), min_w)
    if line and not any(x["kind"] in ("restrict", "trap") for x in a):
        a += [x for x in _ideas_at(fen, uci, [uci], min_w) if x["kind"] in ("restrict", "trap")]
    if compare:                                    # only what the other move does not give as well
        other = {x["text"] for x in _ideas_at(fen, compare[0], _quiet_end(fen, compare[1:], compare[0]), min_w)}
        try:
            bo = chess.Board(fen); bo.push(chess.Move.from_uci(compare[0]))
            other |= {"afterwards " + t for _, _, t in profile_items(bo.fen())}
            other |= {"afterwards " + t for _, _, t in profile_items(fen)}
        except Exception:    # noqa: BLE001
            pass
        key_ = lambda t: re.sub(r" \([^)]*\)", "", t)        # the same feature, whatever the detail in brackets
        ko_ = {key_(t) for t in other}
        a = [x for x in a if x["text"] not in other and key_(x["text"]) not in ko_]
    full = [uci] + list(line or [])
    if later and len(full) >= 4:
        n = min(len(full), 7)
        n -= 0 if n % 2 else 1                     # end after our own move: the plan's position, not a half-trade
        bq = chess.Board(fen)
        ok = []
        for u in full[:n]:
            m = chess.Move.from_uci(u)
            if m not in bq.legal_moves:
                break
            ok.append(u)
            bq.push(m)
        if len(ok) >= 3:
            for x in _ideas_at(fen, uci, ok, min_w + 0.3):
                if x["kind"].startswith("feature_"):
                    continue                       # a feature far down the line is not the move's own effect
                if all(x["kind"] != y["kind"] for y in a):
                    a.append(dict(x, weight=x["weight"] * 0.8, later=True))
    if want == "good":
        a = [x for x in a if x.get("good")]
    elif want == "bad":
        a = [x for x in a if not x.get("good")]
    a = [x for x in a if _confirmed(x, fen, uci, line or [])]
    a.sort(key=lambda x: -x["weight"])
    return a[:3]


def _confirmed(x: dict, fen: str, uci: str, line: list) -> bool:
    """Is the idea used in the engine's line (the attacked piece is taken or has to move, the file is entered, the
    pawn runs)? A true fact the line never uses is not the point of the move."""
    from .consequence import used_in_line
    k = x["kind"]
    b = chess.Board(fen)
    b.push(chess.Move.from_uci(uci))
    if k in ("tie_down", "activate", "frees") or "is much better than" in x["text"]:
        return False
    if k in ("pressure", "restrict", "trap", "self_restrict", "own_trap", "loose_pawn", "pin"):
        return bool(x.get("squares")) and used_in_line(x["squares"][0], line, b, 6)
    if k == "file":
        f = chess.square_file(x["squares"][0])
        return any(chess.square_file(chess.Move.from_uci(u).to_square) == f for u in line[:6])
    if k.startswith("feature_"):
        m = re.search(r"passed pawn on ([a-h][1-8])", x["text"])
        return bool(m) and any(u[:2] == m.group(1) for u in line[:8])
    return True


def _ideas_at(fen: str, uci: str, seq: list[str], min_w: float) -> list[dict]:
    b0 = chess.Board(fen)
    us = b0.turn
    mv = chess.Move.from_uci(uci)
    if mv not in b0.legal_moves or not seq:
        return []
    b1, where = _track(fen, seq)
    v0 = dict(piece_values(fen))
    v1 = dict(piece_values(b1.fen()))
    movers = []
    for s0, val0 in v0.items():
        s1 = where.get(s0)
        if s1 is None or b1.piece_at(s1) is None or b1.piece_at(s1).piece_type != b0.piece_type_at(s0):
            continue
        movers.append((v1.get(s1, val0) - val0, s0, s1))
    movers.sort(key=lambda t: -abs(t[0]))
    out, kinds = [], set()
    bm, wm = _track(fen, [uci])                   # right after the move: the claim must already hold there
    for dv, s0, s1 in movers:
        if abs(dv) < min_w:
            break
        e = _explain(b0, b1, s0, s1, dv, us)
        if e:
            sm = wm.get(s0)
            em = _explain(b0, bm, s0, sm, dv, us) if sm is not None and bm.piece_at(sm) else None
            if not em or em["kind"] != e["kind"]:
                e = None
            elif e["kind"] in ("restrict", "trap"):
                lost = set(safe_squares(b0, s0)) - set(safe_squares(bm, sm))
                if not any(t in bm.attacks(mv.to_square) for t in lost) and not bm.is_pinned(bm.color_at(sm), sm):
                    e = None                   # the move itself must take the squares away
            if e:
                e = em
        if e and e["kind"] not in kinds:
            kinds.add(e["kind"])
            own_ = b0.color_at(s0) == us
            out.append(dict(e, weight=abs(dv), squares=[s1], good=(own_ and dv > 0) or (not own_ and dv < 0)))
    # several enemy pieces lose worth at once, two or more of them pinned or attacked: they are tied down
    them = not us
    tied = [(dv, s1) for dv, s0, s1 in movers if dv <= -min_w and b0.color_at(s0) == them
            and b0.piece_type_at(s0) != chess.PAWN and (b1.is_pinned(them, s1) or b1.is_attacked_by(us, s1))]
    drop = -sum(dv for dv, s0, s1 in movers if dv < 0 and b0.color_at(s0) == them)
    if len(tied) >= 2 and drop >= 3 and "pin" not in kinds:
        nm = ", ".join(f"{PN[b1.piece_type_at(s)]} on {chess.square_name(s)}" for _, s in tied[:3])
        out.append(dict(kind="tie_down", text=f"it ties the enemy pieces down ({nm})", weight=drop / 2, squares=[],
                        good=True))
    # trades: worth of the pieces that left the board (before the exchange)
    gone_us = [s for s in v0 if b0.color_at(s) == us and s not in where and b0.piece_type_at(s) != chess.PAWN]
    gone_th = [s for s in v0 if b0.color_at(s) == them and s not in where and b0.piece_type_at(s) != chess.PAWN]
    for a in (gone_us if b0.is_capture(mv) else []):   # a trade the move itself starts
        t = next((t for t in gone_th if VAL[b0.piece_type_at(t)] == VAL[b0.piece_type_at(a)]), None)
        if t is None:
            continue
        da = v0[a] - v0[t]
        if da >= min_w:
            out.append(dict(kind="bad_trade", weight=da, squares=[a, t], good=False,
                            text=f"it gives up the stronger {PN[b0.piece_type_at(a)]} on {chess.square_name(a)} for the "
                                 f"weaker {PN[b0.piece_type_at(t)]} on {chess.square_name(t)}"))
        elif da <= -min_w:
            out.append(dict(kind="good_trade", weight=-da, squares=[a, t], good=True,
                            text=f"it trades off the strong enemy {PN[b0.piece_type_at(t)]} on {chess.square_name(t)}"))
    try:                                          # a new long-term feature the move (and its forced replies) creates
        before_ = {t for _, _, t in profile_items(fen)}
        bf_ = chess.Board(fen); bf_.push(mv)          # the move itself, plus a recapture on the same square
        if len(seq) > 1 and bf_.is_legal(chess.Move.from_uci(seq[1])) and chess.Move.from_uci(seq[1]).to_square == mv.to_square:
            bf_.push(chess.Move.from_uci(seq[1]))
        to_n_ = chess.square_name(mv.to_square)
        for w_, gf_, t_ in profile_items(bf_.fen()):
            if "is much better than" in t_:
                continue                           # a piece comparison is a reason only for the piece that moved
            if t_ not in before_ and w_ >= 1.2:
                out.append(dict(kind="feature_" + t_.split(" ")[1], weight=w_ * (0.45 if "is much better than" in t_ else 0.7),
                                squares=[], good=(gf_ == us),
                                text=f"afterwards {t_[0].lower() + t_[1:] if t_.startswith(('White', 'Black')) is False else t_}"))
                break
    except Exception:    # noqa: BLE001
        pass
    try:                                          # new pressure: an enemy pawn or piece now attacked more than defended
        bp_ = chess.Board(fen); bp_.push(mv)
        lone_ = b0.is_capture(mv) and bp_.is_attacked_by(them, mv.to_square)
        for t_ in ([] if lone_ else bp_.attacks(mv.to_square)):     # a capture that is just taken back attacks nothing
            pc_ = bp_.piece_at(t_)
            if pc_ is None or pc_.color == us or pc_.piece_type == chess.KING:
                continue
            na1, nd1 = len(bp_.attackers(us, t_)), len(bp_.attackers(them, t_))
            na0, nd0 = len(b0.attackers(us, t_)), len(b0.attackers(them, t_))
            from .tactic_words import see_square as _ss
            if na1 > nd1 and not na0 > nd0 and _ss(bp_, t_, us) > 0:     # it can really be won
                out.append(dict(kind="pressure", good=True, weight=0.9 + VAL[pc_.piece_type] * 0.1, squares=[t_],
                                text=f"it attacks the {PN[pc_.piece_type]} on {chess.square_name(t_)} "
                                     f"{'once' if na1 == 1 else 'twice' if na1 == 2 else f'{na1} times'} "
                                     f"(defended {nd1} time{'s' if nd1 != 1 else ''})"))
                break
    except Exception:    # noqa: BLE001
        pass
    try:                                          # a rook that takes or contests an open file
        if b0.piece_type_at(mv.from_square) == chess.ROOK and chess.square_file(mv.from_square) != chess.square_file(mv.to_square):
            f_ = chess.square_file(mv.to_square)
            if not any(chess.square_file(p) == f_ for p in b0.pieces(chess.PAWN, True) | b0.pieces(chess.PAWN, False)):
                bf1_ = chess.Board(fen); bf1_.push(mv)
                enemy_ = [r for r in bf1_.pieces(chess.ROOK, them) | bf1_.pieces(chess.QUEEN, them) if chess.square_file(r) == f_]
                out.append(dict(kind="file", good=True, weight=1.1 if enemy_ else 0.9, squares=[mv.to_square],
                                text=(f"it contests the open {chess.FILE_NAMES[f_]}-file" if enemy_ else
                                      f"it takes the open {chess.FILE_NAMES[f_]}-file")))
    except Exception:    # noqa: BLE001
        pass
    tn = _trap_next(b1, us) if (b1.turn != us and len(seq) == 1) else None
    if tn:
        out.append(dict(kind="trap_next", text=f"it prepares a trap: {tn}", weight=1.5, squares=[], good=True))
    out.sort(key=lambda x: -x["weight"])
    return out[:4]


def _moves_to_queen(b: chess.Board, sq: int) -> int:
    c = b.color_at(sq)
    r = chess.square_rank(sq)
    n = (7 - r) if c == chess.WHITE else r
    if (c == chess.WHITE and r == 1) or (c == chess.BLACK and r == 6):
        n -= 1                                          # the double step
    return n


def race(fen: str) -> str | None:
    """Both sides have passed pawns: who queens first (moves counted, the side to move and blockades included)."""
    from . import structures as STR
    b = chess.Board(fen)
    if any(b.pieces(t, c) for t in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN) for c in (True, False)):
        return None                                    # pieces decide it, not the count of pawn moves
    best = {}
    for c in (chess.WHITE, chess.BLACK):
        ps = [p["square"] if isinstance(p, dict) else p for p in STR.passed_pawns(b, c)]
        cand = []
        for sq in ps:
            path = [chess.square(chess.square_file(sq), r) for r in
                    (range(chess.square_rank(sq) + 1, 8) if c == chess.WHITE else range(chess.square_rank(sq) - 1, -1, -1))]
            if any(b.piece_at(t) for t in path):
                continue                                # blocked: no race
            cand.append((_moves_to_queen(b, sq), sq))
        if cand:
            best[c] = min(cand)
    if len(best) < 2:
        return None
    w, bl = best[chess.WHITE], best[chess.BLACK]
    wn = w[0] - (0.5 if b.turn == chess.WHITE else 0)
    bn = bl[0] - (0.5 if b.turn == chess.BLACK else 0)
    first = "White" if wn < bn else "Black"
    return (f"a pawn race: White's {chess.square_name(w[1])}-pawn needs {w[0]} moves to queen, Black's "
            f"{chess.square_name(bl[1])}-pawn {bl[0]}; with {SIDE[b.turn]} to move, {first} queens first "
            f"(unless pieces stop the pawn)")


# ---------------------------------------------------------------- the position itself: its main long-term features
def _bad_bishop(b: chess.Board, sq: int) -> bool:
    c = b.color_at(sq)
    col = (chess.square_file(sq) + chess.square_rank(sq)) % 2
    own = [p for p in b.pieces(chess.PAWN, c) if (chess.square_file(p) + chess.square_rank(p)) % 2 == col]
    return len(own) >= 3 and len(safe_squares(b, sq)) <= 3


def _outpost(b: chess.Board, sq: int) -> bool:
    c = b.color_at(sq)
    r = chess.square_rank(sq) if c == chess.WHITE else 7 - chess.square_rank(sq)
    if r < 3 or not any(b.piece_type_at(a) == chess.PAWN for a in b.attackers(c, sq)):
        return False
    f = chess.square_file(sq)
    for p in b.pieces(chess.PAWN, not c):            # no enemy pawn can ever attack the square
        if abs(chess.square_file(p) - f) == 1 and (chess.square_rank(p) > chess.square_rank(sq) if c == chess.WHITE
                                                   else chess.square_rank(p) < chess.square_rank(sq)):
            return False
    return True


def profile(fen: str, limit: int = 3) -> list[str]:
    return [t for _, _, t in profile_items(fen)[:limit]]


def profile_items(fen: str) -> list[tuple]:
    """The main long-term features of a position, strongest first: piece quality (from the network's piece values,
    explained), open files, king safety, passed pawns, king activity in endgames, pieces tied to a defensive job."""
    b = chess.Board(fen)
    pv = dict(piece_values(fen))
    feats = []
    queens = bool(b.pieces(chess.QUEEN, True) or b.pieces(chess.QUEEN, False))
    # 1. piece quality: the best minor piece of one side against the worst of the other
    minors = {c: [(pv.get(s, 0), s) for s in b.pieces(chess.KNIGHT, c) | b.pieces(chess.BISHOP, c)] for c in (True, False)}
    for c in (chess.WHITE, chess.BLACK):
        if minors[c] and minors[not c]:
            hi, lo = max(minors[c]), min(minors[not c])
            if hi[0] - lo[0] >= 1.5 and (_outpost(b, hi[1]) or len(safe_squares(b, lo[1])) <= 2 or
                                         (b.piece_type_at(lo[1]) == chess.BISHOP and _bad_bishop(b, lo[1]))):
                why_hi = " (an outpost: no pawn can chase it)" if _outpost(b, hi[1]) else ""
                why_lo = (" (a bad bishop: its own pawns block it)" if b.piece_type_at(lo[1]) == chess.BISHOP and
                          _bad_bishop(b, lo[1]) else f" (only {len(safe_squares(b, lo[1]))} safe squares)"
                          if len(safe_squares(b, lo[1])) <= 2 else "")
                feats.append((hi[0] - lo[0], f"{SIDE[c]}'s {PN[b.piece_type_at(hi[1])]} on {chess.square_name(hi[1])}"
                                             f"{why_hi} is much better than {SIDE[not c]}'s {PN[b.piece_type_at(lo[1])]} "
                                             f"on {chess.square_name(lo[1])}{why_lo}"))
    # 2. open files held by one side's rooks (or a rook on the 7th)
    for f in range(8):
        if any(chess.square_file(p) == f for p in b.pieces(chess.PAWN, True) | b.pieces(chess.PAWN, False)):
            continue
        hold = {c: [s for s in b.pieces(chess.ROOK, c) | b.pieces(chess.QUEEN, c) if chess.square_file(s) == f]
                for c in (True, False)}
        for c in (chess.WHITE, chess.BLACK):
            if hold[c] and not hold[not c]:
                deep = any((chess.square_rank(s) >= 5 if c == chess.WHITE else chess.square_rank(s) <= 2) for s in hold[c])
                feats.append((1.6 if deep else 1.2, f"{SIDE[c]} holds the open {chess.FILE_NAMES[f]}-file"
                                                    + (" and uses it to get into the enemy camp" if deep else "")))
    # 3. king safety with queens on: a king in the centre on open lines, or a broken pawn cover
    if queens:
        from . import structures as STR
        for c in (chess.WHITE, chess.BLACK):
            k = b.king(c)
            if k is None:
                continue
            if chess.square_file(k) in (3, 4) and not b.has_castling_rights(c):
                openf = [f for f in (2, 3, 4, 5) if not any(chess.square_file(p) == f for p in b.pieces(chess.PAWN, c))
                         and (not any(chess.square_file(p) == f for p in b.pieces(chess.PAWN, not c))
                              or any(chess.square_file(h) == f for h in b.pieces(chess.ROOK, not c) | b.pieces(chess.QUEEN, not c)))]
                if openf:
                    feats.append((1.5, f"{SIDE[c]}'s king is stuck in the centre with open lines around it "
                                       f"({', '.join(chess.FILE_NAMES[f] + '-file' for f in openf[:2])})"))
            else:
                h = (STR.king_shelter(b, c) or {}).get("holes", [])
                if len(h) >= 2:
                    feats.append((1.3, f"{SIDE[c]}'s king has a broken pawn cover ({', '.join(h[:2])})"))
    # 4. passed pawns: advanced, protected or outside
    for c in (chess.WHITE, chess.BLACK):
        for p in b.pieces(chess.PAWN, c):
            if not _passed(b, p):
                continue
            from .tactic_words import see_square as _ss
            if _ss(b, p, not c) > 0:
                continue                               # about to be lost: not a long-term asset
            r = chess.square_rank(p) if c == chess.WHITE else 7 - chess.square_rank(p)
            prot = any(b.piece_type_at(a) == chess.PAWN for a in b.attackers(c, p))
            others = [chess.square_file(x) for x in b.pieces(chess.PAWN, True) | b.pieces(chess.PAWN, False) if x != p]
            outside = bool(others) and min(abs(chess.square_file(p) - x) for x in others) >= 3
            if r >= 4 or prot or outside:
                tags = [t for t, ok in (("far advanced", r >= 5), ("protected", prot), ("an outside passed pawn", outside)) if ok]
                feats.append((1.0 + 0.3 * r, f"{SIDE[c]} has a passed pawn on {chess.square_name(p)} ({', '.join(tags) or 'advanced'})"))
    # 5. king activity when the queens are off
    if not queens and len(b.piece_map()) <= 16:
        ctr = lambda q: max(abs(chess.square_file(q) - 3.5), abs(chess.square_rank(q) - 3.5))
        kw, kb = b.king(chess.WHITE), b.king(chess.BLACK)
        if kw is not None and kb is not None and abs(ctr(kw) - ctr(kb)) >= 2:
            act, pas = (chess.WHITE, chess.BLACK) if ctr(kw) < ctr(kb) else (chess.BLACK, chess.WHITE)
            feats.append((1.4, f"{SIDE[act]}'s king is active ({chess.square_name(b.king(act))}), {SIDE[pas]}'s is passive "
                               f"({chess.square_name(b.king(pas))})"))
    # 6. a rook tied to stopping an enemy passed pawn from in front or behind
    for c in (chess.WHITE, chess.BLACK):
        for r_ in b.pieces(chess.ROOK, c):
            for p in b.pieces(chess.PAWN, not c):
                if chess.square_file(p) == chess.square_file(r_) and _passed(b, p):
                    rp = chess.square_rank(p) if not c == chess.WHITE else 7 - chess.square_rank(p)
                    if (7 - chess.square_rank(p) if c == chess.BLACK else chess.square_rank(p)) >= 0 and \
                            (chess.square_rank(p) >= 5 if c == chess.BLACK else chess.square_rank(p) <= 2):
                        feats.append((1.5, f"{SIDE[c]}'s rook on {chess.square_name(r_)} is tied to stopping the pawn on "
                                           f"{chess.square_name(p)}"))
    feats.sort(key=lambda x: -x[0])
    out, seen = [], set()
    for w, t in feats:
        if t in seen:
            continue
        seen.add(t)
        owner = chess.WHITE if t.startswith("White") else chess.BLACK
        good_for = owner
        if re.search(r"king is stuck|broken pawn cover|is tied to stopping", t):
            good_for = not owner                     # a weakness of the side named
        if re.search(r"is active \(", t):
            good_for = owner
        out.append((w, good_for, t))
    return out
