"""What a piece is worth where it stands, and what it would be worth on every other square.

The piece is put on another square, everything else stays, and it is the opponent's turn: a square where it is simply taken
scores badly, a square where it does more scores better. The engine looks at each of these positions very briefly (captures
are played out). Measured on own games (scripts/map_check.py): the order of the squares agrees with a search 1000 times longer
(rank correlation 0.86), a square called bad is bad in 91% and a square called good is good in 76% of the cases; so the map
colours the board, and a square is only named in a text after a longer search of its own (`verify`).

Scale: the usual 3, 3, 5 and 9 points. An average piece of its kind on this board has the usual value, a knight that does more
than most has 3.6, a buried one 2.2. For the king (endgames only) the map shows pawns gained or lost, as it has no value.
"""
from __future__ import annotations

from functools import lru_cache

import math

import chess

NOMINAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
WDL_A = [-37.45051876, 121.19101539, -132.78783573, 420.70576692]
WDL_B = [90.26261072, -137.26549898, 71.10130540, 51.35259597]
N, B, R, Q, K = chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING
# typical worth in the engine's own units, measured on 184 positions of own games (scripts/map_check.py)
TYPICAL = {chess.PAWN: 2.5, N: 9.1, B: 9.9, R: 8.8, Q: 10.6}
STEPS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"       # -3.0 ... +3.0 in steps of 0.1
MID = 30
SQUARE_COLOUR = [chess.BB_LIGHT_SQUARES if chess.BB_SQUARES[s] & chess.BB_LIGHT_SQUARES else chess.BB_DARK_SQUARES for s in chess.SQUARES]


def wdl_params(b: chess.Board) -> tuple[float, float]:
    """Stockfish 17 win-rate model parameters a, b for the material on the board."""
    mat = sum(len(b.pieces(pt, c)) * v for pt, v in ((1, 1), (2, 3), (3, 3), (4, 5), (5, 9)) for c in (True, False))
    m = min(max(mat, 17), 78) / 58.0
    a = ((WDL_A[0] * m + WDL_A[1]) * m + WDL_A[2]) * m + WDL_A[3]
    bb = ((WDL_B[0] * m + WDL_B[1]) * m + WDL_B[2]) * m + WDL_B[3]
    return a, bb


@lru_cache(maxsize=100_000)
def _row(r: str) -> str:
    out, n = "", 0
    for ch in r:
        if ch == ".":
            n += 1
        else:
            out += (str(n) if n else "") + ch
            n = 0
    return out + (str(n) if n else "")


class _Side:
    """The position with the opponent of colour c to move, for putting c's pieces elsewhere."""

    def __init__(self, b: chess.Board, c: chess.Color):
        self.b, self.c = b, c
        self.rows = ["".join((p.symbol() if (p := b.piece_at(chess.square(f, r))) else ".") for f in range(8)) for r in range(8)]
        self.ok = not b.attackers_mask(not c, b.king(c))         # in check it is not the opponent's turn

    def fen(self, rows: list, rights: str, own_turn: bool = False) -> str:
        return "/".join(_row(r) for r in reversed(rows)) + f" {'w' if self.c == own_turn else 'b'} {rights} - 0 1"

    def rights(self, gone: int | None = None) -> str:
        x = self.b.copy(stack=False)
        if gone is not None:
            x.remove_piece_at(gone)
        x.castling_rights = x.clean_castling_rights()
        return x.castling_xfen()

    def base(self, own_turn: bool = False) -> str:
        return self.fen(self.rows, self.rights(), own_turn)

    def without(self, s: int, own_turn: bool = False) -> str | None:
        if self.b.is_pinned(self.c, s):
            return None
        if own_turn:                                            # taking s off may open a line to the enemy king: not a legal position
            x = self.b.copy(stack=False)
            x.remove_piece_at(s)
            if x.attackers_mask(self.c, x.king(not self.c)):
                return None
        rows, r, f = list(self.rows), chess.square_rank(s), chess.square_file(s)
        rows[r] = rows[r][:f] + "." + rows[r][f + 1:]
        return self.fen(rows, self.rights(s), own_turn)

    def squares(self, s: int) -> dict:
        """{square: fen} for every empty square the piece on s could stand on."""
        b, c, pc = self.b, self.c, self.b.piece_at(s)
        mask = ~b.occupied & chess.BB_ALL
        if pc.piece_type == B:
            mask &= SQUARE_COLOUR[s]
        if b.is_pinned(c, s):                                   # it may only stay between the king and the attacker
            k = b.king(c)
            pin = next((a for a in chess.SquareSet(b.occupied_co[not c]) if b.piece_type_at(a) in (B, R, Q)
                        and chess.BB_SQUARES[s] & chess.between(k, a) and (chess.between(k, a) & b.occupied) == chess.BB_SQUARES[s]
                        and s in b.attacks(a)), None)
            mask &= chess.between(k, pin) if pin is not None else 0
        if pc.piece_type == K:
            x = b.copy(stack=False)
            x.remove_piece_at(s)
            mask &= ~sum(chess.BB_SQUARES[t] for t in chess.SquareSet(mask) if x.attackers_mask(not c, t))
        rows, r0, f0 = list(self.rows), chess.square_rank(s), chess.square_file(s)
        rows[r0] = rows[r0][:f0] + "." + rows[r0][f0 + 1:]
        rights, out, ch = self.rights(s), {}, pc.symbol()
        for t in chess.SquareSet(mask):
            r, f = chess.square_rank(t), chess.square_file(t)
            old = rows[r]
            rows[r] = old[:f] + ch + old[f + 1:]
            out[t] = self.fen(rows, rights)
            rows[r] = old
        return out


def _unit(b: chess.Board) -> float:
    """Engine units (pawns) per centipawn for the material on the board."""
    a, _ = wdl_params(b)
    return a / 100 / 208


def _scale(b: chess.Board, r: dict, cp: float) -> dict:
    """{colour: what an average piece is worth here, 1 = usual}. r: {square: worth / usual worth} of the pieces. Near equality both
    sides share one average. In a decided position every piece of the losing side seems to do nothing and every piece of the winner
    everything; there each side is measured by its own average, so that its best and its worst piece can still be told apart."""
    x = {s: max(0.2, min(2.0, v)) for s, v in r.items()}
    own = {c: [v for s, v in x.items() if b.color_at(s) == c] for c in (True, False)}
    both = sum(x.values()) / len(x) if x else 1.0
    k = max(0.0, min(1.0, (abs(cp) - 150) / 250))
    return {c: max(0.4, min(1.8, (1 - k) * both + k * (sum(own[c]) / len(own[c]) if own[c] else both))) for c in (True, False)}


TOP = {N: 0.6, B: 0.6, R: 0.45, Q: 0.3}                    # how far above its usual worth a piece can come


def points(pt: int, r: float) -> float:
    """Worth in points of a piece that does r times what an average one does. The ends are bent: a queen that decides the game is
    not shown as 14 points, and a piece that does nothing at the moment still has something left (it can move or be traded)."""
    if r >= 1:
        return NOMINAL[pt] * (1 + TOP[pt] * math.tanh((r - 1) / TOP[pt]))
    return NOMINAL[pt] * (1 - 0.85 * math.tanh((1 - r) / 0.85))


def pieces(b: chess.Board, king: bool | None = None) -> list:
    """Squares of the pieces that get a map; the king only when the queens are off."""
    king = (not b.queens) if king is None else king
    return [s for s, p in b.piece_map().items() if p.piece_type in (N, B, R, Q) or (king and p.piece_type == K)]


def maps(pool, boards: list, want: list) -> list:
    """For each board: {"v": {square: value}, "m": {square: 64 characters}, "d": 1 if the side to move is in danger} or None.
    want[i]: "all" (every piece gets its map), a set of squares (only these; the values are for all pieces), or None.
    In danger = passing would cost a pawn or more: then the side to move keeps the move for its piece values, or one hanging
    piece would make all its other pieces look bad."""
    fens, jobs, base = [], [], set()                           # base: what everything else on a board is compared with
    index: dict = {}

    def ask(f, whole=False):
        if f not in index:
            index[f] = len(fens)
            fens.append(f)
        if whole:
            base.add(index[f])
        return index[f]

    for b, w in zip(boards, want):
        job: dict = {}
        if w is not None and not b.is_game_over():
            for c in (chess.WHITE, chess.BLACK):
                sd = _Side(b, c)
                if not sd.ok:
                    continue
                own = [s for s in pieces(b) if b.color_at(s) == c]
                rem = lambda turn: {s: ask(f) for s in own if b.piece_type_at(s) != K and (f := sd.without(s, turn))}
                job[c] = (ask(sd.base(), True), rem(False),
                          {s: {t: ask(f) for t, f in sd.squares(s).items()} for s in own if w == "all" or s in w},
                          (ask(sd.base(True), True), rem(True)) if b.turn == c else None)
        jobs.append(job)
    order = sorted(base)
    got = [0] * len(fens)
    for ids, clear in ((order, 1), ([i for i in range(len(fens)) if i not in base], 16)):
        for i, v in zip(ids, pool.quick([fens[i] for i in ids], clear=clear) if ids else []):
            got[i] = max(-1200, min(1200, v))                  # beyond 12 pawns nothing changes any more
    out = []
    for b, job in zip(boards, jobs):
        if not job:
            out.append(None)
            continue
        u0, raw, danger = _unit(b), {}, False
        for c, (i0, rem, _, own) in job.items():
            sg = 1 if c else -1
            if own and sg * (got[own[0]] - got[i0]) >= 100:
                (i0, rem), danger = own, True
            for s, i in rem.items():
                x = b.copy(stack=False)
                x.remove_piece_at(s)
                raw[s] = sg * (got[i0] * u0 - got[i] * _unit(x)) / TYPICAL[b.piece_type_at(s)]
        # an average piece on this board counts as normal
        mean = _scale(b, raw, sum(got[z[0]] for z in job.values()) / len(job))
        rel = {s: r / mean[b.color_at(s)] for s, r in raw.items()}
        m = {}
        for c, (i0, _, grids, _) in job.items():
            sg = 1 if c else -1
            for s, g in grids.items():
                pt = b.piece_type_at(s)
                row = ["."] * 64
                for t, i in g.items():
                    d = sg * (got[i] - got[i0])
                    if pt == K:
                        d *= 0.01
                    else:                                      # the difference between two worths on the same bent scale
                        d = points(pt, rel.get(s, 1.0) + d * u0 / TYPICAL[pt] / mean[c]) - points(pt, rel.get(s, 1.0))
                    row[t] = STEPS[max(0, min(60, MID + round(10 * d)))]
                m[chess.square_name(s)] = "".join(row)
        out.append(dict(v={chess.square_name(s): round(points(b.piece_type_at(s), r), 1) for s, r in rel.items()}, m=m) | (dict(d=1) if danger else {}))
    return out


def dangers(pool, boards: list) -> list:
    """[{"d": 1} or {}]: only the danger mark of `maps`, for two evaluations per board."""
    fens, at = [], []
    for b in boards:
        sd = None if b.is_game_over() else _Side(b, b.turn)
        at.append(len(fens) if sd and sd.ok else None)
        if at[-1] is not None:
            fens += [sd.base(), sd.base(True)]
    got = [max(-1200, min(1200, v)) for v in pool.quick(fens, clear=1)] if fens else []
    return [dict(d=1) if i is not None and (1 if b.turn else -1) * (got[i + 1] - got[i]) >= 100 else {} for b, i in zip(boards, at)]


def raw_values(quick, b: chess.Board) -> tuple:
    """({square: worth in the engine's units}, evaluation) of all pieces and pawns: what the position loses when the piece is taken
    off, with the opponent to move (the side to move keeps the move when it is in danger, see `maps`)."""
    fens, jobs = [], []
    ask = lambda f: (fens.append(f), len(fens) - 1)[1]
    for c in (chess.WHITE, chess.BLACK):
        sd = _Side(b, c)
        if not sd.ok:
            continue
        own = [s for s in chess.SquareSet(b.occupied_co[c]) if b.piece_type_at(s) != K]
        for turn in ((False, True) if b.turn == c else (False,)):
            jobs.append((c, turn, ask(sd.base(turn)), {s: ask(f) for s in own if (f := sd.without(s, turn))}))
    if not fens or b.is_game_over():
        return {}, 0
    got = [max(-1200, min(1200, v)) for v in quick(fens)]
    u0, out = _unit(b), {}
    own_turn = {c: i0 for c, turn, i0, _ in jobs if turn}
    for c, turn, i0, rem in jobs:
        sg = 1 if c else -1
        danger = c in own_turn and sg * (got[own_turn[c]] - got[next(z for d, t, z, _ in jobs if d == c and not t)]) >= 100
        if turn != danger:
            continue
        for s, i in rem.items():
            x = b.copy(stack=False)
            x.remove_piece_at(s)
            out[s] = sg * (got[i0] * u0 - got[i] * _unit(x))
    base = [got[i0] for _, turn, i0, _ in jobs if not turn]
    return out, sum(base) / len(base)


@lru_cache(maxsize=4096)
def values(fen: str) -> tuple:
    """((square, worth in points), ...) for all pieces and pawns, on the same scale as the map."""
    from .engine import quick_here
    b = chess.Board(fen)
    raw, cp = raw_values(quick_here, b)
    r = {s: v / TYPICAL[b.piece_type_at(s)] for s, v in raw.items()}
    mean = _scale(b, {s: v for s, v in r.items() if b.piece_type_at(s) != chess.PAWN}, cp)
    return tuple((s, max(-0.5, min(4.0, v / mean[b.color_at(s)])) if b.piece_type_at(s) == chess.PAWN else points(b.piece_type_at(s), v / mean[b.color_at(s)])) for s, v in r.items())


def gain(mp: dict | None, s: int, t: int) -> float | None:
    """What the piece on s gains on square t (None: it cannot stand there, or it has no map)."""
    row = ((mp or {}).get("m") or {}).get(chess.square_name(s))
    if row is None:
        return None
    return 0.0 if t == s else None if row[t] == "." else (STEPS.index(row[t]) - MID) / 10


def value(mp: dict | None, s: int) -> float | None:
    return ((mp or {}).get("v") or {}).get(chess.square_name(s))


def reach(b: chess.Board, s: int, n: int = 3, start: int | None = None) -> dict:
    """{square: [path]} the piece on s can reach in at most n moves while everything else stands still. Squares where an enemy
    pawn or a cheaper piece takes it are not used on the way; enemy pieces are never captured."""
    pc = b.piece_at(s)
    x = b.copy(stack=False)
    x.remove_piece_at(s)
    pinned = b.is_pinned(pc.color, s)
    worth = {chess.PAWN: 1, N: 3, B: 3, R: 5, Q: 9, K: 100}
    start = s if start is None else start
    seen, front = {start: [start]}, [start]

    def bad(t):
        y = [worth[x.piece_type_at(a)] for a in x.attackers(not pc.color, t)]
        if not y:
            return False
        return pc.piece_type == K or min(y) < worth[pc.piece_type] or not x.attackers(pc.color, t)

    for _ in range(n):
        nxt = []
        for a in front:
            x.set_piece_at(a, pc)
            att = x.attacks(a)
            x.remove_piece_at(a)
            for t in att:
                if t in seen or x.piece_at(t) or bad(t) or (pinned and t not in b.pin(pc.color, s)):
                    continue
                seen[t] = seen[a] + [t]
                nxt.append(t)
        front = nxt
    seen.pop(start)
    return seen


def best_square(b: chess.Board, mp: dict | None, s: int, n: int = 3) -> tuple | None:
    """(square, gain, path) of the best square the piece on s can reach in n moves; its own square counts too."""
    if gain(mp, s, s) is None or chess.square_name(s) not in (mp or {}).get("m", {}):
        return None
    got = [(g, -len(p), t, p) for t, p in reach(b, s, n).items() if (g := gain(mp, s, t)) is not None]
    g, _, t, p = max(got, default=(0.0, 0, s, [s]))
    return (t, g, p) if g > 0 else (s, 0.0, [s])


def verify(pool, items: list, nodes: int) -> list:
    """items = [(board, square of the piece, [squares])]: centipawns gained for the piece's side on each square, after a real
    search with the opponent to move (the piece's own square = 0)."""
    fens, idx = [], []
    for b, s, ts in items:
        sd = _Side(b, b.color_at(s))
        got = sd.squares(s) if sd.ok else {}
        idx.append({t: got[t] for t in ts if t in got} | ({s: sd.base()} if sd.ok else {}))
        fens += idx[-1].values()
    fens = list(dict.fromkeys(fens))
    res = dict(zip(fens, pool.analyse(fens, nodes=nodes))) if fens else {}

    def cp(f, c):
        r = res.get(f)
        if not r or not r.best:
            return None
        v = r.best.cp if r.best.mate is None else 3000 if r.best.mate > 0 else -3000
        return -v                                              # the opponent is to move
    out = []
    for (b, s, ts), g in zip(items, idx):
        v0 = cp(g.get(s), True) if s in g else None
        out.append({t: cp(f, True) - v0 for t, f in g.items() if v0 is not None and cp(f, True) is not None})
    return out


# ------------------------------------------------------------------------------------------------ reasons
PN = {chess.PAWN: "pawn", N: "knight", B: "bishop", R: "rook", Q: "queen", K: "king"}
VAL = {chess.PAWN: 1, N: 3, B: 3, R: 5, Q: 9, K: 100}
sn, fl = chess.square_name, chess.square_file


def _rk(s: int, c: bool) -> int:
    return chess.square_rank(s) + 1 if c else 8 - chess.square_rank(s)


def _put(b: chess.Board, s: int, t: int) -> chess.Board:
    x = b.copy(stack=False)
    pc = x.remove_piece_at(s)
    x.set_piece_at(t, pc)
    return x


def chasers(b: chess.Board, t: int, c: bool) -> list:
    """Enemy pawns that can ever attack square t."""
    return [p for p in b.pieces(chess.PAWN, not c) if abs(fl(p) - fl(t)) == 1 and _rk(p, c) > _rk(t, c)]


def _loose(b: chess.Board, p: int) -> bool:
    """A pawn that no pawn protects, or a piece that nothing protects."""
    d = b.attackers(not (not b.color_at(p)), p)
    return not any(b.piece_type_at(q) == chess.PAWN for q in d) if b.piece_type_at(p) == chess.PAWN else not d


def _target(x: chess.Board, p: int, c: bool) -> bool:
    """An enemy pawn worth attacking for c: no pawn protects it, and it is weak for good or not protected often enough."""
    if not _loose(x, p):
        return False
    f = fl(p)
    iso = not any(abs(fl(q) - f) == 1 for q in x.pieces(chess.PAWN, not c))
    return iso and f not in (0, 7) or len(x.attackers(c, p)) > len(x.attackers(not c, p))


def _free(b: chess.Board, s: int) -> int:
    """Squares the piece on s can go to without being taken for less than it is worth."""
    from .positional import safe_squares
    return len(safe_squares(b, s))


def _ring(b: chess.Board, s: int, c: bool) -> list:
    """Squares next to the enemy king that the piece on s attacks."""
    k = b.king(not c)
    return [q for q in chess.SquareSet(chess.BB_KING_ATTACKS[k]) if q in b.attacks(s)]


def why(b: chess.Board, s: int, t: int, lasting: bool = False) -> list:
    """[(weight, clause)] what the piece on s does on t that it does not do on s. Every clause can be checked on the board and
    reads after 'there': 'no pawn can chase it away', 'it attacks the pawn on c7, which no pawn protects'. lasting: leave out
    what is gone as soon as a piece moves (an attack on a piece, a piece that needs protection right now)."""
    pc = b.piece_at(s)
    c, pt, foe = pc.color, pc.piece_type, not pc.color
    x, out = _put(b, s, t), []
    a0, a1 = b.attacks(s), x.attacks(t)
    from .positional import _passed
    new = [p for p in a1 if x.color_at(p) == foe and p not in a0 and x.piece_type_at(p) != K]
    if pt in (N, B) and 4 <= _rk(t, c) <= 6 and 1 <= fl(t) <= 6 and not chasers(x, t, c) and (chasers(b, s, c) or _rk(s, c) < 4):
        prot = [q for q in x.attackers(c, t) if x.piece_type_at(q) == chess.PAWN]
        out.append((5 if prot else 3.5, "no pawn can chase it away" + (f" and the pawn on {sn(prot[0])} protects it" if prot else "")))
    stop = t + (8 if c else -8)                                # in front of an enemy passed pawn
    if 0 <= stop < 64 and x.piece_at(stop) == chess.Piece(chess.PAWN, foe) and _passed(x, stop) and pt in (N, B, K, R) and _rk(stop, foe) >= 3:
        out.append((4.5 if pt != R else 3, f"it stops the passed pawn on {sn(stop)}"))
    weak = [p for p in new if x.piece_type_at(p) == chess.PAWN and _target(x, p, c)]
    hang = [p for p in new if x.piece_type_at(p) != chess.PAWN and (_loose(x, p) or VAL[x.piece_type_at(p)] > VAL[pt]) and x.piece_type_at(p) != pt]
    same = [p for p in new if x.piece_type_at(p) == pt and pt != K and x.attackers(c, t)]
    if hang and not lasting:
        p = max(hang, key=lambda p: VAL[x.piece_type_at(p)])
        out.append((4, f"it attacks the {PN[x.piece_type_at(p)]} on {sn(p)}"))
    if same and not lasting:
        out.append((3, f"it offers to trade {PN[pt]}s"))
    if weak:
        weak.sort(key=lambda p: (-_rk(p, foe), abs(fl(p) - 3.5)))
        out.append((4 if len(weak) == 1 else 4.5, f"it attacks the pawn{'s' if len(weak) > 1 else ''} on {' and '.join(sn(p) for p in weak[:2])}, which no pawn protects"))
    if b.queens and pt != K:
        r0, r1 = _ring(b, s, c), _ring(x, t, c)
        k = x.king(foe)
        if len(r1) >= len(r0) + 2 or (r1 and not r0 and fl(k) not in (3, 4)):
            out.append((3.5, f"it aims at {'the squares' if len(r1) > 1 else 'the square'} {', '.join(sn(q) for q in r1[:3])} next to the enemy king"))
    if pt in (R, Q):
        f = fl(t)
        own = [p for p in x.pieces(chess.PAWN, c) if fl(p) == f]
        ahead = [p for p in own if _rk(p, c) > _rk(t, c)]
        pas = [p for p in ahead if _passed(x, p)]
        if pt == R and _rk(t, c) == 7 and _rk(s, c) != 7:
            out.append((4.5, "it is on the seventh rank, behind the enemy pawns"))
        elif pt == R and pas and f != fl(s):
            out.append((4.5, f"it stands behind its own passed pawn on {sn(pas[0])}"))
        elif not own and (f != fl(s) or any(fl(p) == fl(s) for p in b.pieces(chess.PAWN, c))) and pt == R:
            op = not any(fl(p) == f for p in x.pieces(chess.PAWN, foe))
            out.append((4 if op else 3.5, f"it has the {'open' if op else 'half-open'} {chess.FILE_NAMES[f]}-file"))
    if pt != K:
        n0, n1 = _free(b, s), _free(x, t)
        if n1 >= n0 + (3 if n0 <= 3 else 4):
            out.append((3 if n0 <= 2 else 2.5, f"it has {n1} squares to go to instead of {n0}" if n0 else f"it has {n1} squares to go to and now it has none"))
    need = [p for p in a1 if x.color_at(p) == c and p not in a0 and x.piece_type_at(p) != K and x.attackers(foe, p) and
            len(b.attackers(c, p) - chess.SquareSet([s])) < len(x.attackers(foe, p))]
    if need and not lasting:
        p = max(need, key=lambda p: VAL[x.piece_type_at(p)])
        out.append((2.5, f"it protects the {PN[x.piece_type_at(p)]} on {sn(p)}, which is attacked"))
    if pt == N:
        cen = (chess.D4, chess.E4, chess.D5, chess.E5)
        z0, z1 = [q for q in cen if q in a0], [q for q in cen if q in a1 or q == t]
        if len(z1) > len(z0) and len(z1) >= 2:
            out.append((2, f"it covers {' and '.join(sn(q) for q in z1 if q != t)} in the centre" if any(q != t for q in z1) else "it stands in the centre"))
    if pt == B and any(q in a1 for q in (chess.G7, chess.H8, chess.G2, chess.H1, chess.B7, chess.A8, chess.B2, chess.A1)) and len(a1) >= 7 > len(a0):
        out.append((2, f"it has an open diagonal ({len(a1)} squares)"))
    if pt == K:
        near = [p for p in x.pieces(chess.PAWN, foe) if chess.square_distance(t, p) <= 2 < chess.square_distance(s, p) and _target(x, p, c)]
        if near:
            out.append((4, f"it goes at the pawn on {sn(near[0])}, which no pawn protects"))
        cen = lambda q: max(abs(fl(q) - 3.5), abs(chess.square_rank(q) - 3.5))
        if cen(t) < cen(s) - 0.9 and not b.queens:
            out.append((3, "it is closer to the centre, where a king belongs in the endgame"))
        pas = [p for p in x.pieces(chess.PAWN, c) if _passed(x, p) and chess.square_distance(t, p) <= 1 < chess.square_distance(s, p)]
        if pas:
            out.append((3.5, f"it supports its own passed pawn on {sn(pas[0])}"))
    out.sort(key=lambda z: -z[0])
    return out


_VERB = [(r"^no pawn can chase it away(.*)$", r"goes to a square where no pawn can chase it away\1"), (r"^it has the (open|half-open) ", r"takes the \1 "),
         (r"^it is on the seventh rank", "reaches the seventh rank"), (r"^it stands behind its own passed", "goes behind the passed"),
         (r"^it has (\d+ squares to go to .*)$", r"gets more room (\1)"), (r"^it has an open", "gets an open"), (r"^it stands in", "goes to"),
         (r"^it is closer to the centre", "goes towards the centre"), (r"^it ", "")]


def purpose(b: chess.Board, s: int, t: int) -> tuple[str, float]:
    """The main reason of `why` as what the move does: 'takes the open c-file' (with its weight)."""
    import re
    w = why(b, s, t)
    if not w:
        return "", 0
    k, x = w[0]
    for p, r in _VERB:
        if re.match(p, x):
            return re.sub(p, r, x), k
    return x, k


def held_back(b: chess.Board, s: int) -> str:
    """Why the piece on s does little where it is ('its own pawns on e6 and d5 stand in its way'), or ''."""
    pc = b.piece_at(s)
    c, pt = pc.color, pc.piece_type
    n = _free(b, s)
    if pt == B:
        own = [p for p in b.attacks(s) if b.color_at(p) == c]
        if own and n <= 4:
            own.sort(key=lambda p: (b.piece_type_at(p) != chess.PAWN, -_rk(p, c)))
            nm = [f"the {PN[b.piece_type_at(p)]} on {sn(p)}" for p in own[:2]]
            if all(b.piece_type_at(p) == chess.PAWN for p in own[:2]):
                return f"its own pawn{'s' if len(own) > 1 else ''} on {' and '.join(sn(p) for p in own[:2])} block{'s' if len(own) == 1 else ''} it"
            return f"{' and '.join(nm)} stand{'s' if len(nm) == 1 else ''} in its way"
        same = [p for p in b.pieces(chess.PAWN, c) if chess.BB_SQUARES[p] & SQUARE_COLOUR[s]]
        if len(same) >= 5:
            return f"{len(same)} of its own pawns stand on squares of its colour"
    if pt == N and (fl(s) in (0, 7) or chess.square_rank(s) in (0, 7)) and len(b.attacks(s)) <= 4:
        return "it stands on the edge of the board"
    if pt == R:
        f = fl(s)
        if any(fl(p) == f and _rk(p, c) > _rk(s, c) for p in b.pieces(chess.PAWN, c)) and n <= 4:
            return f"its own pawn on the {chess.FILE_NAMES[f]}-file stands in front of it"
    if n <= 2:
        return f"it has {'no safe square' if not n else 'only one safe square' if n == 1 else 'only two safe squares'} to go to"
    return ""


def good_at(b: chess.Board, s: int) -> str:
    """What makes the piece on s strong where it stands (compared with standing at home), or ''."""
    pc = b.piece_at(s)
    c, pt = pc.color, pc.piece_type
    from .positional import _passed
    w = []
    if pt in (N, B) and 4 <= _rk(s, c) <= 6 and 1 <= fl(s) <= 6 and not chasers(b, s, c):
        prot = [q for q in b.attackers(c, s) if b.piece_type_at(q) == chess.PAWN]
        w.append((5, "no pawn can chase it away" + (f" and the pawn on {sn(prot[0])} protects it" if prot else "")))
    tg = [p for p in b.attacks(s) if b.color_at(p) == (not c) and b.piece_type_at(p) == chess.PAWN and _target(b, p, c)]
    if tg:
        w.append((4, f"it attacks the pawn{'s' if len(tg) > 1 else ''} on {' and '.join(sn(p) for p in tg[:2])}, which no pawn protects"))
    if b.queens and pt != K:
        r = _ring(b, s, c)
        if len(r) >= 2 or (r and fl(b.king(not c)) not in (3, 4)):
            w.append((3.5, f"it aims at {'the squares' if len(r) > 1 else 'the square'} {', '.join(sn(q) for q in r[:3])} next to the enemy king"))
    if pt == R:
        f = fl(s)
        own = [p for p in b.pieces(chess.PAWN, c) if fl(p) == f]
        pas = [p for p in own if _passed(b, p) and _rk(p, c) > _rk(s, c)]
        if _rk(s, c) == 7:
            w.append((4.5, "it is on the seventh rank, behind the enemy pawns"))
        elif pas:
            w.append((4, f"it stands behind the passed pawn on {sn(pas[0])}"))
        elif not own:
            op = not any(fl(p) == f for p in b.pieces(chess.PAWN, not c))
            w.append((4 if op else 3.5, f"it has the {'open' if op else 'half-open'} {chess.FILE_NAMES[f]}-file"))
    n = _free(b, s)
    if n >= {N: 6, B: 8, R: 9, Q: 15}.get(pt, 99):
        w.append((2.5, f"it has {n} safe squares to go to"))
    if pt == N:
        z = [q for q in (chess.D4, chess.E4, chess.D5, chess.E5) if q in b.attacks(s)]
        if len(z) >= 2:
            w.append((2, f"it covers {' and '.join(sn(q) for q in z)} in the centre"))
    return max(w)[1] if w else ""
