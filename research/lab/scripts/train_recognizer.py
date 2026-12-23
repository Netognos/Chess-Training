"""Train a pattern-recognition model on Lichess puzzles and compare it with the rule-based detectors.

Strategy: docs/puzzles/training-strategy.md. Steps:
  1. Data: all puzzles of the Lichess mirror EXCEPT the frozen test sets (test, test2) and the dev set.
     Labels: Lichess themes recomputed with Lichess's tagger from the known solution (motif tags do not depend
     on the evaluation, so cp is a placeholder here; advantage/equality tags are not used as targets).
  2. Input (no engine at inference except the first move, which the solver gets from Stockfish anyway):
       - position planes (12 x 64) BEFORE the move, planes AFTER the first move, from/to squares (2 x 64),
         side to move  -> 1,665 binary features
       - 101 hand-written board features of the position after the move (cu/nnue_explain features)
     Ablation: position only (no move).
  3. Models: logistic regression (one-vs-rest, SGD), MLP (256-128, early stopping), on the same inputs.
     Thresholds per theme chosen on a validation split (10% of training), never on test.
  4. Evaluation on test2 (and test): per-theme AUC/F1 vs ground truth, and agreement with the detector output that the
     solver produced for the same puzzles (Cohen's kappa), plus "hint then verify" combinations.

usage: python lab/scripts/train_recognizer.py --out ../benchmarks/recognizer
"""
import argparse
import warnings
warnings.filterwarnings("ignore")
import csv
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.linear_model import SGDClassifier  # noqa: E402
from sklearn.metrics import cohen_kappa_score, f1_score, precision_score, recall_score, roc_auc_score  # noqa: E402
from sklearn.neural_network import MLPClassifier  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

from lab.evaluator import theme_map  # noqa: E402
from lab.groundtruth import MATE_CP, themes  # noqa: E402
from lab.knowledge import KnowledgeBase  # noqa: E402
from nnue_explain.features import compute_features  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PUZ = os.path.join(HERE, "..", "..", "..", "benchmarks", "puzzles")
MOTIFS = ["fork", "pin", "skewer", "discoveredAttack", "deflection", "attraction", "hangingPiece", "sacrifice",
          "quietMove", "defensiveMove", "trappedPiece", "backRankMate", "mate", "advancedPawn", "intermezzo",
          "capturingDefender", "doubleCheck", "xRayAttack", "clearance", "interference"]


def planes(b: chess.Board) -> np.ndarray:
    """12 x 64 piece planes from the side to move's point of view (board flipped for Black)."""
    x = np.zeros((12, 64), dtype=np.uint8)
    us = b.turn
    for sq, p in b.piece_map().items():
        s = sq if us == chess.WHITE else chess.square_mirror(sq)
        x[(0 if p.color == us else 6) + p.piece_type - 1, s] = 1
    return x.ravel()


def encode(fen: str, first: str, with_move: bool = True) -> tuple[np.ndarray, np.ndarray]:
    b = chess.Board(fen)
    m = chess.Move.from_uci(first)
    us = b.turn
    mir = (lambda s: s) if us == chess.WHITE else chess.square_mirror
    before = planes(b)
    if not with_move:
        f = compute_features(b)
        return np.concatenate([before, [1]]).astype(np.float32), np.array([f[k] for k in sorted(f)], dtype=np.float32)
    a = b.copy()
    a.push(m)
    after = np.zeros(768, dtype=np.uint8)
    for sq, p in a.piece_map().items():   # keep the mover's point of view
        after[((0 if p.color == us else 6) + p.piece_type - 1) * 64 + mir(sq)] = 1
    ft = np.zeros(128, dtype=np.uint8)
    ft[mir(m.from_square)] = 1
    ft[64 + mir(m.to_square)] = 1
    extra = [float(b.is_capture(m)), float(b.gives_check(m)), float(m.promotion is not None)]
    f = compute_features(a)
    return (np.concatenate([before, after, ft, extra]).astype(np.float32),
            np.array([f[k] for k in sorted(f)], dtype=np.float32))


def load_training(csv_path, exclude, cache):
    if os.path.exists(cache):
        return [json.loads(l) for l in open(cache)]
    rows = [r for r in csv.reader(open(csv_path)) if len(r) >= 4 and r[0] not in exclude]
    out = []
    with open(cache, "w") as fh:
        for pid, fen, moves, rating in rows:
            mv = moves.split()
            b = chess.Board(fen)
            b.push(chess.Move.from_uci(mv[0]))
            end = b.copy()
            for u in mv[1:]:
                end.push(chess.Move.from_uci(u))
            # cp only decides advantage/crushing/equality, which are not targets here
            tg = themes(pid, fen, mv, MATE_CP if end.is_checkmate() else 500)
            it = dict(id=pid, fen=b.fen(), first=mv[1], rest=mv[2:], rating=int(rating), gt_themes=tg)
            out.append(it)
            fh.write(json.dumps(it) + "\n")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=os.path.join(HERE, "..", "..", "data", "puzzles.csv"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=11)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rng = random.Random(a.seed)
    frozen = {}
    for s in ("test", "test2", "dev"):
        frozen[s] = [json.loads(l) for l in open(os.path.join(PUZ, f"{s}.jsonl"))]
    exclude = {p["id"] for s in frozen.values() for p in s}
    t0 = time.time()
    train = load_training(a.csv, exclude, os.path.join(a.out, "train_labels.jsonl"))
    print("training puzzles", len(train), "labelled in", round(time.time() - t0), "s", flush=True)
    rng.shuffle(train)
    nval = len(train) // 10
    val, fit = train[:nval], train[nval:]
    labels = [m for m in MOTIFS if sum(m in p["gt_themes"] for p in fit) >= 150]
    print("labels", labels, flush=True)

    def XY(items, with_move=True, first_key="first"):
        P, H = zip(*[encode(p["fen"], p[first_key] if first_key in p else p["solution"][0], with_move) for p in items])
        Y = np.array([[m in p["gt_themes"] for m in labels] for p in items], dtype=int)
        return np.array(P), np.array(H), Y

    report = dict(n_fit=len(fit), n_val=len(val), labels=labels,
                  label_counts={m: int(sum(m in p["gt_themes"] for p in fit)) for m in labels}, results={})
    t1 = time.time()
    data = {}
    for variant, wm in (("position+move", True), ("position only", False)):
        Pf, Hf, Yf = XY(fit, wm)
        Pv, Hv, Yv = XY(val, wm)
        tests = {s: XY(frozen[s], wm) for s in ("test2", "test")}
        data[variant] = (Pf, Hf, Yf, Pv, Hv, Yv, tests)
    report["encode_s"] = round(time.time() - t1, 1)
    print("encoded", report["encode_s"], "s", flush=True)

    preds = {}
    for variant, (Pf, Hf, Yf, Pv, Hv, Yv, tests) in data.items():
        sc = StandardScaler().fit(Hf)
        Xf = np.hstack([Pf, sc.transform(Hf)])
        Xv = np.hstack([Pv, sc.transform(Hv)])
        Xt = {s: np.hstack([t[0], sc.transform(t[1])]) for s, t in tests.items()}
        models = {"logistic": None, "mlp": None}
        for mname in models:
            t2 = time.time()
            if mname == "logistic":
                probs_v, probs_t = np.zeros(Yv.shape), {s: np.zeros(tests[s][2].shape) for s in tests}
                for j in range(len(labels)):
                    clf = SGDClassifier(loss="log_loss", alpha=1e-4, class_weight="balanced", max_iter=30, tol=1e-4, random_state=a.seed).fit(Xf, Yf[:, j])
                    probs_v[:, j] = clf.predict_proba(Xv)[:, 1]
                    for s in tests:
                        probs_t[s][:, j] = clf.predict_proba(Xt[s])[:, 1]
            else:
                clf = MLPClassifier(hidden_layer_sizes=(256, 128), early_stopping=True, max_iter=60,
                                    random_state=a.seed, alpha=1e-4).fit(Xf, Yf)
                probs_v = clf.predict_proba(Xv)
                probs_t = {s: clf.predict_proba(Xt[s]) for s in tests}
            train_s = round(time.time() - t2, 1)
            # thresholds chosen on validation (max F1), never on test
            thr = []
            for j in range(len(labels)):
                best = max(np.linspace(0.05, 0.95, 19), key=lambda t: f1_score(Yv[:, j], probs_v[:, j] >= t, zero_division=0))
                thr.append(float(best))
            res = dict(train_s=train_s, thresholds=dict(zip(labels, thr)), val={}, test2={}, test={})
            for j, m in enumerate(labels):
                res["val"][m] = dict(auc=round(float(roc_auc_score(Yv[:, j], probs_v[:, j])), 3) if Yv[:, j].sum() else None,
                                     f1=round(float(f1_score(Yv[:, j], probs_v[:, j] >= thr[j], zero_division=0)), 3))
                for s in tests:
                    Y = tests[s][2]
                    pr = probs_t[s][:, j]
                    res[s][m] = dict(n_pos=int(Y[:, j].sum()),
                                     auc=round(float(roc_auc_score(Y[:, j], pr)), 3) if 0 < Y[:, j].sum() < len(Y) else None,
                                     f1=round(float(f1_score(Y[:, j], pr >= thr[j], zero_division=0)), 3),
                                     precision=round(float(precision_score(Y[:, j], pr >= thr[j], zero_division=0)), 3),
                                     recall=round(float(recall_score(Y[:, j], pr >= thr[j], zero_division=0)), 3))
            report["results"][f"{variant} / {mname}"] = res
            preds[(variant, mname)] = {s: (probs_t[s] >= np.array(thr)).astype(int) for s in tests}
            preds[(variant, mname)]["val"] = (probs_v >= np.array(thr)).astype(int)
            preds[(variant, mname)]["val_y"] = Yv
            mf = [v["f1"] for v in res["test2"].values()]
            print(variant, mname, "train", train_s, "s; test2 macro-F1", round(float(np.mean(mf)), 3), flush=True)

    # ---------------------------------------------------------------- comparison with the rule-based detectors
    kb = KnowledgeBase.load()
    tmap = theme_map(kb)
    comp = {}
    best_key = max(preds, key=lambda k: np.mean([v["f1"] for v in report["results"][f"{k[0]} / {k[1]}"]["test2"].values()]))
    report["best_model"] = f"{best_key[0]} / {best_key[1]}"
    for s in ("test2", "test"):
        sol = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(PUZ, f"solver_{s}.jsonl"))}
        items = frozen[s]
        P = preds[best_key][s]
        Y = data[best_key[0]][6][s][2]
        per = {}
        for j, m in enumerate(labels):
            # most specific concept for each theme (mating-attack also lists backRankMate etc.)
            concepts = {"backRankMate": {"back-rank"}, "advancedPawn": {"promotion-tactic"}}.get(m, tmap.get(m, set()))
            if not concepts:
                continue
            D = np.array([bool(set(sol[p["id"]]["motifs"]) & concepts) for p in items], dtype=int)
            M, G = P[:, j], Y[:, j]
            both = np.maximum(M, D)
            verify = M & D
            f = lambda pred: round(float(f1_score(G, pred, zero_division=0)), 3)  # noqa: E731
            per[m] = dict(n_true=int(G.sum()), model_pos=int(M.sum()), detector_pos=int(D.sum()),
                          agree=round(float((M == D).mean()), 3),
                          kappa_model_detector=round(float(cohen_kappa_score(M, D)), 3) if (M.any() or D.any()) else None,
                          f1_model=f(M), f1_detector=f(D), f1_union=f(both), f1_hint_then_verify=f(verify),
                          only_model_correct=int(((M == 1) & (D == 0) & (G == 1)).sum()),
                          only_detector_correct=int(((M == 0) & (D == 1) & (G == 1)).sum()),
                          both_wrong_positive=int(((M == 1) & (D == 1) & (G == 0)).sum()))
        comp[s] = per
    # larger sample: detectors applied to the KNOWN solution line of the validation puzzles (no engine needed).
    # This asks "given the right line, do the detectors see the same pattern as the model?"
    from lab.concepts import detect_tactics
    Pv_, Yv_ = preds[best_key]["val"], preds[best_key]["val_y"]
    per = {}
    det_sets = []
    for p in val:
        line = [p["first"]] + p.get("rest", [])
        det_sets.append({e.concept for e in detect_tactics(chess.Board(p["fen"]), line)})
    for j, m in enumerate(labels):
        concepts = {"backRankMate": {"back-rank"}, "advancedPawn": {"promotion-tactic"}}.get(m, tmap.get(m, set()))
        if not concepts:
            continue
        D = np.array([bool(ds & concepts) for ds in det_sets], dtype=int)
        M, G = Pv_[:, j], Yv_[:, j]
        f = lambda pred: round(float(f1_score(G, pred, zero_division=0)), 3)  # noqa: E731
        per[m] = dict(n_true=int(G.sum()), model_pos=int(M.sum()), detector_pos=int(D.sum()),
                      kappa_model_detector=round(float(cohen_kappa_score(M, D)), 3) if (M.any() or D.any()) else None,
                      f1_model=f(M), f1_detector=f(D), f1_union=f(np.maximum(M, D)), f1_hint_then_verify=f(M & D),
                      precision_detector=round(float(precision_score(G, D, zero_division=0)), 3),
                      precision_hint_then_verify=round(float(precision_score(G, M & D, zero_division=0)), 3),
                      only_model_correct=int(((M == 1) & (D == 0) & (G == 1)).sum()),
                      only_detector_correct=int(((M == 0) & (D == 1) & (G == 1)).sum()))
    comp["validation_solution_line"] = per
    report["model_vs_detectors"] = comp
    json.dump(report, open(os.path.join(a.out, "report.json"), "w"), indent=1)
    print(json.dumps(comp["test2"], indent=1))


if __name__ == "__main__":
    main()
