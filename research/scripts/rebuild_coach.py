"""Rebuild only the coach layer of finished reviews (no engine search): seconds instead of minutes per game.

  python3 scripts/rebuild_coach.py --out DIR review.json ...
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cu import coach_view as CV    # noqa: E402

out = sys.argv[2]
os.makedirs(out, exist_ok=True)
for f in sys.argv[3:]:
    g = json.load(open(f))
    if isinstance(g, dict) and g.get("plies"):
        g["coach_view"] = CV.build_levels(g)
        json.dump(g, open(os.path.join(out, os.path.basename(f)), "w"))
