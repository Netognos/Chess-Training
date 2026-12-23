"""patternsview.js: 'beaten' must be rare when nothing changed and common when the pattern really comes less often."""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
JS = """import { progress } from %s;
let seed = 7; const rnd = () => (seed = (seed * 16807) %% 2147483647) / 2147483647;
const T = (g) => Date.UTC(2026, 0, 1 + g.day), run = (rate2) => { let b = 0; for (let r = 0; r < 400; r++) { const games = {};
  for (let i = 0; i < 80; i++) games[i] = { day: i, errors: rnd() < (i < 40 ? 0.3 : rate2) ? [{ label: "mistake", best: "a", ref: "", pat: { v: 1, k: "loose", how: "allowed" } }] : [] };
  if (progress({ games, patternStart: { loose: "2026-02-09" } }, "loose", T).state === "beaten") b++; } return b / 400; };
console.log(JSON.stringify([run(0.3), run(0.06)]));"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_beaten_is_not_said_by_luck(tmp_path):
    f = tmp_path / "t.mjs"
    f.write_text(JS % json.dumps("file://" + ROOT + "/patternsview.js"))
    same, better = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    assert same < 0.06 and better > 0.6
