"""Contextual piece values: what a piece, a pair of pieces or a trade is worth in THIS position.

The scale problem (and why this module looks the way it does)
------------------------------------------------------------
Since Stockfish 15.1 the printed centipawn score is scaled to winning chances: cp = 100 * v / a(m), where v is the
internal evaluation and a(m) depends on the material m on the board (Stockfish's WDL model, uci.cpp). Consequences:

* centipawn differences are not additive in material: taking one piece off a level board moves the printed score by
  4-9 "pawns", taking two off does not double it (a first version of this module found a false "negative synergy"
  of about 3 pawns for every pair of pieces because of this);
* expected score (WDL) saturates: once a side is clearly winning every further piece reads as worth 0.

So values are measured in Stockfish's internal units, recovered as v = cp * a(m) / 100 and expressed in internal
pawns (v / 208, Stockfish's pawn value). That scale is close to additive in material. The model constants were
checked against the engine's own WDL output (research/scripts/piece_value_tests.py, model_check). Expected score
from the same model is reported next to it for trades, because "who wants this trade" is about winning chances.

Measures (owner's or trader's point of view, internal pawns):

    value(A)                  V(now) - V(without A)
    value(A | X gone)         V(without X) - V(without X and A)
    synergy(A, B; control C)  value(A | C gone) - value(A | B gone), C = another piece of B's side with B's nominal
                              value. > 0: A is worth more while B is on the board (they work together).
    trade(a, b)               V(without a and b) - V(now), and the same in expected score. > 0: this side wants it.

Each value is computed at two node counts; a difference above UNSTABLE marks it as unstable.
Limits: removing a piece is not a chess move, so a value includes everything the piece does right now (defending,
blocking, being en prise). A hanging piece is worth little to its owner in this position, which is correct here.
"""
from __future__ import annotations

import itertools
import math

import chess

from .engine import EnginePool

NOMINAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
NAME = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen"}
UNSTABLE = 0.4          # internal pawns
PAWN_INTERNAL = 208     # Stockfish 17 PawnValue
MATE_PAWNS = 20.0
WDL_A = [-37.45051876, 121.19101539, -132.78783573, 420.70576692]
WDL_B = [90.26261072, -137.26549898, 71.10130540, 51.35259597]


def wdl_params(b: chess.Board) -> tuple[float, float]:
    """Stockfish 17 win-rate model parameters a, b for the material on the board."""
    mat = sum(len(b.pieces(pt, c)) * v for pt, v in ((1, 1), (2, 3), (3, 3), (4, 5), (5, 9)) for c in (True, False))
    m = min(max(mat, 17), 78) / 58.0
    a = ((WDL_A[0] * m + WDL_A[1]) * m + WDL_A[2]) * m + WDL_A[3]
    bb = ((WDL_B[0] * m + WDL_B[1]) * m + WDL_B[2]) * m + WDL_B[3]
    return a, bb


def internal_pawns(b: chess.Board, cp: int | None, mate: int | None) -> float:
    """Side-to-move score in internal pawns (additive in material)."""
    if mate is not None:
        return MATE_PAWNS if mate > 0 else -MATE_PAWNS
    a, _ = wdl_params(b)
    return max(-MATE_PAWNS, min(MATE_PAWNS, cp * a / 100 / PAWN_INTERNAL))


def expected_score(b: chess.Board, cp: int | None, mate: int | None) -> float:
    """Side-to-move expected score 0-100 from the same model."""
    if mate is not None:
        return 100.0 if mate > 0 else 0.0
    a, bb = wdl_params(b)
    v = cp * a / 100
    w = 1 / (1 + math.exp((a - v) / bb))
    lo = 1 / (1 + math.exp((a + v) / bb))
    return 100 * (w + (1 - w - lo) / 2)


def without(b: chess.Board, squares: list[int]) -> chess.Board | None:
    x = b.copy(stack=False)
    for s in squares:
        x.remove_piece_at(s)
    x.castling_rights &= x.clean_castling_rights()
    x.ep_square = None
    return x if x.is_valid() else None


def label(b: chess.Board, sq: int) -> str:
    p = b.piece_at(sq)
    return f"{'White' if p.color else 'Black'} {NAME[p.piece_type]} {chess.square_name(sq)}"


class Evaluator:
    """White-POV internal pawns and expected score at two node counts, via the cached engine pool."""

    def __init__(self, pool: EnginePool, nodes=(200_000, 600_000)):
        self.pool, self.nodes = pool, nodes
        self.cache: dict[str, tuple] = {}

    def prefetch(self, boards):
        todo = sorted({x.fen() for x in boards if x is not None and x.fen() not in self.cache})
        if not todo:
            return
        res = [self.pool.analyse(todo, nodes=n) for n in self.nodes]
        for i, f in enumerate(todo):
            bd = chess.Board(f)
            sgn = 1 if bd.turn == chess.WHITE else -1
            vals = []
            for r in (res[0][i], res[1][i]):
                if bd.is_checkmate():
                    v, e = -MATE_PAWNS, 0.0
                elif not r.best:
                    v, e = 0.0, 50.0
                else:
                    v, e = internal_pawns(bd, r.best.cp, r.best.mate), expected_score(bd, r.best.cp, r.best.mate)
                vals.append((sgn * v, e if sgn > 0 else 100 - e))
            self.cache[f] = tuple(vals)

    def both(self, b: chess.Board):
        self.prefetch([b])
        return self.cache[b.fen()]           # ((v_short, e_short), (v_long, e_long)), White POV


class PieceValues:
    def __init__(self, ev: Evaluator, b: chess.Board):
        self.ev, self.b = ev, b

    def warm(self, max_removed: int = 2):
        """Search every board the report needs in one batch (both engine workers busy)."""
        ps = self.pieces()
        boards = [self.b] + [without(self.b, [s]) for s in ps]
        if max_removed >= 2:
            boards += [without(self.b, list(c)) for c in itertools.combinations(ps, 2)]
        self.ev.prefetch(boards)

    def E(self, squares: tuple[int, ...] = ()):
        """((v_short, v_long), (e_short, e_long)) White POV, or None for an illegal board."""
        x = without(self.b, list(squares)) if squares else self.b
        if x is None:
            return None
        (vs, es), (vl, el) = self.ev.both(x)
        return (vs, vl), (es, el)

    @staticmethod
    def _signed(color, v):
        return v if color == chess.WHITE else -v

    def _delta(self, owner, base_sq, more_sq):
        """owner's E with base_sq removed minus with base_sq + more_sq removed."""
        a, c = self.E(tuple(base_sq)), self.E(tuple(base_sq) + tuple(more_sq))
        if a is None or c is None:
            return None
        hi, lo = self._signed(owner, a[0][1] - c[0][1]), self._signed(owner, a[0][0] - c[0][0])
        return dict(v=round(hi, 2), v_short=round(lo, 2), unstable=abs(hi - lo) > UNSTABLE)

    def pieces(self, color=None):
        return [s for s, p in self.b.piece_map().items() if p.piece_type not in (chess.KING, chess.PAWN)
                and (color is None or p.color == color)]

    def value(self, sq: int, gone: tuple[int, ...] = ()) -> dict | None:
        return self._delta(self.b.color_at(sq), gone, (sq,))

    def synergy(self, a: int, b: int, control: int | None = None) -> dict | None:
        """value(a | control gone) - value(a | b gone). Control: same side and nominal value as b."""
        col = self.b.color_at(b)
        if control is None:
            cands = [s for s in self.pieces(col) if s not in (a, b)
                     and NOMINAL[self.b.piece_type_at(s)] == NOMINAL[self.b.piece_type_at(b)]]
            if not cands:
                return None
            control = cands[0]
        vb, vc = self.value(a, (b,)), self.value(a, (control,))
        if vb is None or vc is None:
            return None
        s = round(vc["v"] - vb["v"], 2)
        s_short = round(vc["v_short"] - vb["v_short"], 2)
        return dict(a=label(self.b, a), b=label(self.b, b), control=label(self.b, control), synergy=s,
                    value_a_with_b=vc["v"], value_a_without_b=vb["v"], unstable=abs(s - s_short) > UNSTABLE)

    def trade(self, give: int, get: int) -> dict | None:
        col = self.b.color_at(give)
        now, aft = self.E(), self.E((give, get))
        if aft is None:
            return None
        hi, lo = self._signed(col, aft[0][1] - now[0][1]), self._signed(col, aft[0][0] - now[0][0])
        de = self._signed(col, aft[1][1] - now[1][1])
        return dict(give=label(self.b, give), get=label(self.b, get), gain=round(hi, 2), gain_expected=round(de, 1),
                    nominal_gain=NOMINAL[self.b.piece_type_at(get)] - NOMINAL[self.b.piece_type_at(give)],
                    unstable=abs(hi - lo) > UNSTABLE)

    def tactical(self) -> str | None:
        """Is a tactic in progress (a capture or check in the first two moves of the engine's line)? Then values
        describe what the tactic depends on, not the lasting worth of the pieces."""
        r = self.ev.pool.analyse([self.b.fen()], nodes=self.ev.nodes[0])[0]
        if not (r.best and r.best.pv):
            return None
        x = self.b.copy(stack=False)
        for u in r.best.pv[:2]:
            m = chess.Move.from_uci(u)
            if x.is_capture(m) or x.gives_check(m):
                return f"the engine's line starts with {x.san(m)}"
            x.push(m)
        return None

    def report(self) -> dict:
        self.warm()
        singles = {label(self.b, s): self.value(s) for s in self.pieces()}
        syn = {}
        for col in (chess.WHITE, chess.BLACK):
            out = []
            for a, c in itertools.permutations(self.pieces(col), 2):
                r = self.synergy(a, c)
                if r:
                    out.append(r)
            syn["white" if col else "black"] = sorted(out, key=lambda d: -abs(d["synergy"]))
        trades = {}
        for col in (chess.WHITE, chess.BLACK):
            ts = [self.trade(a, c) for a in self.pieces(col) for c in self.pieces(not col)]
            trades["white" if col else "black"] = sorted([t for t in ts if t], key=lambda d: -d["gain"])
        now = self.E()
        # per-position scale: internal pawns per nominal point, so values can be shown on the usual 3/3/5/9 scale
        ok = {k: v for k, v in singles.items() if v}
        nom = sum(NOMINAL[self.b.piece_type_at(chess.parse_square(k.split()[-1]))] for k in ok)
        scale = (sum(v["v"] for v in ok.values()) / nom) if nom else 1.0
        for k, v in ok.items():
            v["scaled"] = round(v["v"] / scale, 1) if scale > 0 else None
        return dict(V_white=round(now[0][1], 2), E_white=round(now[1][1], 1), scale=round(scale, 2),
                    tactical=self.tactical(),
                    singles=singles, synergy=syn, trades=trades)


NOISE = 1.0     # internal pawns: colour-flip differences reach 0.8 at 600k/1.8M nodes


def describe(rep: dict) -> str:
    """Plain sentences from a report; only differences clearly above the measured noise."""
    s = []
    sc = rep.get("scale") or 1.0
    if rep.get("tactical"):
        s.append(f"A tactic is in progress ({rep['tactical']}), so these values show what the tactic depends on, "
                 f"not the lasting worth of the pieces.")
    by_type: dict[tuple[str, str], list] = {}
    for name, v in rep["singles"].items():
        if v and not v["unstable"]:
            side, typ, sq = name.split()
            by_type.setdefault((side, typ), []).append((sq, v["v"], v.get("scaled")))
    for (side, typ), xs in by_type.items():
        if len(xs) == 2 and abs(xs[0][1] - xs[1][1]) >= NOISE:
            hi, lo = sorted(xs, key=lambda t: -t[1])
            s.append(f"{side}'s {typ}s are not equal here: on the usual scale (bishop = 3) the {typ} on {hi[0]} is "
                     f"worth about {hi[2]:.1f} and the one on {lo[0]} about {lo[2]:.1f}.")
    for side, xs in rep["synergy"].items():
        for d in xs[:1]:
            if not d["unstable"] and abs(d["synergy"]) >= NOISE:
                kind = "works together with" if d["synergy"] > 0 else "does the same job as"
                s.append(f"The {d['a']} {kind} the {d['b']}: it is worth about {d['value_a_with_b'] / sc:.1f} with it "
                         f"and {d['value_a_without_b'] / sc:.1f} without it (control: losing the "
                         f"{d['control'].split(' ', 1)[1]} instead).")
    for side, ts in ([] if rep.get("tactical") else rep["trades"].items()):
        even = [t for t in ts if t["nominal_gain"] == 0 and not t["unstable"] and t["gain"] >= NOISE]
        if even:
            t = even[0]
            s.append(f"{side.capitalize()} would welcome trading the {t['give'].split(' ', 1)[1]} for the "
                     f"{t['get']} (about {t['gain'] / sc:+.1f} on the usual scale"
                     + (f", {t['gain_expected']:+.0f} points of expected score" if abs(t["gain_expected"]) >= 2 else "")
                     + ").")
    return " ".join(s)
