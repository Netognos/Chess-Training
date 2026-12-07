"""Strategic variation analysis (WP7).

For a root position:
  1. MultiPV search -> candidate moves with their principal variations.
  2. Walk each PV; at every position record static NNUE eval, search eval,
     classical terms, observable features and probe (concept) scores.
  3. Null-move threat analysis: let the opponent move twice -> their threat line.
  4. Compute deltas vs the root, all in the ROOT side-to-move perspective.
  5. Classify each candidate: tactical / sacrifice / prevention / positional.

Perspective rule: anything 'stm-relative' at ply k is converted to the root
mover's perspective by multiplying with +1 if the side to move at ply k is the
root mover, else -1. Only *difference* concepts (us - them) and evals are
tracked, because those convert by a simple sign flip.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import chess
import numpy as np

from .analysis import Probe
from .engines import ClassicalEngine, ModernEngine, blend, sf_phase
from .features import compute_features

# thresholds (centipawns / pawns) - tune on data, see MATH.md section 5
T_TACTICAL_GAP = 150      # |search - static| after the move
T_SACRIFICE = 2.0         # material given up (pawns) within the first 3 plies
T_GAIN = 2.0              # material won by the end of the PV
T_THREAT = 75             # minimum excess pass cost (cp) => real threat being met


def phase_band(phase: int) -> str:
    """SF phase 0..128 -> 'endgame' | 'middlegame' | 'opening-ish'."""
    return "endgame" if phase < 40 else "middlegame" if phase < 100 else "opening"


def load_threat_calibration(path: str) -> dict:
    """Per phase band: median normal pass cost + required excess (calibrate_threat.py)."""
    import json
    with open(path) as fh:
        return json.load(fh)


@dataclass
class Snapshot:
    ply: int
    fen: str
    move_played: str | None
    static_cp: int                 # NNUE static, root perspective
    search_cp: int | None          # search eval, root perspective
    material: float                # root perspective (pawns)
    concepts: dict[str, float]     # root perspective


@dataclass
class LineAnalysis:
    kind: str                      # 'candidate' | 'threat'
    rank: int
    move: str
    move_san: str
    score_cp: int                  # root perspective
    mate: int | None
    snapshots: list[Snapshot] = field(default_factory=list)

    quiet_end: int = 0             # last ply that is not in the middle of an exchange/check

    def delta(self, concept: str, ply: int) -> float:
        ply = min(ply, len(self.snapshots) - 1)
        base = self.snapshots[0].concepts.get(concept, 0.0)
        # a probe can be missing at some ply when the NNUE bucket changes (captures)
        return self.snapshots[ply].concepts.get(concept, base) - base


def quiet_endpoint(board: chess.Board, moves: list[str]) -> int:
    """Index of the last 'quiet' ply of a line: the move that led there was not a
    capture, and the side to move is not in check, and the next PV move is not a
    capture. A PV cut off mid-exchange (e.g. '...bxc4' before the recapture)
    otherwise shows fake material/structure swings."""
    b = board.copy()
    quiet, flags = 0, []
    for u in moves:
        mv = chess.Move.from_uci(u)
        cap = b.is_capture(mv)
        b.push(mv)
        flags.append((cap, b.is_check()))
    for k in range(1, len(moves) + 1):
        cap, chk = flags[k - 1]
        next_cap = flags[k][0] if k < len(flags) else False
        if not cap and not chk and not next_cap:
            quiet = k
    return quiet


class VariationAnalyzer:
    def __init__(self, modern: ModernEngine, classical: ClassicalEngine | None = None,
                 probes: list[Probe] | None = None, nodes: int = 400_000,
                 step_nodes: int = 60_000, max_plies: int = 8,
                 concept_scale: dict[str, float] | None = None,
                 threat_calibration: dict | None = None):
        self.modern, self.classical = modern, classical
        self.probes = probes or []
        self.nodes, self.step_nodes, self.max_plies = nodes, step_nodes, max_plies
        self.scale = concept_scale or {}
        # without calibration every pass is compared with 0 (old behaviour, over-fires)
        self.threat_cal = threat_calibration or {}

    # -------------------------------------------------------------- snapshot
    def _snapshot(self, board: chess.Board, root_turn: chess.Color, ply: int,
                  move_played: str | None, with_search: bool) -> Snapshot:
        sign = 1 if board.turn == root_turn else -1
        fen = board.fen()
        concepts: dict[str, float] = {}
        feats = compute_features(board)
        for k, v in feats.items():
            if k.endswith("_diff"):
                concepts["feat:" + k[:-5]] = sign * v
        if self.classical is not None:
            tr = self.classical.trace(fen)
            ph = sf_phase(board)
            wsign = 1 if root_turn == chess.WHITE else -1   # terms are White-relative
            for term, v in tr.terms.items():
                b = blend(v["t_mg"], v["t_eg"], ph)
                if b is not None and term != "Total":
                    concepts["cls:" + term.lower().replace(" ", "_")] = wsign * b
        act = self.modern.activations(fen)
        for p in self.probes:
            if p.bucket is None or p.bucket == act.bucket:
                concepts["nn:" + p.concept] = sign * float(p.score(np.array(getattr(act, p.layer)))[0])
        search_cp = None
        if with_search and not board.is_game_over():
            lines = self.modern.search(fen, nodes=self.step_nodes)
            if lines:
                search_cp = sign * lines[0].score_cp_stm
        elif board.is_checkmate():
            search_cp = -sign * 10_000
        return Snapshot(ply, fen, move_played, sign * act.nnue_cp_stm, search_cp,
                        sign * feats["material_diff"], concepts)

    def _walk(self, board: chess.Board, pv: list[str], root_turn, kind, rank, score_root, mate,
              first_snapshot: Snapshot) -> LineAnalysis:
        b = board.copy()
        first = chess.Move.from_uci(pv[0])
        la = LineAnalysis(kind, rank, pv[0], b.san(first), score_root, mate, [first_snapshot])
        for i, u in enumerate(pv[: self.max_plies], start=1):
            mv = chess.Move.from_uci(u)
            if mv not in b.legal_moves:
                break
            b.push(mv)
            la.snapshots.append(self._snapshot(b, root_turn, i, u, with_search=i <= 3))
        la.quiet_end = quiet_endpoint(board, [s.move_played for s in la.snapshots[1:]])
        return la

    # ---------------------------------------------------------------- main
    def analyse(self, fen: str, multipv: int = 3, causal: bool = True, causal_nodes: int = 40_000) -> dict:
        root = chess.Board(fen)
        rt = root.turn
        root_snap = self._snapshot(root, rt, 0, None, with_search=False)
        cands = self.modern.search(fen, nodes=self.nodes, multipv=multipv)
        # with a node limit the last MultiPV iteration can be incomplete: re-rank by score
        cands.sort(key=lambda c: -c.score_cp_stm)
        for i, c in enumerate(cands, start=1):
            c.rank = i
        lines = [self._walk(root, c.pv, rt, "candidate", c.rank, c.score_cp_stm, c.mate, root_snap)
                 for c in cands]
        if lines:
            root_snap.search_cp = lines[0].score_cp

        threat = None
        if not root.is_check():
            nb = root.copy()
            nb.push(chess.Move.null())   # pass: opponent to move, ep square cleared
            t = self.modern.search(nb.fen(), nodes=self.nodes, multipv=1)
            if t:
                threat = self._walk(nb, t[0].pv, rt, "threat", 1, -t[0].score_cp_stm, t[0].mate,
                                    self._snapshot(nb, rt, 0, "pass", with_search=False))
        reasons = None
        if causal and len(lines) >= 2 and not root.is_check():
            from .causal import causal_reasons
            reasons = causal_reasons(self.modern, fen, lines[0].move, lines[1].move, nodes=causal_nodes)
        return dict(fen=fen, root=root_snap, candidates=lines, threat=threat,
                    verdicts=[self.classify(l, threat, lines[0]) for l in lines], causal=reasons)

    # ------------------------------------------------------------ classify
    def _z(self, concept: str, d: float) -> float:
        return d / self.scale.get(concept, 1.0)

    def classify(self, line: LineAnalysis, threat: LineAnalysis | None, best: LineAnalysis) -> dict:
        s = line.snapshots
        after = s[1] if len(s) > 1 else s[0]
        tags, evidence = [], {}

        # 1) static vs search gap right after the move
        if after.search_cp is not None:
            gap = after.search_cp - after.static_cp
            evidence["search_minus_static_cp"] = gap
            if abs(gap) >= T_TACTICAL_GAP:
                tags.append("tactical")
        # 2) material trajectory
        end = line.quiet_end or len(s) - 1
        evidence["quiet_end_ply"] = end
        mats = [x.material - s[0].material for x in s]
        evidence["material_path"] = mats
        if len(mats) > 1 and min(mats[1:4]) <= -T_SACRIFICE and line.score_cp >= best.score_cp - 50:
            tags.append("sacrifice")
        if mats[end] >= T_GAIN:
            tags.append("wins_material")
        if line.mate is not None and line.mate > 0:
            tags.append("mating_attack")
        # 3) prevention via null move
        protected = []
        if threat is not None:
            T = line.score_cp - threat.score_cp
            band = phase_band(sf_phase(chess.Board(s[0].fen)))
            cal = self.threat_cal.get(band, {"median_pass_cost": 0.0, "threshold_excess": T_THREAT})
            excess = T - cal["median_pass_cost"]
            evidence["threat_eval_cp"] = threat.score_cp
            evidence["pass_cost_excess_cp"] = round(excess)
            evidence["move_minus_pass_cp"] = T
            if excess >= cal["threshold_excess"]:
                tags.append("prevents_threat")
            for c in threat.snapshots[0].concepts:
                d_threat = min(x.concepts.get(c, 0) for x in threat.snapshots[1:4]) - threat.snapshots[0].concepts[c] \
                    if len(threat.snapshots) > 1 else 0.0
                d_move = line.delta(c, 3)
                if self._z(c, d_threat) <= -1.0 and self._z(c, d_move - d_threat) >= 1.0:
                    protected.append(dict(concept=c, threat_delta=d_threat, move_delta=d_move))
        # 4) positional changes (standardised), short and long horizon
        changes = []
        for c in s[0].concepts:
            d1, d3, dK = line.delta(c, 1), line.delta(c, min(3, end)), line.delta(c, end)
            z = self._z(c, dK)
            # sustained = the change is already there early and survives to the quiet end
            sustained = dK != 0 and np.sign(d3) == np.sign(dK) and abs(d3) >= 0.5 * abs(dK)
            if abs(z) >= 0.5:
                changes.append(dict(concept=c, after_move=d1, after_3=d3, end=dK, z_end=z,
                                    sustained=bool(sustained)))
        changes.sort(key=lambda r: -abs(r["z_end"]))
        if not tags:
            tags.append("positional")
        # primary reason, most concrete first
        order = ["mating_attack", "wins_material", "sacrifice", "tactical", "prevents_threat", "positional"]
        primary = next(t for t in order if t in tags)
        return dict(move=line.move, san=line.move_san, rank=line.rank, score_cp=line.score_cp,
                    primary=primary, tags=tags, evidence=evidence, key_changes=changes[:8], prevents=protected[:5])


def to_jsonable(result: dict) -> dict:
    def conv(x):
        if isinstance(x, (Snapshot, LineAnalysis)):
            return conv(asdict(x))
        if isinstance(x, dict):
            return {k: conv(v) for k, v in x.items()}
        if isinstance(x, list):
            return [conv(v) for v in x]
        if isinstance(x, (np.floating, np.integer)):
            return x.item()
        return x
    return conv(result)
