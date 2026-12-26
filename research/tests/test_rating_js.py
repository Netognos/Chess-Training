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


FORM = """import { readLichess, readChesscom, fromAccount, fetchForm, forRating, notLoaded, accountsOf, lichess } from %s;
const li = (w, b, winner, x = {}) => JSON.stringify({ speed: "rapid", status: "mate", variant: "standard", lastMoveAt: 1, players: { white: { user: { name: w } }, black: { user: { name: b } } }, winner, ...x });
const cc = (w, wr, b, br, x = {}) => ({ rules: "chess", time_class: "rapid", end_time: 1, white: { username: w, result: wr }, black: { username: b, result: br }, ...x });
const text = [li("Me", "x", "white", { lastMoveAt: 3 }), li("x", "ME", "white", { lastMoveAt: 5 }), li("Me", "x", undefined, { status: "draw", lastMoveAt: 1 }), li("Me", "x", "white", { speed: "bullet" }), li("Me", "x", undefined, { status: "aborted" }), ""].join("\\n");
const json = { games: [cc("me", "win", "y", "resigned", { end_time: 0.004 }), cc("y", "win", "Me", "timeout", { end_time: 0.002 }), cc("me", "stalemate", "y", "stalemate", { end_time: 0.006 }), cc("me", "win", "y", "resigned", { time_class: "bullet" })] };
const get = async (u) => (u.includes("lichess") ? { ok: true, text: async () => (u.includes("perfType=blitz") ? "" : text) } : u.endsWith("archives") ? { ok: true, json: async () => ({ archives: ["m1"] }) } : { ok: true, json: async () => json });
const both = await fetchForm({ lichess: "Me", chesscom: "Me" }, get), bad = await fetchForm({ lichess: "Me", chesscom: "Me" }, async (u) => (u.includes("lichess") ? get(u) : { ok: false, status: 404 }));
// thirty results on the account, one of them in the app under the link of a downloaded file, one from a file without a link
const R = Array.from({ length: 30 }, (_, i) => ({ t: Date.UTC(2026, 0, 1 + i), s: i %% 2, site: `https://lichess.org/g${i}`, tc: "rapid", clock: "600+0", o: 2000, opp: "o" + i, c: "w" }));
const p = { lichess: "Me", games: { a: { id: "https://lichess.org/game/g3", site: "https://lichess.org/game/g3" }, b: { id: "Me-o4-x", site: "?", color: "w", score: 0, white: "Me", black: "O4", date: "2026.01.05" } } }; p.recent = { v: 2, key: accountsOf(p), list: R };
let hits = 0; const busy = await lichess("u", "a", async () => (++hits === 1 ? { ok: false, status: 429 } : { ok: true, status: 200, text: async () => "ok" }), 5);
console.log(JSON.stringify({ busy: busy.text, miss: notLoaded(p).length, rate: forRating(p).length, li: readLichess(text, "me").map((x) => x.s), cc: readChesscom(json, "me").map((x) => x.s), both: both.map((x) => x.t), bad,
  own: [["https://lichess.org/a", "Me"], ["https://lichess.org/a", "Other"], ["Chess.com", "ME"], ["Gent", "Me"]].map(([site, white]) => fromAccount({ site, white, black: "z", color: "w" }, { lichess: "me", chesscom: "me" })) }));"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_form(tmp_path):
    f = tmp_path / "f.mjs"
    f.write_text(FORM % json.dumps("file://" + ROOT + "/form.js"))
    r = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    assert r["li"] == [1, 0, 0.5] and r["cc"] == [1, 0, 0.5]
    assert r["both"] == [6, 5, 4, 3, 2, 1] and r["bad"] is None      # newest first over both sites
    assert r["busy"] == "ok" and r["miss"] == 28 and r["rate"] == 30
    assert r["own"] == [True, False, True, False]
