"""The rule + engine system on the annotated World Championship moments.

For each moment: the engine's position type before the move (tactic / quiet / mixed), the plan kinds the structure
layer finds in the move played, and whether the move hands the opponent a tactic (engine type of the next position).
usage: python -m chessml.moments_eval OUT.json
"""
import json
import os
import sys

import chess

from .planset import KMAP, label_engine, plan_kinds

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "research"))
from cu.engine import EnginePool  # noqa: E402

KM = {"break": "break", "attack": "attack", "outpost": "outpost", "file": "file", "trade": "trade", "wedge": "outpost"}


def main():
    ms = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "wc_moments.json")))
    with EnginePool(workers=2, cache_path="/tmp/moments.sqlite") as pool:
        before = [dict(fen=m["fen"]) for m in ms]
        after = []
        for m in ms:
            b = chess.Board(m["fen"])
            b.push_uci(m["uci"])
            after.append(dict(fen=b.fen()))
        label_engine(pool, before, 300_000)
        label_engine(pool, [a for a in after if not chess.Board(a["fen"]).is_game_over()], 300_000)
    out = []
    for m, bf, af in zip(ms, before, after):
        b = chess.Board(m["fen"])
        ks = sorted(plan_kinds(b, chess.Move.from_uci(m["uci"])))
        out.append(dict(id=m["id"], san=m["san"], type=m["type"], kind=m["kind"], engine_type_before=bf.get("kind"),
                        best=bf.get("best"), gap=bf.get("gap"), rule_kinds=ks,
                        rule_kind_hit=(KM.get(m["kind"]) in ks) if m["type"] == "plan" else None,
                        opponent_type_after=af.get("kind")))
        print(out[-1], flush=True)
    json.dump(out, open(sys.argv[1], "w"), indent=1)


if __name__ == "__main__":
    main()
