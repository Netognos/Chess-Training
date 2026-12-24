"""human.js: the label next to a mistake (could be found, normal to miss, hard to punish), its safety rules, its words and the training order."""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
JS = r"""import * as H from %s;
const L = { white: { elo: 1500 }, black: { elo: 1620, assumed: true } }, ev = (cp, mate = null) => ({ wp: 50, cp: mate ? null : cp, mate });
// White (or Black) plays a2a3 (a7a6): 4 pawns worse than e2e4 (e7e5); the answer x is the only one that punishes it
const make = (c = "w", o = {}) => { const w = c === "w", s = w ? 1 : -1, fen = `A ${c} - - 0 1`, after = `B ${w ? "b" : "w"} - - 0 1`;
  const [bad, best, mid, ans, soft] = w ? ["a2a3", "e2e4", "d2d3", "d8h4", "h7h6"] : ["a7a6", "e7e5", "d7d6", "d1h5", "h2h3"], mv = (x) => { const m = {}; for (const [u, k] of x) (m[u.slice(0, 2)] ??= []).push([u.slice(2), k, ""]); return m; };
  const plies = [{ ply: 30, color: c, uci: bad, san: "a3", cls: "blunder", loss: 31, fen, fen_after: after, eval: ev(0), eval_after: ev(-400 * s, o.mate), alternatives: [{ uci: best, san: "e4" }], map: { mv: mv([[best, 0], [mid, 10], [bad, 40]]) } },
    { color: w ? "b" : "w", uci: o.reply === "ans" ? ans : soft, san: o.reply === "ans" ? "Qh4" : "h6", cls: "good", fen: after, alternatives: [{ uci: ans, san: "Qh4" }], map: { mv: mv([[ans, 0], [soft, 40]]) } }];
  const pr = (own, rep) => ({ [H.key(fen, ...(w ? [1500, 1620] : [1620, 1500]))]: { [best]: own[0], [mid]: own[1], [bad]: own[2] }, [H.key(after, ...(w ? [1620, 1500] : [1500, 1620]))]: { [ans]: rep, [soft]: 1 - rep } });
  return { r: { plies }, pr, fen }; };
const one = (own, rep, o = {}) => { const m = make(o.c, o), p = { ...m.pr(own, rep), ...(o.strong != null ? { [H.key(m.fen, 2000, 2000)]: { e2e4: o.strong, a2a3: 1 - o.strong } } : {}) }; const l = H.labels(m.r, p, L);
  return { l: l[0], t: ["beginner", "club", "advanced"].map((v) => l[0] ? H.sentence(l[0], m.r, 0, L, v) : ""), side: l[0] && H.sentence(l[0], m.r, 0, L, "club", "w"), ex: l[0] && H.explain(l[0], L), ov: H.overview(l, m.r, o.c || "w").text }; };
const F = [.7, .1, .2], O = [.4, .1, .5], N = [.1, .1, .8], V = [.1, .75, .15], out = {};
out.find = one(F, .9); out.avoid = one(V, .9); out.normal = one(N, .9); out.strong = one(N, .9, { strong: .2 }); out.open = one(O, .9);
out.hard = one(F, .1); out.black = one(N, .1, { c: "b" }); out.punished = one(N, .1, { reply: "ans" }); out.mate = one(N, .1, { mate: -1 }); out.mateBlack = one(N, .1, { mate: 1, c: "b" });
const miss = (f) => { const m = make(), p = m.pr(N, .1); f(m.r, p); return { need: H.need(m.r).map((x) => x.who), todo: H.items(H.need(m.r), L, p).length, key: H.labels(m.r, p, L)[0]?.key ?? "absent" }; };
out.noMap = miss((r) => delete r.plies[0].map); out.noNextMap = miss((r) => delete r.plies[1].map); out.noProb = miss((r, p) => delete p[Object.keys(p)[1]]);
out.last = miss((r) => { r.end_map = r.plies[1].map; r.plies.pop(); }); out.lastNoMap = miss((r) => r.plies.pop());
out.quiet = ["inaccuracy", "good", "book"].map((c) => miss((r) => (r.plies[0].cls = c)));
const m = make(), p = m.pr(N, .9), before = JSON.stringify(m.r), l = H.labels(m.r, p, L); out.more = H.items(H.needMore(l, m.r), L, p); out.same = before === JSON.stringify(m.r);
out.order = H.trainOrder([{ id: "hard", key: "hard", F: .1, loss: 50 }, { id: "wait", key: "normal", up: .3, loss: 60 }, { id: "open", key: null, loss: 20 }, { id: "small", key: "find", loss: 12 }, { id: "big", key: "find", loss: 40 },
  { id: "soon", key: "normal", up: .55, loss: 30 }, { id: "often", key: "normal", up: .1, seen: 3, loss: 25 }, { id: "both", key: "hard", F: .7, loss: 30 }, { id: "failed", key: "normal", up: 0, fails: 2, loss: 15 }, { id: "due", key: "normal", up: 0, due: "2026-01-01", loss: 9 }]).map((x) => [x.id, x.group, x.task, x.later]);
out.across = [H.across(5, 9, 4), H.across(5, 12, 4)];
console.log(JSON.stringify(out));"""


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    if not shutil.which("node"):
        pytest.skip("needs Node")
    f = tmp_path_factory.mktemp("human") / "t.mjs"
    f.write_text(JS % json.dumps("file://" + ROOT + "/human.js"))
    return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


def test_one_case_per_label(out):
    want = dict(find="find", avoid="find", normal="normal", open=None, hard="hard", black="hard", punished="hard")
    assert {k: out[k]["l"]["key"] for k in want} == want
    x = out["hard"]["l"]
    assert (round(x["F"], 2), round(x["V"], 2), round(x["H"], 2)) == (.7, .8, .1) and x["left"] < x["loss"] / 3
    assert out["black"]["l"]["rated"] == {"color": "b", "own": 1620, "opp": 1500}


def test_safety(out):
    assert out["mate"]["l"]["key"] is out["mateBlack"]["l"]["key"] is None      # mate in one is never hard to punish
    assert out["noMap"] == {"need": ["own", "reply"], "todo": 0, "key": "absent"}
    assert out["noNextMap"]["key"] == "absent" and out["noProb"]["key"] == "absent" and out["noProb"]["todo"] == 1
    assert out["last"]["key"] == "hard" and out["lastNoMap"]["key"] == "normal"
    assert all(q["need"] == [] and q["key"] == "absent" for q in out["quiet"])
    assert out["same"] and out["open"]["t"] == ["", "", ""] and "numbers do not decide" in " ".join(out["open"]["ex"])
    words = " ".join(t for k in ("find", "avoid", "normal", "strong", "hard", "black", "punished") for t in out[k]["t"] + [out[k]["ov"]] + out[k]["ex"]).lower()
    assert not any(w in words for w in ("%", "maia", "should have", "would have", "good move!", "correct", "centipawn", "null", "undefined", "nan"))


def test_texts(out):
    club = {k: out[k]["t"][1] for k in ("find", "avoid", "normal", "strong", "hard", "punished")}
    assert club == dict(
        find="Most players around 1500 find a good move here, such as e4.",
        avoid="e4 is hard to see, but most players around 1500 avoid a3.",
        normal="Hard to see: few players around 1500 find e4.",
        strong="Hard to see: even strong club players often miss e4.",
        hard="The punishment is Qh4, but most opponents around 1600 miss it, so it often goes unpunished.",
        punished="The punishment is Qh4, but most opponents around 1600 miss it. In the game it was found.")
    assert out["punished"]["side"].endswith("Yours found it.")
    assert out["find"]["t"][2].startswith("About 7 in 10 players") and out["hard"]["t"][2].startswith("The punishment is Qh4: about 1 in 10 opponents")
    assert all(len(t) <= 110 for k in club for t in out[k]["t"])
    assert "Black 1620 (assumed)" in out["find"]["ex"][1] and "model of human play" in out["find"]["ex"][1]
    assert out["find"]["ov"] == "Your only mistake was one you could find."
    assert out["across"] == ["", "In your last 5 games you could find 4 of 12 mistakes. Start with those."]


def test_training(out):
    assert [x[0] for x in out["order"]] == ["due", "big", "failed", "small", "both", "open", "soon", "often", "hard", "wait"]
    assert {x[0] for x in out["order"] if x[3]} == {"wait"} and [x[0] for x in out["order"] if x[2] == "refute"] == ["hard"]
    assert [x[1:] for x in out["more"]] == [[2000, 2000], [1700, 1700]]
