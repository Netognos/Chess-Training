"""Models that read a puzzle (boards along the solution + the moves) and output the idea.

Two families, selectable per generation:
  * "tf"  : a transformer over 64 square tokens (+ a summary token). Each square token sees the piece on that square
            in every board along the line and whether a move started or ended there. Attention and square tokens are
            directly inspectable ("which squares did it look at?").
  * "cnn" : a residual CNN over 8x8 planes (all boards one-hot + move planes).
Heads:
  themes  (main)        Lichess motif themes, multi-label, from the summary vector
  meta    (aux)         phase / length / advantage tags
  det     (guideline)   our rule detectors' concepts on the same line
  detsq   (guideline)   per square: is it one of the detectors' evidence squares?
"""
from __future__ import annotations

import torch
import torch.nn as nn

from .encode import NB, NM


class SquareInput(nn.Module):
    def __init__(self, d: int, e: int = 16, use_slots: int = NB):
        super().__init__()
        self.use_slots = use_slots
        self.piece = nn.Embedding(13, e)
        self.slot = nn.Parameter(torch.zeros(use_slots, e))
        self.proj = nn.Linear(use_slots * e + 2 * NM + NM, d)
        self.pos = nn.Parameter(torch.randn(64, d) * 0.02)

    def forward(self, boards, moves, nply):
        # boards [B, NB, 64] long; moves [B, NM, 2] long (64 = none); nply [B]
        B = boards.shape[0]
        x = self.piece(boards[:, :self.use_slots]) + self.slot[None, :, None, :]      # B, S, 64, e
        x = x.permute(0, 2, 1, 3).reshape(B, 64, -1)
        mf = torch.zeros(B, NM, 65, device=boards.device)
        mt = torch.zeros(B, NM, 65, device=boards.device)
        mf.scatter_(2, moves[:, :, :1], 1.0)
        mt.scatter_(2, moves[:, :, 1:], 1.0)
        # "this square is touched by ply k" with k shared (from OR to), plus separate from/to flags
        touch = (mf + mt)[:, :, :64].permute(0, 2, 1)
        x = torch.cat([x, mf[:, :, :64].permute(0, 2, 1), mt[:, :, :64].permute(0, 2, 1), touch], -1)
        return self.proj(x) + self.pos[None]


class TF(nn.Module):
    def __init__(self, n_themes, n_meta, n_det, d=128, layers=4, heads=4, ff=2, dropout=0.1, e=16, slots=NB):
        super().__init__()
        self.inp = SquareInput(d, e, slots)
        self.cls = nn.Parameter(torch.zeros(1, 1, d))
        layer = nn.TransformerEncoderLayer(d, heads, ff * d, dropout, batch_first=True, norm_first=True,
                                           activation="gelu")
        self.enc = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(d)
        self.h_theme = nn.Linear(d, n_themes)
        self.h_meta = nn.Linear(d, n_meta)
        self.h_det = nn.Linear(d, n_det)
        self.h_sq = nn.Linear(d, 1)

    def forward(self, boards, moves, nply, return_repr=False):
        x = self.inp(boards, moves, nply)
        x = torch.cat([self.cls.expand(x.shape[0], -1, -1), x], 1)
        x = self.norm(self.enc(x))
        z, sq = x[:, 0], x[:, 1:]
        out = dict(themes=self.h_theme(z), meta=self.h_meta(z), det=self.h_det(z), detsq=self.h_sq(sq).squeeze(-1))
        if return_repr:
            out["z"], out["sq"] = z, sq
        return out


class ResBlock(nn.Module):
    def __init__(self, c):
        super().__init__()
        self.c1, self.c2 = nn.Conv2d(c, c, 3, padding=1), nn.Conv2d(c, c, 3, padding=1)
        self.b1, self.b2 = nn.BatchNorm2d(c), nn.BatchNorm2d(c)

    def forward(self, x):
        y = torch.relu(self.b1(self.c1(x)))
        return torch.relu(x + self.b2(self.c2(y)))


class CNN(nn.Module):
    def __init__(self, n_themes, n_meta, n_det, d=96, layers=6, slots=NB, pool="meanmax", **_):
        super().__init__()
        self.slots = slots
        self.pool = pool
        if pool == "attn":
            self.att = nn.Conv2d(d, 4, 1)          # 4 learned "where to look" maps
        self.stem = nn.Sequential(nn.Conv2d(13 * slots + 2 * NM, d, 3, padding=1), nn.BatchNorm2d(d), nn.ReLU())
        self.body = nn.Sequential(*[ResBlock(d) for _ in range(layers)])
        zd = 2 * d + (4 * d if pool == "attn" else 0)
        self.h_theme = nn.Linear(zd, n_themes)
        self.h_meta = nn.Linear(zd, n_meta)
        self.h_det = nn.Linear(zd, n_det)
        self.h_mat = nn.Linear(zd, 1)
        self.h_sq = nn.Conv2d(d, 1, 1)

    def forward(self, boards, moves, nply, return_repr=False):
        B = boards.shape[0]
        oh = torch.nn.functional.one_hot(boards[:, :self.slots], 13).float()          # B, S, 64, 13
        oh = oh.permute(0, 1, 3, 2).reshape(B, -1, 8, 8)
        mf = torch.zeros(B, NM, 65, device=boards.device)
        mt = torch.zeros(B, NM, 65, device=boards.device)
        mf.scatter_(2, moves[:, :, :1], 1.0)
        mt.scatter_(2, moves[:, :, 1:], 1.0)
        mp = torch.cat([mf[:, :, :64], mt[:, :, :64]], 1).reshape(B, -1, 8, 8)
        h = self.body(self.stem(torch.cat([oh, mp], 1)))
        z = torch.cat([h.mean((2, 3)), h.amax((2, 3))], 1)
        if self.pool == "attn":
            a = torch.softmax(self.att(h).reshape(B, 4, 64), -1)                      # B, 4, 64
            z = torch.cat([z, torch.einsum("bkq,bcq->bkc", a, h.reshape(B, h.shape[1], 64)).reshape(B, -1)], 1)
        out = dict(themes=self.h_theme(z), meta=self.h_meta(z), det=self.h_det(z), mat=self.h_mat(z).squeeze(-1),
                   detsq=self.h_sq(h).reshape(B, 64))
        if return_repr:
            out["z"], out["sq"] = z, h.reshape(B, h.shape[1], 64).permute(0, 2, 1)
        return out


def build(cfg: dict, vocab: dict) -> nn.Module:
    kw = dict(n_themes=len(vocab["themes"]), n_meta=len(vocab["meta"]), n_det=len(vocab["det"]) + cfg.get("extra_det", 0))
    if cfg["arch"] == "tf":
        return TF(**kw, d=cfg["d"], layers=cfg["layers"], heads=cfg["heads"], ff=cfg.get("ff", 2),
                  dropout=cfg.get("dropout", 0.1), e=cfg.get("e", 16), slots=cfg.get("slots", NB))
    return CNN(**kw, d=cfg["d"], layers=cfg["layers"], slots=cfg.get("slots", NB), pool=cfg.get("pool", "meanmax"))
