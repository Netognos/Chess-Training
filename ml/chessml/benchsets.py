"""Encode the research benchmark sets (test2, test, dev) in the ML format, with the SAME ground truth themes as the
earlier research (benchmarks/puzzles/*.jsonl, vendored Lichess tagger), and score the rule detectors with the same
metrics as the model so the comparison is apples to apples.

The detectors give a set of concepts, not probabilities. Their "score" is the set of Lichess themes their concepts
map to (knowledge-base mapping); top-1 for detectors = any mapped theme is right, counted only when exactly one
theme is claimed (for a fair single-guess comparison we also report the any-hit rate).
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "research"))
import chess  # noqa: E402
from lab import concepts as C  # noqa: E402
from lab.evaluator import theme_map  # noqa: E402
from lab.knowledge import KnowledgeBase  # noqa: E402

from .encode import encode, squares_mask  # noqa: E402

BENCH = os.path.join(HERE, "..", "..", "benchmarks", "puzzles")


def load_set(name: str, voc: dict) -> dict:
    P = [json.loads(l) for l in open(os.path.join(BENCH, f"{name}.jsonl"))]
    out = dict(boards=[], moves=[], nply=[], rating=[], themes=[], meta=[], det=[], detsq=[], ids=[], det_concepts=[])
    ti = {t: i for i, t in enumerate(voc["themes"])}
    mi = {t: i for i, t in enumerate(voc["meta"])}
    di = {t: i for i, t in enumerate(voc["det"])}
    for p in P:
        boards, mv, n, start, sol = encode(p["fen_before"], [p["opponent_move"]] + p["solution"])
        ev = C.detect_tactics(start, sol)
        T = np.zeros(len(ti), np.uint8)
        M = np.zeros(len(mi), np.uint8)
        D = np.zeros(len(di), np.uint8)
        for t in p["gt_themes"]:
            if t in ti:
                T[ti[t]] = 1
            elif t in mi:
                M[mi[t]] = 1
        for e in ev:
            if e.concept in di:
                D[di[e.concept]] = 1
        out["boards"].append(boards)
        out["moves"].append(mv)
        out["nply"].append(n)
        out["rating"].append(p["rating"])
        out["themes"].append(T)
        out["meta"].append(M)
        out["det"].append(D)
        out["detsq"].append(squares_mask([s for e in ev for s in (e.squares or [])], start.turn))
        out["ids"].append(p["id"])
        out["det_concepts"].append(sorted({e.concept for e in ev}))
    for k in ("boards", "moves", "nply", "rating", "themes", "meta", "det", "detsq"):
        out[k] = np.array(out[k])
    return out


def detector_theme_sets(d: dict, voc: dict) -> list[set[str]]:
    tmap = theme_map(KnowledgeBase.load())
    inv: dict[str, set[str]] = {}
    for t, cs in tmap.items():
        for c in cs:
            inv.setdefault(c, set()).add(t)
    return [set().union(*[inv.get(c, set()) for c in cs]) if cs else set() for cs in d["det_concepts"]]


def understanding(pred_sets: list[set[str]], d: dict, voc: dict, motifs: list[str]) -> dict:
    """Puzzle-level: hit = a claimed motif is a true motif; precision = share of claimed motifs that are true."""
    ti = {t: i for i, t in enumerate(voc["themes"])}
    hits, prec_num, prec_den, n, n_nm, hits_nm = 0, 0, 0, 0, 0, 0
    for k, ps in enumerate(pred_sets):
        gt = {m for m in motifs if m in ti and d["themes"][k][ti[m]]}
        ps = {m for m in ps if m in motifs}
        if not gt:
            continue
        n += 1
        h = bool(ps & gt)
        hits += h
        prec_num += len(ps & gt)
        prec_den += len(ps)
        if "mate" not in gt:
            n_nm += 1
            hits_nm += h
    return dict(n=n, hit=hits / max(n, 1), hit_nonmate=hits_nm / max(n_nm, 1), precision=prec_num / max(prec_den, 1),
                claims_per_puzzle=prec_den / max(n, 1))
