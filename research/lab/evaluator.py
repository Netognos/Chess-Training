"""Component B of the puzzle benchmark: an independent evaluator.

It receives the puzzle (with the Lichess solution and the ground-truth themes recomputed by Lichess's
tagger) and the solver's output, separately. It never changes the solver's answer.

Scores per puzzle:
  exact          : the solver's own moves equal the solution's own moves (puzzle length)
  first_ok       : the solver's first move equals the solution's first move
  valid          : first_ok, or an alternative that a deeper engine search rates as good as the solution
                   (both mate, or within 100 cp, or both >= +600 for a "crushing" puzzle)
  objective_ok   : the solver's stated goal matches the ground truth (mate / advantage / equality)
  motif_hit      : at least one solver motif matches a ground-truth motif theme (via the knowledge base)
  motif_precision/recall over motif themes
  unsupported    : solver motifs that the ground truth does not contain (an upper bound on hallucinations;
                   the Lichess tagger misses some motifs, so a manual sample estimates the real rate)
  understood     : valid AND objective_ok AND (motif_hit OR the puzzle has no motif theme)
"""
from __future__ import annotations

import chess

from cu.engine import EnginePool
from lab.knowledge import KnowledgeBase

NON_MOTIF = {"advantage", "crushing", "equality", "short", "long", "veryLong", "oneMove", "kingsideAttack",
             "queensideAttack", "pawnEndgame", "rookEndgame", "bishopEndgame", "knightEndgame", "queenEndgame",
             "queenRookEndgame", "mateIn1", "mateIn2", "mateIn3", "mateIn4", "mateIn5", "master", "masterVsMaster",
             "superGM", "opening", "middlegame", "endgame", "collinearMove", "castling", "enPassant",
             "underPromotion", "exposedKing", "attackingF2F7"}


def theme_map(kb: KnowledgeBase) -> dict[str, set[str]]:
    m: dict[str, set[str]] = {}
    for c in kb.concepts.values():
        for t in c.get("lichess_themes") or []:
            m.setdefault(t, set()).add(c["id"])
    return m


def gt_objective(themes: list[str]) -> str:
    if "mate" in themes:
        return "mate"
    if "equality" in themes:
        return "equality"
    return "advantage"


def solver_objective(obj: str) -> str:
    return {"mate": "mate", "win material": "advantage", "promote": "advantage",
            "gain a decisive advantage": "advantage", "hold the balance": "equality",
            "regain material to equalise": "equality"}.get(obj, "other")


def evaluate(pool: EnginePool, kb: KnowledgeBase, puzzle: dict, sol: dict, tmap: dict | None = None,
             nodes: int = 2_000_000) -> dict:
    tmap = tmap or theme_map(kb)
    gt = puzzle["gt_themes"]
    gt_motif_themes = [t for t in gt if t not in NON_MOTIF]
    gt_concepts = set()
    for t in gt_motif_themes:
        gt_concepts |= tmap.get(t, set())
    ours = set(sol.get("motifs") or [])
    sol_line = sol.get("line_uci") or []
    truth = puzzle["solution"]
    own_truth = truth[0::2]
    own_sol = sol_line[0::2][:len(own_truth)]
    exact = own_sol == own_truth
    first_ok = bool(sol_line) and sol_line[0] == truth[0]
    valid = first_ok
    alt = None
    if not first_ok and sol_line:
        r = pool.analyse([_after(puzzle["fen"], sol_line[0])], nodes=nodes)[0]
        r2 = pool.analyse([_after(puzzle["fen"], truth[0])], nodes=nodes)[0]
        v_sol = -r.best.value if r.best else _terminal(puzzle["fen"], sol_line[0])
        v_true = -r2.best.value if r2.best else _terminal(puzzle["fen"], truth[0])
        mate_both = v_sol >= 9000 and v_true >= 9000
        valid = mate_both or (v_true - v_sol <= 100) or (v_sol >= 600 and v_true >= 600 and gt_objective(gt) != "mate")
        alt = dict(v_solver=v_sol, v_solution=v_true)
    obj_ok = solver_objective(sol.get("objective", "")) == gt_objective(gt)
    hit = bool(ours & gt_concepts)
    precision = len(ours & gt_concepts) / len(ours) if ours else None
    recall = len(ours & gt_concepts) / len(gt_concepts) if gt_concepts else None
    unsupported = sorted(ours - gt_concepts)
    understood = valid and obj_ok and (hit or not gt_concepts)
    return dict(id=puzzle["id"], band=puzzle["band"], rating=puzzle["rating"], exact=exact, first_ok=first_ok,
                valid=valid, alternative=alt, objective_ok=obj_ok, gt_objective=gt_objective(gt),
                solver_objective=sol.get("objective"), motif_hit=hit, motif_precision=precision, motif_recall=recall,
                gt_motifs=sorted(gt_concepts), gt_themes=gt, solver_motifs=sorted(ours), unsupported=unsupported,
                has_gt_motif=bool(gt_concepts), understood=understood)


def _after(fen: str, uci: str) -> str:
    b = chess.Board(fen)
    b.push(chess.Move.from_uci(uci))
    return b.fen()


def _terminal(fen: str, uci: str) -> int:
    b = chess.Board(fen)
    b.push(chess.Move.from_uci(uci))
    return 10_000 if b.is_checkmate() else 0


def summarise(rows: list[dict]) -> dict:
    def agg(rs):
        n = len(rs)
        if not n:
            return {}
        f = lambda k: round(sum(1 for r in rs if r[k]) / n, 3)  # noqa: E731
        with_m = [r for r in rs if r["has_gt_motif"]]
        prec = [r["motif_precision"] for r in rs if r["motif_precision"] is not None]
        rec = [r["motif_recall"] for r in rs if r["motif_recall"] is not None]
        claims = sum(len(r["solver_motifs"]) for r in rs)
        unsup = sum(len(r["unsupported"]) for r in rs)
        return dict(n=n, exact=f("exact"), first_move=f("first_ok"), valid=f("valid"),
                    alternative_valid=round(sum(1 for r in rs if r["valid"] and not r["first_ok"]) / n, 3),
                    objective=f("objective_ok"),
                    motif_hit=round(sum(1 for r in with_m if r["motif_hit"]) / len(with_m), 3) if with_m else None,
                    motif_precision=round(sum(prec) / len(prec), 3) if prec else None,
                    motif_recall=round(sum(rec) / len(rec), 3) if rec else None,
                    unsupported_claim_rate=round(unsup / claims, 3) if claims else None,
                    understood=f("understood"))
    bands = sorted({r["band"] for r in rows}, key=lambda b: int(b.split("-")[0]))
    return dict(overall=agg(rows), by_band={b: agg([r for r in rows if r["band"] == b]) for b in bands})
