"""rating.js (ratings on the scale of the human model) and humanworker.js (the same input and output as cu/maia.py)."""
import json
import os
import random
import shutil
import subprocess

import chess
import pytest

from cu import maia

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FENS = ["r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "r3k2r/pppq1ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPPQ1PPP/R3K2R b KQkq - 0 8",
        "r3k2r/pppq1ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPPQ1PPP/R4RK1 b kq - 0 8", "r3k2r/8/8/8/8/8/8/R3K2R w Kq - 0 1", "r3k2r/8/8/8/8/8/8/R3K2R b Qk - 0 1",
        "rnbqkbnr/ppp1pppp/8/8/3pP3/5N2/PPPP1PPP/RNBQKB1R b KQkq e3 0 3", "rnbqkbnr/ppp2ppp/4p3/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3",
        "1n5k/P7/8/8/8/8/7p/K5N1 w - - 0 1", "1n5k/P7/8/8/8/8/7p/K5N1 b - - 0 1", "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"]
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="needs Node")


def node(tmp_path, code, data):
    f = tmp_path / "t.mjs"
    f.write_text(code.replace("ROOT", "file://" + ROOT))
    return json.loads(subprocess.run(["node", str(f)], input=json.dumps(data), capture_output=True, text=True, check=True).stdout)


def test_the_worker_asks_and_reads_like_python(tmp_path):
    index = json.load(open(os.path.join(ROOT, "maia", "moves3.json")))
    logits = [random.Random(1).uniform(-5, 5) for _ in index]
    got = node(tmp_path, """import fs from "fs"; import { planes, legal, share, rating } from "ROOT/humanworker.js"; const d = JSON.parse(fs.readFileSync(0));
      console.log(JSON.stringify({ b: [500, 1099, 1100, 1999, 2000, 2900, null].map(rating), r: d.fens.map((f) => ({ t: [...planes(f, new Float32Array(768))], p: share(legal(f, d.index), d.logits) })) }));""",
               dict(fens=FENS, index=index, logits=logits))
    assert got["b"] == [maia._rating(e) for e in (500, 1099, 1100, 1999, 2000, 2900, None)]      # no rating = 1500

    class Net:
        def run(self, _, x):
            import numpy as np
            self.boards = x["tokens"]
            return [np.array([logits] * len(FENS))]
    net, old = Net(), dict(maia._M)
    maia._M.update(model=net, moves=index)
    try:
        want = maia.predict_many([(f, 1500, 1500) for f in FENS])
    finally:
        maia._M.clear(), maia._M.update(old)
    for f, g, w, t in zip(FENS, got["r"], want, net.boards):
        assert g["t"] == t.ravel().tolist(), f
        assert (g["p"] or {}) == pytest.approx(w or {}, abs=2e-4), f


def test_the_model_file_fits():
    ort = pytest.importorskip("onnxruntime")
    import numpy as np
    s = ort.InferenceSession(os.path.join(ROOT, "maia", "maia3.onnx"), providers=["CPUExecutionProvider"])
    index = json.load(open(os.path.join(ROOT, "maia", "moves3.json")))
    b = chess.Board("rnb1kbnr/ppp1pppp/8/3q4/8/2N5/PPPP1PPP/R1BQKBNR w KQkq - 0 4")      # the queen on d5 is free
    r = np.array([1500], dtype=np.float32)
    row = s.run(["logits_move"], dict(tokens=maia._planes(b)[None], elo_self=r, elo_oppo=r))[0][0]
    assert len(row) == len(index) and max(b.legal_moves, key=lambda m: row[index[m.uci()]]).uci() == "c3d5"


def test_ratings(tmp_path):
    li = lambda ev, tc: dict(Event=ev, Site="https://lichess.org/abcdefgh", TimeControl=tc)
    cc = lambda tc: dict(Event="Live Chess", Site="Chess.com", TimeControl=tc)
    heads = [[li("Rated Blitz game", "300+3"), "lichess", "blitz"], [li("rated rapid game", "600+5"), "lichess", "rapid"], [li("Casual Correspondence game", "-"), "lichess", "classical"],
             [li("Hourly SuperBlitz Arena", "180"), "lichess", "blitz"], [li("Rated UltraBullet game", "15+0"), "lichess", "bullet"], [dict(Event="rated blitz game", Site="-", TimeControl="180+0"), "lichess", "blitz"],
             [cc("600+5"), "chesscom", "rapid"], [cc("180"), "chesscom", "blitz"], [cc("300+5"), "chesscom", "blitz"], [cc("60"), "chesscom", "bullet"], [cc("1/86400"), "chesscom", "rapid"], [cc("1800"), "chesscom", "rapid"],
             [cc("-"), "chesscom", None], [dict(Event="Club final", Site="Ghent", TimeControl="40/7200:3600"), "fide", "classical"], [dict(li("Round 1", "-"), WhiteFideId="123456"), "fide", None],
             [dict(Event="?", Site="?", TimeControl="?"), None, None], [{}, None, None]]
    r = node(tmp_path, """import fs from "fs"; import * as R from "ROOT/rating.js"; const d = JSON.parse(fs.readFileSync(0)), out = { rows: 0, bad: [] };
      for (const [k, t] of Object.entries(R.ANCHORS)) {
        const [site, tc] = k.split(" "), f = (x) => R.toMaia(x, { site, tc }).elo;
        for (const [x, y] of t || []) { out.rows++; if (f(x) !== y) out.bad.push([k, x]); }
        for (let x = 101; x < 3200; x++) if (f(x) < f(x - 1) || f(x) - f(x - 1) > 3) out.bad.push([k, x]);
      }
      out.heads = d.heads.map(([h]) => [R.siteOf(h), R.tcOf(h)]); out.none = [undefined, null, "", "?", "-", "0"].map((x) => R.toMaia(x, { site: "lichess", tc: "rapid" }));
      out.sure = [[1500, "chesscom", "rapid"], [500, "chesscom", "rapid"], [1400, "fide"], [1800, "lichess", "classical"], [1500, "lichess", "rapid"], [1500]].map(([x, site, tc]) => R.toMaia(x, { site, tc }).sure);
      out.lv = d.lv.map(([h, o]) => { const v = R.levelsOf(h, o); return [v.white, v.black].map((x) => [x.elo, x.from, x.system, !!x.assumed]); });
      console.log(JSON.stringify(out));""", dict(heads=heads, lv=[
        [dict(cc("300"), WhiteElo="1000", BlackElo="1200"), {}], [dict(li("Rated Rapid game", "600+0"), WhiteElo="1500?", BlackElo="?"), {}],
        [None, dict(game=dict(color="b", playerElo=1400, opponentElo=1600, site="Chess.com", timeControl="600"))], [{}, dict(profile=dict(rating="1400", chesscom="x"))], [None, {}]]))
    assert r["rows"] == 12 * 5 + 8 + 8 and r["bad"] == []
    assert r["heads"] == [[s, t] for _, s, t in heads]
    assert r["none"] == [None] * 6 and r["sure"] == ["good", "rough", "rough", "rough", "good", "rough"]
    assert r["lv"] == [[[1615, "game", "chesscom blitz", False], [1740, "game", "chesscom blitz", False]], [[1500, "game", "lichess rapid", False], [1500, "opponent", "lichess rapid", False]],
                       [[1830, "game", "chesscom rapid", False], [1690, "game", "chesscom rapid", False]], [[1690, "profile", "chesscom rapid", False]] * 2, [[1500, "assumed", "lichess rapid", True]] * 2]
