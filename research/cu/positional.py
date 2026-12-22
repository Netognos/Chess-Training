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
    if dv < 0 and n1 < n0 and n1 <= max(1, n0 - 2) and (own or n1 <= 3):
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
          later: bool = True) -> list[dict]:
    """Ideas of the move `uci` in position `fen` (line = the engine's continuation after the move, optional).
    Two horizons: right after the move and its forced replies, and a few moves into the line (where the plan leads).
    Each idea is a change the network sees (worth >= min_w) with a reason that can be checked on the board."""
    a = _ideas_at(fen, uci, _quiet_end(fen, line or [], uci), min_w)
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
                if all(x["kind"] != y["kind"] for y in a):
                    a.append(dict(x, weight=x["weight"] * 0.8, later=True))
    if want == "good":
        a = [x for x in a if x.get("good")]
    elif want == "bad":
        a = [x for x in a if not x.get("good")]
    a.sort(key=lambda x: -x["weight"])
    return a[:3]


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
    for dv, s0, s1 in movers:
        if abs(dv) < min_w:
            break
        e = _explain(b0, b1, s0, s1, dv, us)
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
    for a in gone_us:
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
