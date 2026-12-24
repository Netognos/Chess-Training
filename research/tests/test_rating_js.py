"""myrating.js: the player's own rating from the last 30 serious games, on one scale."""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
JS = """import { performance as P, solve, universal } from %s;
const G = (n, o) => Array.from({ length: n }, (_, i) => ({ date: "2026.12." + (10 + i %% 18), site: "https://lichess.org/abcdefgh", timeControl: "600+0", tc: "rapid", opponentElo: "2000", score: i %% 2, ...o }));
const r = (g, l) => P(g, l)?.rating ?? null, bullet = { timeControl: "60+0", tc: "bullet" }, blitz = { timeControl: "180+2", tc: "blitz" }, h = { site: "https://lichess.org/abcdefgh", timeControl: "600+0", tc: "rapid" };
console.log(JSON.stringify({ even: solve(Array(30).fill(1800), 15), better: solve(Array(30).fill(1800), 20), won: solve(Array(30).fill(1800), 30),
  few: r(G(9)), bullet: [r(G(40, bullet)), r(G(40, bullet), "blitz")], blitz: [r(G(40, blitz)), r(G(40, blitz), "blitz") > 0],
  same: r(G(12)) === r([...G(12), ...G(50, { ...bullet, score: 0, date: "2027.01.01" }), ...G(20, { vsComputer: true, score: 0 })]),
  newest: r([...G(30), ...G(30, { date: "2025.01.01", score: 0 })]) === r(G(30)), up: [1200, 1600, 1700, 2000, 2400].map((x) => universal(x, h)) }));"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_rating(tmp_path):
    f = tmp_path / "t.mjs"
    f.write_text(JS % json.dumps("file://" + ROOT + "/myrating.js"))
    r = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    assert abs(r["even"] - 1800) <= 1 and 1900 < r["better"] < 1950 and 2400 < r["won"] < 2600
    assert r["few"] is None and r["bullet"] == [None, None] and r["blitz"] == [None, True]
    assert r["same"] and r["newest"]
    assert r["up"] == sorted(r["up"]) and len(set(r["up"])) == 5
