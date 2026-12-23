"""One place that says what a line does to the material balance.

Every sentence of the form "wins X", "loses X", "for the opponent", "comes out N points ahead" must come from
`outcome()`. It counts the pieces on the board before the line and at the line's quiet end (no check, no capture
pending, the exchange finished), so a recapture or an even trade never "wins" anything, and a pawn that promotes is
named as a promotion, not as a won queen.

Stability rule: a gain is only claimed if it still holds at the last quiet point of the whole line, not only inside
the window. "Kxd4 wins a pawn" where the line later gives the pawn back is not a gain.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import functools

import chess

VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
NAME = {chess.PAWN: "a pawn", chess.KNIGHT: "a knight", chess.BISHOP: "a bishop", chess.ROOK: "a rook",
        chess.QUEEN: "the queen"}
PLURAL = {chess.PAWN: "pawns", chess.KNIGHT: "knights", chess.BISHOP: "bishops", chess.ROOK: "rooks",
          chess.QUEEN: "queens"}
NUM = {2: "two", 3: "three", 4: "four"}


def balance(b: chess.Board, col: chess.Color) -> int:
    """Material of `col` minus the opponent's, in pawns."""
    return sum(VAL[p.piece_type] * (1 if p.color == col else -1) for p in b.piece_map().values())


@dataclass
class Outcome:
    net: int = 0                      # balance change for `col`, pawns (base -> quiet end), promotions included
    won: list = field(default_factory=list)      # enemy piece types that disappeared (not counting a promoting pawn)
    lost: list = field(default_factory=list)     # own piece types that disappeared
    promoted: list = field(default_factory=list)  # own promotions: (square name, piece type)
    enemy_promoted: list = field(default_factory=list)
    mate: bool = False                # the line mates the opponent of `col`
    mated: bool = False               # the line mates `col`
    plies: int = 0                    # plies to the quiet end used
    base_balance: int = 0             # balance for `col` before the line

    @property
    def gain(self) -> bool:
        return self.net >= 1 and not self.mated

    def words(self) -> str:
        """'a pawn', 'the exchange', 'a knight for two pawns', 'the pawn promotes' ... ('' if nothing is gained)."""
        if self.mate:
            return "mate"
        if self.net < 1:
            return ""
        w, l = cancel(self.won, self.lost)
        txt = name_trade(w, l)
        if self.promoted:
            sq, pt = self.promoted[0]
            prom = f"a new {'queen' if pt == chess.QUEEN else chess.piece_name(pt)} (the pawn promotes on {sq})"
            return prom if not txt else f"{txt} and {prom}"
        return txt

    def back(self) -> bool:
        """The side was behind before the line and the line only restores the balance (or less)."""
        return self.base_balance < 0 and self.net <= -self.base_balance


def cancel(won: list, lost: list) -> tuple[list, list]:
    """Remove like-for-like trades and minor-for-minor swaps."""
    w, l = sorted(won), sorted(lost)
    for x in list(w):
        if x in l:
            w.remove(x)
            l.remove(x)
    minors = (chess.KNIGHT, chess.BISHOP)
    for x in list(w):
        if x in minors:
            y = next((z for z in l if z in minors), None)
            if y is not None:
                w.remove(x)
                l.remove(y)
    return w, l


def _group(xs: list) -> str:
    out = []
    for pt in sorted(set(xs), key=lambda x: -VAL[x]):
        n = xs.count(pt)
        out.append(NAME[pt] if n == 1 else f"{NUM.get(n, n)} {PLURAL[pt]}")
    return " and ".join(out)


def name_trade(w: list, l: list) -> str:
    """Name a net gain by the pieces: 'the exchange', 'a knight for two pawns', 'two pawns'."""
    if not w:
        return ""
    if sum(VAL[x] for x in w) - sum(VAL[x] for x in l) <= 0:
        return ""
    minors = (chess.KNIGHT, chess.BISHOP)
    big = [x for x in w if x != chess.PAWN]
    pawns = w.count(chess.PAWN)
    lmin = [x for x in l if x in minors]
    if big == [chess.ROOK] and len(lmin) == 1 and all(x in minors + (chess.PAWN,) for x in l):
        lp = l.count(chess.PAWN)
        if lp and not pawns:
            return f"the exchange for {'a pawn' if lp == 1 else NUM.get(lp, lp) + ' pawns'}"
        if pawns > lp:
            d = pawns - lp
            return f"the exchange and {'a pawn' if d == 1 else NUM.get(d, d) + ' pawns'}"
        return "the exchange (a rook for a minor piece)"
    head = _group(w)
    if l:
        head += " for " + _group(l)
    return head


def _pieces(b: chess.Board) -> dict:
    return {(c, pt): len(b.pieces(pt, c)) for c in chess.COLORS for pt in VAL if pt != chess.KING}


def _walk(fen: str, pv: list[str]) -> tuple[list[chess.Board], list[chess.Move]]:
    bs, ms = _walk0(fen, tuple(pv))
    return list(bs), list(ms)                      # the boards are only read, never changed, by the callers


@functools.lru_cache(maxsize=4000)
def _walk0(fen: str, pv: tuple) -> tuple:
    b = chess.Board(fen)
    boards, moves = [b.copy(stack=False)], []
    for u in pv:
        try:
            m = chess.Move.from_uci(u) if isinstance(u, str) else u
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        moves.append(m)
        b.push(m)
        boards.append(b.copy(stack=False))
    return boards, moves


def _quiet(boards: list[chess.Board], moves: list[chess.Move], i: int) -> bool:
    """Position i (after i plies) is quiet: not in check, and the next move of the line (if any) is no capture."""
    b = boards[i]
    if b.is_check():
        return False
    if i < len(moves) and boards[i].is_capture(moves[i]):
        return False
    if i == len(moves) and i > 0 and boards[i - 1].is_capture(moves[i - 1]):
        # the line stops right after a capture: the recapture is cut off, so this is not a resting point
        return b.is_checkmate() or not b.attackers(b.turn, moves[i - 1].to_square)
    return True


class _Base(str):
    """A base position passed through the recursion (counted from it alone)."""
    def __new__(cls, fen):
        o = str.__new__(cls, fen)
        o.fen = fen
        return o


def outcome(fen: str, pv: list, col: chess.Color, plies: int = 10, base_fen: str | None = None) -> Outcome:
    """Material effect of a line for `col`. Counted from `base_fen` (default: the line's start position) to the
    line's first quiet point at or after `plies` (exchanges under way are finished, up to 6 extra plies). The gain is
    capped by the balance at the last quiet point of the whole line (a gain the line hands back is no gain)."""
    if base_fen and base_fen != fen and not isinstance(base_fen, _Base):
        # counted from before the opponent's capture (so a recapture wins nothing) AND from now (so a capture of a
        # capture is not "won back"): the line gains only what it gains on both counts
        a = outcome(fen, pv, col, plies)
        c = outcome(fen, pv, col, plies, _Base(base_fen))
        return c if c.net < a.net else a
    if isinstance(base_fen, _Base):
        base_fen = base_fen.fen
    boards, moves = _walk(fen, pv)
    base = chess.Board(base_fen) if base_fen else boards[0]
    oc = Outcome(base_balance=balance(base, col))
    # mate along the line
    for i, bb in enumerate(boards[1:], 1):
        if bb.is_checkmate():
            if bb.turn != col:
                oc.mate = True
            else:
                oc.mated = True
            boards, moves = boards[:i + 1], moves[:i]
            break
    quiet = [i for i in range(len(boards)) if _quiet(boards, moves, i)]
    if not quiet:
        quiet = [len(boards) - 1]
    end = next((i for i in quiet if i >= min(plies, len(boards) - 1)), None)
    if end is None or end > plies + 6:
        cand = [i for i in quiet if i <= plies + 6]
        end = cand[-1] if cand else quiet[-1]
    last = quiet[-1]
    b_end, b_last = boards[end], boards[last]
    net_end = balance(b_end, col) - oc.base_balance
    net_last = balance(b_last, col) - oc.base_balance
    net_final = balance(boards[-1], col) - oc.base_balance
    # conservative: a gain is claimed only if it holds at the window's end, at the last quiet point AND at the last
    # position of the line (a line that ends by taking material back does not prove the gain)
    oc.net = min(net_end, net_last, net_final) if net_end > 0 else net_end
    oc.plies = end
    # promotions along the used part of the line
    for i, m in enumerate(moves[:end]):
        if m.promotion:
            at = m.to_square
            for z in moves[i + 1:end]:                         # taken again: then only the pawn was given, there is no new piece
                if z.to_square == at:
                    at = None
                    break
                at = z.to_square if z.from_square == at else at
            if at is not None:
                (oc.promoted if boards[i].turn == col else oc.enemy_promoted).append((chess.square_name(m.to_square), m.promotion))
    # pieces that disappeared, base -> end, promotions taken out (the pawn did not "go", it changed)
    p0, p1 = _pieces(base), _pieces(b_end)
    them = not col
    for pt in VAL:
        if pt == chess.KING:
            continue
        d_own = p0[(col, pt)] - p1[(col, pt)]
        d_them = p0[(them, pt)] - p1[(them, pt)]
        if pt == chess.PAWN:
            d_own -= len(oc.promoted)
            d_them -= len(oc.enemy_promoted)
        else:
            d_own += sum(1 for _, x in oc.promoted if x == pt)
            d_them += sum(1 for _, x in oc.enemy_promoted if x == pt)
        oc.lost += [pt] * max(0, d_own)
        oc.won += [pt] * max(0, d_them)
    return oc


def forcing_cut(fen: str, pv: list, n: int = 7, cap: int = 13) -> list:
    """The first n plies of a line, extended while the line goes on with captures, checks or promotions
    (the immediate consequence of a move, without cutting a forcing sequence in half)."""
    b = chess.Board(fen)
    out = []
    for i, u in enumerate(pv[:cap]):
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        if i >= n and not (b.is_capture(m) or b.gives_check(m) or m.promotion or b.is_check()):
            break
        out.append(u)
        b.push(m)
    return out

