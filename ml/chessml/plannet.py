"""Plan / tactic network trained on World Championship games (data from chessml.planset).

usage: python -m chessml.plannet DATA_DIR OUT_DIR [--minutes 25]

Heads (all from the side to move's point of view):
  kinds    8 sigmoids: which kinds of plan the player carries out with the next three moves (break, passed, outpost,
           file, target, attack, trade, prophylaxis)                              data: plans.jsonl (+ engine.jsonl)
  tactic   1 sigmoid: tactic position (one forcing move stands out) vs quiet position (several equal quiet moves)
                                                                                  data: engine.jsonl, kind in {tactic, quiet}
  prem     1 sigmoid: a given pawn break (move planes) is premature (engine loss >= 10) vs ready (<= 3)
                                                                                  data: engine.jsonl breaks
  allows   1 sigmoid: the move actually played (move planes) gives the opponent a tactic on the next move
                                                                                  data: engine.jsonl consecutive plies

Three models are compared on the test games (split by game): the network (board + structural features), gradient
boosting on the structural features (plus simple move features for the move heads), and simple rule / prior
baselines. The 22 annotated World Championship moments (ml/data/wc_moments.json) are a separate test.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

import chess
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

from .encode import board_codes
from .planset import KINDS, features

torch.set_num_threads(2)


# ------------------------------------------------------------------------------------------------ data
def planes(fen: str, move: str | None = None) -> np.ndarray:
    """15 x 8 x 8: 12 piece planes (side to move = own), ones, move-from, move-to (mirrored for Black)."""
    b = chess.Board(fen)
    codes = board_codes(b, b.turn)
    x = np.zeros((15, 64), dtype=np.uint8)
    for sq, c in enumerate(codes):
        if c:
            x[c - 1, sq] = 1
    x[12] = 1
    if move:
        m = chess.Move.from_uci(move)
        fl = b.turn == chess.BLACK
        x[13, chess.square_mirror(m.from_square) if fl else m.from_square] = 1
        x[14, chess.square_mirror(m.to_square) if fl else m.to_square] = 1
    return x.reshape(15, 8, 8)


def move_feats(fen: str, move: str) -> list[float]:
    b = chess.Board(fen)
    m = chess.Move.from_uci(move)
    pt = b.piece_type_at(m.from_square)
    to_r = chess.square_rank(m.to_square) if b.turn else 7 - chess.square_rank(m.to_square)
    a = b.copy(stack=False)
    a.push(m)
    hanging = sum(1 for s, p in a.piece_map().items() if p.color == b.turn and p.piece_type != chess.KING
                  and a.is_attacked_by(not b.turn, s) and not a.is_attacked_by(b.turn, s))
    return [float(pt == t) for t in range(1, 7)] + [float(b.is_capture(m)), float(b.gives_check(m)), to_r / 7,
                                                    float(a.is_check()), hanging,
                                                    float(any(a.is_capture(x) for x in a.legal_moves))]


def load(data_dir: str, max_plans: int | None = None):
    plans = []
    with open(os.path.join(data_dir, "plans.jsonl")) as fh:
        for line in fh:
            plans.append(json.loads(line))
            if max_plans and len(plans) >= max_plans:
                break
    eng = [json.loads(line) for line in open(os.path.join(data_dir, "engine.jsonl"))]
    return plans, eng


def build_sets(plans, eng):
    fkeys = sorted(plans[0]["f"])
    S = {"kinds": [], "tactic": [], "prem": [], "allows": []}
    for r in plans:
        S["kinds"].append(dict(split=r["split"], fen=r["fen"], move=None, f=[r["f"][k] for k in fkeys],
                               y=[float(k in r["kinds"]) for k in KINDS]))
    by_game = {}
    for r in eng:
        by_game.setdefault(r["game"], {})[r["ply"]] = r
    for r in eng:
        f = [r["f"][k] for k in fkeys]
        if r.get("kind") in ("tactic", "quiet"):
            S["tactic"].append(dict(split=r["split"], fen=r["fen"], move=None, f=f, y=float(r["kind"] == "tactic")))
        for br in r.get("breaks") or []:
            if br.get("status") in ("ready", "premature"):
                S["prem"].append(dict(split=r["split"], fen=r["fen"], move=br["move"], f=f + move_feats(r["fen"], br["move"]),
                                      y=float(br["status"] == "premature"), tactic_refutation=br.get("refuted_by_tactic")))
        nxt = by_game[r["game"]].get(r["ply"] + 1)
        if nxt and nxt.get("kind") is not None:
            S["allows"].append(dict(split=r["split"], fen=r["fen"], move=r["move"], f=f + move_feats(r["fen"], r["move"]),
                                    y=float(nxt["kind"] == "tactic"),
                                    planless=not r.get("game_move_kinds")))
    return S, fkeys


# ------------------------------------------------------------------------------------------------ model
class Res(nn.Module):
    def __init__(self, c):
        super().__init__()
        self.a, self.b = nn.Conv2d(c, c, 3, padding=1), nn.Conv2d(c, c, 3, padding=1)
        self.na, self.nb = nn.BatchNorm2d(c), nn.BatchNorm2d(c)

    def forward(self, x):
        return F.relu(x + self.nb(self.b(F.relu(self.na(self.a(x))))))


class PlanNet(nn.Module):
    def __init__(self, n_feat: int, n_move_feat: int, ch: int = 64, blocks: int = 5):
        super().__init__()
        self.inp = nn.Sequential(nn.Conv2d(15, ch, 3, padding=1), nn.BatchNorm2d(ch), nn.ReLU())
        self.body = nn.Sequential(*[Res(ch) for _ in range(blocks)])
        self.fmlp = nn.Sequential(nn.Linear(n_feat + n_move_feat, 128), nn.ReLU())
        self.mix = nn.Sequential(nn.Linear(ch * 2 + 128, 256), nn.ReLU(), nn.Dropout(0.2))
        self.heads = nn.ModuleDict(dict(kinds=nn.Linear(256, len(KINDS)), tactic=nn.Linear(256, 1),
                                        prem=nn.Linear(256, 1), allows=nn.Linear(256, 1)))
        self.n_feat, self.n_mf = n_feat, n_move_feat

    def forward(self, x, f, head):
        h = self.body(self.inp(x))
        h = torch.cat([h.mean((2, 3)), h.amax((2, 3))], 1)
        if f.shape[1] < self.n_feat + self.n_mf:
            f = torch.cat([f, torch.zeros(f.shape[0], self.n_feat + self.n_mf - f.shape[1])], 1)
        z = self.mix(torch.cat([h, self.fmlp(f)], 1))
        return self.heads[head](z)


def encode_rows(rows):
    """Precompute uint8 planes once per row set."""
    return np.stack([planes(r["fen"], r["move"]) for r in rows]) if rows else np.zeros((0, 15, 8, 8), np.uint8)


def feat_matrix(rows, mu, sd):
    Fm = np.array([r["f"] for r in rows], dtype=np.float32)
    n = Fm.shape[1]
    return (Fm - mu[:n]) / sd[:n]


def predict(model, rows, mu, sd, head, bs=512, X=None):
    model.eval()
    X = encode_rows(rows) if X is None else X
    Fm = feat_matrix(rows, mu, sd)
    out = []
    with torch.no_grad():
        for i in range(0, len(rows), bs):
            out.append(torch.sigmoid(model(torch.from_numpy(X[i:i + bs].astype(np.float32)),
                                           torch.from_numpy(Fm[i:i + bs]), head)).numpy())
    return np.concatenate(out)


def metrics(y, p):
    y, p = np.asarray(y), np.asarray(p)
    if y.ndim == 1:
        if len(set(y)) < 2:
            return dict(n=len(y))
        return dict(n=int(len(y)), pos_rate=round(float(y.mean()), 3), auc=round(roc_auc_score(y, p), 3),
                    ap=round(average_precision_score(y, p), 3), acc=round(float(((p > 0.5) == y).mean()), 3))
    per = {}
    for j, k in enumerate(KINDS):
        if len(set(y[:, j])) == 2:
            per[k] = dict(rate=round(float(y[:, j].mean()), 3), ap=round(average_precision_score(y[:, j], p[:, j]), 3),
                          auc=round(roc_auc_score(y[:, j], p[:, j]), 3))
    return dict(n=int(len(y)), macro_ap=round(float(np.mean([v["ap"] for v in per.values()])), 3),
                macro_auc=round(float(np.mean([v["auc"] for v in per.values()])), 3), per_kind=per)


def train_net(S, fkeys, minutes, out_dir, seed=0):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    mrows = [r for h in ("prem", "allows") for r in S[h] if r["split"] == "train"]
    allf = np.array([r["f"] for r in mrows] or [[0.0] * (len(fkeys) + 12)], dtype=np.float32)
    kf = np.array([r["f"] for r in S["kinds"] if r["split"] == "train"], dtype=np.float32)
    mu = allf.mean(0)
    sd = allf.std(0) + 1e-6
    mu[:len(fkeys)] = kf.mean(0)
    sd[:len(fkeys)] = kf.std(0) + 1e-6
    n_mf = allf.shape[1] - len(fkeys)
    model = PlanNet(len(fkeys), n_mf)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    D = {}
    for h in S:
        tr = [r for r in S[h] if r["split"] == "train"]
        va = [r for r in S[h] if r["split"] == "val"][:3000]
        if tr:
            D[h] = dict(X=encode_rows(tr), F=feat_matrix(tr, mu, sd), Y=np.array([r["y"] for r in tr], np.float32),
                        va=va, vX=encode_rows(va))
        print("encoded", h, len(tr), flush=True)
    w = {h: np.sqrt(len(D[h]["Y"])) for h in D}
    heads, probs = list(w), np.array(list(w.values())) / sum(w.values())
    t0, step, best, hist, last = time.time(), 0, -1, [], time.time()
    ck = os.path.join(out_dir, "plannet.pt")
    while time.time() - t0 < minutes * 60:
        model.train()
        h = np.random.choice(heads, p=probs)
        idx = np.random.randint(0, len(D[h]["Y"]), 128)
        X = D[h]["X"][idx].astype(np.float32)
        if random.random() < 0.5:
            X = X[:, :, :, ::-1].copy()          # mirror files: plan kinds do not depend on the wing
        logit = model(torch.from_numpy(X), torch.from_numpy(D[h]["F"][idx]), h)
        Y = torch.from_numpy(D[h]["Y"][idx])
        loss = F.binary_cross_entropy_with_logits(logit if h == "kinds" else logit[:, 0], Y)
        opt.zero_grad()
        loss.backward()
        opt.step()
        step += 1
        if time.time() - last > 120 or time.time() - t0 >= minutes * 60:
            last = time.time()
            sc = {}
            for hh in heads:
                if D[hh]["va"]:
                    p = predict(model, D[hh]["va"], mu, sd, hh, X=D[hh]["vX"])
                    m = metrics([r["y"] for r in D[hh]["va"]], p if hh == "kinds" else p[:, 0])
                    sc[hh] = m.get("macro_ap", m.get("ap", 0))
            score = float(np.mean(list(sc.values()))) if sc else 0.0
            hist.append(dict(step=step, minutes=round((time.time() - t0) / 60, 1), **sc))
            print(hist[-1], flush=True)
            if score > best:
                best = score
                torch.save(dict(state=model.state_dict(), mu=mu, sd=sd, fkeys=fkeys, n_mf=n_mf), ck)
    if not os.path.exists(ck):
        torch.save(dict(state=model.state_dict(), mu=mu, sd=sd, fkeys=fkeys, n_mf=n_mf), ck)
    model.load_state_dict(torch.load(ck, weights_only=False)["state"])
    return model, mu, sd, hist


def gbm(S, head):
    tr = [r for r in S[head] if r["split"] == "train"]
    te = [r for r in S[head] if r["split"] == "test"]
    Xtr, Xte = np.array([r["f"] for r in tr]), np.array([r["f"] for r in te])
    if head == "kinds":
        Ytr, Yte = np.array([r["y"] for r in tr]), np.array([r["y"] for r in te])
        P = np.zeros_like(Yte)
        for j in range(len(KINDS)):
            if len(set(Ytr[:, j])) == 2:
                c = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08).fit(Xtr, Ytr[:, j])
                P[:, j] = c.predict_proba(Xte)[:, 1]
        return metrics(Yte, P)
    c = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08).fit(Xtr, [r["y"] for r in tr])
    return metrics([r["y"] for r in te], c.predict_proba(Xte)[:, 1])


def rule_baselines(S, fkeys):
    out = {}
    te = [r for r in S["kinds"] if r["split"] == "test"]
    tr = [r for r in S["kinds"] if r["split"] == "train"]
    Y = np.array([r["y"] for r in te])
    prior = np.tile(np.array([r["y"] for r in tr]).mean(0), (len(te), 1))
    out["kinds_prior"] = metrics(Y, prior)
    idx = [fkeys.index(f"us_kb_{k}") for k in KINDS]
    kb = np.array([[r["f"][i] for i in idx] for r in te], dtype=float) * 0.5 + prior * 0.5
    out["kinds_knowledge_base"] = metrics(Y, kb)
    return out


def eval_moments(model, mu, sd, fkeys, path):
    """The annotated World Championship moments: does the network see plan vs tactic, the plan kind, and whether
    the move played hands the opponent a tactic?"""
    ms = json.load(open(path))
    rows = []
    for m in ms:
        f = features(chess.Board(m["fen"]))
        fv = [f[k] for k in fkeys]
        rows.append(dict(fen=m["fen"], move=None, f=fv, y=0.0))
    pt = predict(model, rows, mu, sd, "tactic")[:, 0]
    pk = predict(model, rows, mu, sd, "kinds")
    rows_m = [dict(fen=m["fen"], move=m["uci"], f=r["f"] + move_feats(m["fen"], m["uci"]), y=0.0) for m, r in zip(ms, rows)]
    pa = predict(model, rows_m, mu, sd, "allows")[:, 0]
    out = []
    kmap = {"break": "break", "attack": "attack", "outpost": "outpost", "file": "file", "trade": "trade", "wedge": "outpost"}
    for m, a, k, al in zip(ms, pt, pk, pa):
        top = [KINDS[j] for j in np.argsort(-k)[:3]]
        out.append(dict(id=m["id"], san=m["san"], type=m["type"], kind=m["kind"], p_tactic=round(float(a), 3),
                        top_kinds=top, kind_hit=kmap.get(m["kind"]) in top if m["type"] == "plan" else None,
                        p_allows_tactic=round(float(al), 3)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--minutes", type=float, default=25)
    ap.add_argument("--max-plans", type=int, default=None)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    plans, eng = load(a.data_dir, a.max_plans)
    S, fkeys = build_sets(plans, eng)
    print({h: (len(v), sum(r["split"] == "test" for r in v)) for h, v in S.items()}, flush=True)
    res = dict(sizes={h: {sp: sum(r["split"] == sp for r in v) for sp in ("train", "val", "test")} for h, v in S.items()})
    res["rules"] = rule_baselines(S, fkeys)
    res["gbm"] = {h: gbm(S, h) for h in S if S[h]}
    print("gbm", json.dumps(res["gbm"])[:600], flush=True)
    model, mu, sd, hist = train_net(S, fkeys, a.minutes, a.out_dir)
    res["net_history"] = hist
    res["net"] = {}
    for h in S:
        te = [r for r in S[h] if r["split"] == "test"]
        if te:
            p = predict(model, te, mu, sd, h)
            res["net"][h] = metrics([r["y"] for r in te], p if h == "kinds" else p[:, 0])
    # plan vs tactic interplay on the test games
    te = [r for r in S["prem"] if r["split"] == "test"]
    if te:
        p = predict(model, te, mu, sd, "prem")[:, 0]
        prem = [r for r in te if r["y"] == 1]
        res["prem_refuted_by_tactic_share"] = round(float(np.mean([bool(r["tactic_refutation"]) for r in prem])), 3) if prem else None
    al = [r for r in S["allows"] if r["split"] == "test"]
    if al:
        res["allows_rate_planless_vs_plan"] = dict(
            planless=round(float(np.mean([r["y"] for r in al if r["planless"]])), 3),
            plan=round(float(np.mean([r["y"] for r in al if not r["planless"]])), 3),
            n_planless=sum(r["planless"] for r in al), n_plan=sum(not r["planless"] for r in al))
    mp = os.path.join(os.path.dirname(__file__), "..", "data", "wc_moments.json")
    if os.path.exists(mp):
        res["moments"] = eval_moments(model, mu, sd, fkeys, mp)
    json.dump(res, open(os.path.join(a.out_dir, "results.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k not in ("net_history", "moments")}, indent=1)[:3000])


if __name__ == "__main__":
    main()
