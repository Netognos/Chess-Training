"""python -m chessml.multi_check Q "text"  -> PASS / violations (multi-option rule; good moves from /tmp/multi_desc_key.json)"""
import json
import os
import sys

import chess

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "research"))
from lab.idea_system import check_multi  # noqa: E402


def targets(q):
    k = json.load(open("/tmp/multi_desc_key.json"))[q]
    b = chess.Board(k["fen"])
    return {b.parse_san(m).to_square for m in k["good"]}


if __name__ == "__main__":
    v = check_multi(sys.argv[2], targets(sys.argv[1]))
    print("PASS" if not v else "FAIL: " + "; ".join(v))
