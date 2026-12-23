"""Puzzle test without search: (1) does the system UNDERSTAND the known solution, and (2) how often does the
information it gathers (no engine) point at the right PIECE to move?

(1) Understanding: the concept detectors run on the KNOWN solution line; hit = a detected concept matches one of the
    puzzle's Lichess motif themes (same mapping as the benchmark evaluator). No engine involved.
(2) Piece to move, three predictors, none uses an engine:
    cues    : static rule score per legal move (mate in one, safe captures, checks, promotions, attacks on two loose /
              bigger units, rescuing an attacked unit, one-ply detector hits, minus hanging the mover)
    learned : MLP on piece planes -> from-square (trained on the 23,875 training puzzles, test sets excluded)
    both    : cues rank + learned rank
    Baseline: a random piece that has a legal move.
Evaluated on test2 and test (300 each), by rating band.
usage: python lab/scripts/piece_to_move.py --out ../benchmarks/piece_to_move.json
"""
import argparse
import json
import os
import sys
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.neural_network import MLPClassifier  # noqa: E402

from lab import concepts as C  # noqa: E402
from lab.evaluator import NON_MOTIF, theme_map  # noqa: E402
from lab.knowledge import KnowledgeBase  # noqa: E402

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..", "benchmarks")
V = C.VAL


def defended(b, sq, color):
    return b.is_attacked_by(color, sq)


def cue_score(b: chess.Board, m: chess.Move) -> tuple[float, list[str]]:
    us, them = b.turn, not b.turn
    mover = b.piece_type_at(m.from_square)
    why, s = [], 0.0
    a = b.copy()
    a.push(m)
    if a.is_checkmate():
        return 1000, ["mate in one"]
    to_attacked = a.is_attacked_by(them, m.to_square)
    to_defended = a.is_attacked_by(us, m.to_square)
    if b.is_capture(m):
        cap = b.piece_type_at(m.to_square) or chess.PAWN
        gain = V[cap] - (V[mover] if to_attacked else 0)
        if gain > 0:
            s += 10 * gain
            why.append("safe capture" if not to_attacked else "capture of a bigger unit")
    if a.is_check():
        s += 3
        why.append("check")
    if m.promotion:
        s += 8
        why.append("promotion")
    # attacks on loose or bigger units after the move
    hits = [sq for sq in a.attacks(m.to_square) if a.color_at(sq) == them and a.piece_type_at(sq) != chess.KING
            and (not defended(a, sq, them) or V[a.piece_type_at(sq)] > V[mover])]
    if len(hits) + (1 if a.is_check() else 0) >= 2 and not (to_attacked and not to_defended):
        s += 6
        why.append("double attack")
    # rescuing an attacked unit
    att_lower = any(V[b.piece_type_at(x)] < V[mover] for x in b.attackers(them, m.from_square)) if mover != chess.KING else False
    if mover != chess.KING and (att_lower or (b.is_attacked_by(them, m.from_square) and not defended(b, m.from_square, us))):
        if not to_attacked:
            s += 2 * V[mover]
            why.append("rescues an attacked unit")
    # hanging the mover
    if mover != chess.KING and to_attacked and not to_defended and not b.is_capture(m) and not a.is_check():
        s -= 3 * V[mover]
    try:
        for e in C.detect_tactics(b, [m.uci()]):
            if e.concept not in ("quiet-move",):
                s += 4
                why.append(e.concept)
    except Exception:  # noqa: BLE001
        pass
    return s, why


def planes(b):
    x = np.zeros((12, 64), dtype=np.float32)
    us = b.turn
    for sq, p in b.piece_map().items():
        s = sq if us == chess.WHITE else chess.square_mirror(sq)
        x[(0 if p.color == us else 6) + p.piece_type - 1, s] = 1
    return x.ravel()


def mir(b, sq):
    return sq if b.turn == chess.WHITE else chess.square_mirror(sq)


def band(r):
    for lo, hi in ((400, 800), (800, 1200), (1200, 1600), (1600, 2000), (2000, 2400), (2400, 3400)):
        if lo <= r < hi:
            return f"{lo}-{hi if hi < 3400 else 3200}"
    return "other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    kb = KnowledgeBase.load()
    tmap = theme_map(kb)
    train = [json.loads(l) for l in open(os.path.join(ROOT, "recognizer", "train_labels.jsonl"))]
    Xtr = np.array([planes(chess.Board(p["fen"])) for p in train])
    ytr = np.array([mir(chess.Board(p["fen"]), chess.Move.from_uci(p["first"]).from_square) for p in train])
    clf = MLPClassifier(hidden_layer_sizes=(512, 256), max_iter=60, early_stopping=True, random_state=0).fit(Xtr, ytr)
    report = {}
    for name in ("test2", "test"):
        P = [json.loads(l) for l in open(os.path.join(ROOT, "puzzles", f"{name}.jsonl"))]
        rows = []
        for p in P:
            b = chess.Board(p["fen"])
            sol = [chess.Move.from_uci(u) for u in p["solution"]]
            right = sol[0]
            movable = sorted({m.from_square for m in b.legal_moves})
            # cues
            sc = {m: cue_score(b, m) for m in b.legal_moves}
            ranked = sorted(sc, key=lambda m: -sc[m][0])
            piece_rank_cue = []
            for m in ranked:
                if m.from_square not in piece_rank_cue:
                    piece_rank_cue.append(m.from_square)
            # learned
            pr = clf.predict_proba(planes(b)[None])[0]
            cls = list(clf.classes_)
            lp = {sq: (pr[cls.index(mir(b, sq))] if mir(b, sq) in cls else 0.0) for sq in movable}
            piece_rank_ml = sorted(movable, key=lambda sq: -lp[sq])
            both = sorted(movable, key=lambda sq: piece_rank_cue.index(sq) + piece_rank_ml.index(sq))
            # understanding of the known line
            line = [m.uci() for m in sol]
            det = {e.concept for e in C.detect_tactics(b, line)}
            gt = [t for t in p["gt_themes"] if t not in NON_MOTIF and t in tmap]
            mapped = set().union(*[tmap[t] for t in gt]) if gt else set()
            rows.append(dict(
                band=band(p["rating"]), n_movable=len(movable), mate=p.get("mate", False),
                cue_piece1=piece_rank_cue[0] == right.from_square, cue_piece3=right.from_square in piece_rank_cue[:3],
                cue_move1=ranked[0] == right, cue_why=sc[ranked[0]][1],
                ml_piece1=piece_rank_ml[0] == right.from_square, ml_piece3=right.from_square in piece_rank_ml[:3],
                both_piece1=both[0] == right.from_square, both_piece3=right.from_square in both[:3],
                understood=(bool(det & mapped)) if mapped else None))
        def agg(rs):
            n = len(rs)
            u = [r["understood"] for r in rs if r["understood"] is not None]
            return dict(n=n,
                        random_piece=round(float(np.mean([1 / r["n_movable"] for r in rs])), 3),
                        cues_piece_top1=round(float(np.mean([r["cue_piece1"] for r in rs])), 3),
                        cues_piece_top3=round(float(np.mean([r["cue_piece3"] for r in rs])), 3),
                        cues_exact_move=round(float(np.mean([r["cue_move1"] for r in rs])), 3),
                        learned_piece_top1=round(float(np.mean([r["ml_piece1"] for r in rs])), 3),
                        learned_piece_top3=round(float(np.mean([r["ml_piece3"] for r in rs])), 3),
                        both_piece_top1=round(float(np.mean([r["both_piece1"] for r in rs])), 3),
                        both_piece_top3=round(float(np.mean([r["both_piece3"] for r in rs])), 3),
                        understood_known_line=round(float(np.mean(u)), 3) if u else None, n_with_motif=len(u))
        bands = sorted({r["band"] for r in rows}, key=lambda x: int(x.split("-")[0]) if x[0].isdigit() else 9999)
        report[name] = dict(overall=agg(rows), non_mate=agg([r for r in rows if not r["mate"]]),
                            by_band={bd: agg([r for r in rows if r["band"] == bd]) for bd in bands})
    json.dump(report, open(a.out, "w"), indent=1)
    for name, r in report.items():
        print(name, json.dumps(r["overall"]))
        print("  non-mate", json.dumps(r["non_mate"]))
        for bd, x in r["by_band"].items():
            print("  ", bd, x["n"], "cue1", x["cues_piece_top1"], "ml1", x["learned_piece_top1"], "both1",
                  x["both_piece_top1"], "both3", x["both_piece_top3"], "rand", x["random_piece"], "und", x["understood_known_line"])


if __name__ == "__main__":
    main()
