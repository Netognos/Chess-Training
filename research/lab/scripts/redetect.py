"""Recompute motifs and objective from stored solver lines (no engine): for fast detector development on DEV.
usage: python lab/scripts/redetect.py IN.jsonl OUT.jsonl"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import chess  # noqa: E402

from lab import concepts as C  # noqa: E402
from lab.solver import MOTIF_ORDER, objective_of, render, Solution  # noqa: E402

out = open(sys.argv[2], "w")
for l in open(sys.argv[1]):
    s = json.loads(l)
    b = chess.Board(s["fen"])
    ev = C.detect_tactics(b, s["line_uci"], eval_cp=s["eval_cp"], gap_cp=s["gap_cp"])
    ev.sort(key=lambda e: MOTIF_ORDER.index(e.concept) if e.concept in MOTIF_ORDER else 99)
    s["motifs"] = [e.concept for e in ev]
    s["evidence"] = [e.as_dict() for e in ev]
    s["objective"] = objective_of(b, s["line_uci"], s["eval_cp"], s["gap_cp"])
    sol = Solution(**{k: v for k, v in s.items() if k in Solution.__dataclass_fields__})
    s["explanation"] = render(sol)
    out.write(json.dumps(s) + "\n")
