"""Command-line face of the LLM<->engine bridge (any LLM or agent can drive it).

  python lab/scripts/investigate.py S.json open "<FEN>" [--budget 8]
  python lab/scripts/investigate.py S.json ask overview
  python lab/scripts/investigate.py S.json ask pass_turn
  python lab/scripts/investigate.py S.json ask try_move Bc7
  python lab/scripts/investigate.py S.json ask compare Qa4 Rf3
  python lab/scripts/investigate.py S.json ask remove_piece h8
  python lab/scripts/investigate.py S.json ask piece_squares h8
  python lab/scripts/investigate.py S.json ask after_moves Qa4 Kf8 Qxc6
  python lab/scripts/investigate.py S.json facts
  python lab/scripts/investigate.py S.json check NOTE.txt      (exit code 1 if the note breaks a grounding rule)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lab.bridge import Session, open_session  # noqa: E402
from lab.checker import check  # noqa: E402

CACHE = os.environ.get("CU_CACHE", "/tmp/cu_bridge_cache.sqlite")


def show(facts):
    for f in facts:
        print(f"[{f['id']}] {f['text']}" if f.get("id") else f["text"])


def main():
    path, cmd, *rest = sys.argv[1:]
    if cmd == "open":
        budget = 8
        if "--budget" in rest:
            i = rest.index("--budget")
            budget = int(rest[i + 1])
            rest = rest[:i] + rest[i + 2:]
        s = open_session(path, rest[0], budget)
        print(f"Session opened. {s.board.turn and 'White' or 'Black'} to move. Budget: {budget} questions.")
        return
    s = Session.load(path)
    if cmd == "facts":
        show(s.facts)
        return
    if cmd == "check":
        v = check(open(rest[0]).read(), s.facts)
        print(json.dumps(v, indent=1) if v else "PASS")
        sys.exit(1 if v else 0)
    if cmd == "ask":
        tool, args = rest[0], rest[1:]
        kw = {"try_move": lambda a: dict(move=a[0]), "compare": lambda a: dict(a=a[0], b=a[1]),
              "remove_piece": lambda a: dict(square=a[0]), "why_not": lambda a: dict(move=a[0]), "purpose": lambda a: dict(move=a[0]), "piece_squares": lambda a: dict(square=a[0]),
              "after_moves": lambda a: dict(moves=a)}.get(tool, lambda a: {})(args)
        from cu.engine import EnginePool
        with EnginePool(workers=2, cache_path=CACHE) as pool:
            out = s.call(pool, tool, kw)
        s.save(path)
        show(out)
        print(f"({s.budget - s.asked} questions left)")


if __name__ == "__main__":
    main()
