"""Write the texts of finished reviews again, without analysing the moves: about two seconds per game.

  python3 scripts/rebuild_coach.py --out DIR review.json ...
  python3 scripts/rebuild_coach.py --out DIR --tests fast review.json ...     also repeat the piece map, the cards and the plan tests
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cu import coach_view as CV    # noqa: E402
from cu.engine import EnginePool    # noqa: E402
from cu.review import DEFAULT_CACHE, DEPTH, second_pass    # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reviews", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tests", choices=list(DEPTH))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    pool = EnginePool(cache_path=DEFAULT_CACHE if a.tests in ("deep", "max") else None) if a.tests else None
    for f in a.reviews:
        g = json.load(open(f))
        if isinstance(g, dict) and g.get("plies"):
            if pool:
                second_pass(g, pool, DEPTH[a.tests])
            g.pop("coach_errors", None)                    # of the build before
            g["coach_view"] = CV.build_levels(g)
            json.dump(g, open(os.path.join(a.out, os.path.basename(f)), "w"))
    if pool:
        pool.close()


if __name__ == "__main__":
    main()
