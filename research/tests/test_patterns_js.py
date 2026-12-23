"""patterns.js (the app) and cu/patterns.py (the coach review) must name the same pattern for the same mistake."""
import glob
import json
import os
import shutil
import subprocess

import pytest

from cu.patterns import NAMES

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CORE = {"backrank", "net", "hunt", "fork", "skewer", "pin", "discovered", "guard", "overload", "trapped", "guardleft", "enprise", "loose", "count",
        "promote", "square", "opposition", "tradepawn", "tworook", "tension"}
JS = """import fs from "fs"; import { find, NAMES } from %s;
const q = JSON.parse(fs.readFileSync(0)); console.log(JSON.stringify({ names: NAMES, got: q.map((x) => find(x)) }));"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_same_patterns_in_the_app(tmp_path):
    qs, want = [], []
    for f in glob.glob(os.path.join(ROOT, "reviews", "2*.json")):
        for p in json.load(open(f))["plies"]:
            ln = {x["kind"]: [m["uci"] for m in x["moves"]] for x in p.get("lines") or []}
            if p["cls"] in ("mistake", "blunder") and ln.get("best") and p.get("alternatives"):
                ref = ln.get("refutation") or []
                qs.append(dict(fen=p["fen"], played=p["san"], best=p["alternatives"][0]["san"], bestLine=ln["best"], ref=ref[1:] if ref[:1] == [p["uci"]] else ref,
                               missedFirst="misse" in (p.get("short") or "")))
                z = p.get("pattern") or {}
                want.append(z.get("key") if z.get("text") or z.get("key") in ("tension", "tworook", "backrank") else None)      # without a sentence it can come from the words of the comment
    js = tmp_path / "t.mjs"
    js.write_text(JS % json.dumps("file://" + ROOT + "/patterns.js"))
    out = json.loads(subprocess.run(["node", str(js)], input=json.dumps(qs), capture_output=True, text=True, check=True).stdout)
    assert len(qs) > 15
    for k, v in out["names"].items():
        if k in NAMES:
            assert tuple(v) == NAMES[k], k
    for w, g in zip(want, out["got"]):
        if w in CORE:
            assert g and g["k"] == w
