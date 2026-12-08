"""Idea-without-moves experiment: describe the plan of a puzzle in words, WITHOUT naming any move, so that a third
party who only has the position and the description can find the solution.

  * check_hint(): the rule a description must obey
      - no move notation of any kind (SAN, UCI, castling, "x" captures, "...e5")
      - the first solution move's FROM and TO squares may not appear
      - no phrase of the form "<piece> to <square>" / "<piece> takes" / "<square> to <square>"
  * template_hint(): a description built from the structure only (idea network + rule detectors + the solution line's
    outcome). Allowed content: the idea (motif), the goal (mate / what is won), the targets (enemy units the line
    attacks, by square, unless that square is forbidden), the kind of first move (check / capture / quiet), the key
    piece TYPE (not its square).
usage: python -m chessml.hint --build N   (sample from the held-out split, write benchmarks/ml/hint_test/)
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys

import chess
import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "research"))
from cu import concepts as C  # noqa: E402

from .encode import encode  # noqa: E402
from .model import build  # noqa: E402
from .train import MOTIFS, OPTS, vocab  # noqa: E402

OUT = os.path.join(HERE, "..", "..", "benchmarks", "ml", "hint_test")
SAN = re.compile(r"(?<![\w])(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8]|[a-h][1-8][a-h][1-8]|O-O(?:-O)?|0-0(?:-0)?)"
                 r"(?:=[QRBN])?[+#]?(?![\w])")
SQ = re.compile(r"(?<![\w])([a-h][1-8])(?![\w])")
MOVEPHRASE = re.compile(r"\b(king|queen|rook|bishop|knight|pawn)\s+(to|takes|captures on|goes to|lands on|jumps to)\s+[a-h][1-8]"
                        r"|\b[a-h][1-8]\s*(-|to)\s*[a-h][1-8]", re.I)

MECH = {
    "fork": "a single attacker hits two enemy units at once, and only one of them can be saved",
    "pin": "an enemy piece is pinned: it is tied to something more valuable standing behind it",
    "skewer": "a valuable enemy unit is attacked so that, once it gets out of the way, the unit behind it falls",
    "discoveredAttack": "a line opens and unmasks an attack by a piece that was hidden behind another",
    "deflection": "force an enemy defender away from the square or piece it has to guard",
    "attraction": "lure an enemy unit (often the king) onto a square where it gets hit",
    "hangingPiece": "an enemy unit is simply insufficiently protected and can be won",
    "sacrifice": "material is given up first; the return comes a little later",
    "quietMove": "the key is not a check or capture but a calm idea that creates an unstoppable threat",
    "defensiveMove": "first neutralise the opponent's threat; the gain comes from defending accurately",
    "trappedPiece": "an enemy piece has no safe squares left and can be won",
    "backRankMate": "the enemy king is stuck on its back rank behind its own pawns",
    "mate": "the enemy king can be mated by force",
    "advancedPawn": "a far-advanced pawn is the key: promotion decides",
    "intermezzo": "before the expected recapture, an in-between threat changes everything",
    "capturingDefender": "remove the piece that defends a target, then take the target",
    "doubleCheck": "a double check: the king is attacked twice and has to go",
    "xRayAttack": "a piece works through an enemy piece along a line",
    "clearance": "a square or line has to be cleared so that another piece can use it",
    "interference": "a piece lands between an enemy piece and the square or piece it defends",
}
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def check_hint(text: str, board: chess.Board, first: chess.Move) -> list[str]:
    bad = []
    for m in SAN.findall(text):
        if not re.fullmatch(r"[a-h][1-8]", m):
            bad.append(f"move notation '{m}'")
    forb = {chess.square_name(first.from_square), chess.square_name(first.to_square)}
    for q in SQ.findall(text):
        if q in forb:
            bad.append(f"names the first move's square {q}")
    if MOVEPHRASE.search(text):
        bad.append(f"move phrase '{MOVEPHRASE.search(text).group(0)}'")
    return bad


L2_OWN = re.compile(r"\byour\s+(?:own\s+)?(?:light-squared\s+|dark-squared\s+|[a-h]-)?(queen|rook|bishop|knight|pawn|pieces?|rooks|knights|bishops|pawns)\b", re.I)
L2_VERBS = re.compile(r"\b(put|place|move|moving|push|pushing|play|jump|bring|swing|sacrifice your|give up your|take with|capture with|"
                      r"start with|starts with|first move|begin with|check(?:ing)? from|with check|two squares|one square|"
                      r"advance|lift|retreat|step)\b", re.I)


def check_hint_l2(text: str, board: chess.Board, first: chess.Move) -> list[str]:
    """Level 2 = idea only: level-1 rules plus no own piece type, no instruction verbs, nothing about the first move."""
    bad = check_hint(text, board, first)
    if L2_OWN.search(text):
        bad.append(f"names your own piece '{L2_OWN.search(text).group(0)}'")
    if L2_VERBS.search(text):
        bad.append(f"instruction / move description '{L2_VERBS.search(text).group(0)}'")
    return bad


def template_hint_l2(model, voc, fen_before, moves) -> str:
    """Idea, goal and targets only (drops the key piece and the kind of first move)."""
    full = template_hint(model, voc, fen_before, moves)
    keep = [s for s in re.split(r"(?<=\.)\s+", full) if not s.startswith("It starts with") and not s.startswith("Key point")]
    return " ".join(keep)


def load_model(run="g10_final3"):
    ck = torch.load(os.path.join(HERE, "..", "runs", run, "ckpt_final.pt"), weights_only=False)
    voc = vocab()
    OPTS.clear()
    m = build({**ck["cfg"], "extra_det": 2 if ck["cfg"].get("newdet") else 0}, voc)
    m.load_state_dict(ck["state"], strict=False)
    m.eval()
    return m, voc


@torch.no_grad()
def idea_probs(model, voc, fen_before, moves):
    boards, mv, n, _, _ = encode(fen_before, moves)
    o = model(torch.from_numpy(boards[None].astype(np.int64)), torch.from_numpy(mv[None].astype(np.int64)),
              torch.tensor([n]))
    p = torch.sigmoid(o["themes"])[0].numpy()
    return {t: float(p[voc["themes"].index(t)]) for t in MOTIFS if t in voc["themes"]}


def material_outcome(start: chess.Board, line: list[str]) -> tuple[str, bool]:
    b = start.copy()
    us = b.turn
    bal0 = sum(VAL[p.piece_type] * (1 if p.color == us else -1) for p in b.piece_map().values())
    for u in line:
        b.push_uci(u)
    if b.is_checkmate():
        return "mate", True
    bal1 = sum(VAL[p.piece_type] * (1 if p.color == us else -1) for p in b.piece_map().values())
    d = bal1 - bal0
    # name the biggest enemy unit that disappeared
    before = {pt: len(start.pieces(pt, not us)) for pt in VAL}
    after = {pt: len(b.pieces(pt, not us)) for pt in VAL}
    lost = [pt for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN) if after[pt] < before[pt]]
    if d >= 2 and lost:
        return f"you win material (the opponent loses a {C.NAME[lost[0]]})", False
    if d >= 1:
        return "you come out a pawn or more ahead", False
    return "the position improves decisively even without winning material at once", False


def template_hint(model, voc, fen_before, moves) -> str:
    b = chess.Board(fen_before)
    b.push_uci(moves[0])
    start = b.copy()
    sol = moves[1:]
    first = chess.Move.from_uci(sol[0])
    forb = {first.from_square, first.to_square}
    probs = idea_probs(model, voc, fen_before, moves)
    ranked = sorted(probs.items(), key=lambda t: -t[1])
    main = [t for t, p in ranked[:3] if p >= 0.35 and t != "mate"] or [ranked[0][0]]
    goal, is_mate = material_outcome(start, sol)
    parts = []
    idea_txt = "; ".join(f"{t}: {MECH[t]}" for t in main[:2] if t in MECH)
    parts.append(f"The idea ({', '.join(main[:2])}): {idea_txt}.")
    parts.append("The goal: force mate." if is_mate else f"The goal: {goal}.")
    # targets = enemy units the solver's moves attack/capture along the line (not the forbidden squares)
    us = start.turn
    targets, x = [], start.copy()
    for k, u in enumerate(sol):
        m = chess.Move.from_uci(u)
        if k % 2 == 0:
            y = x.copy()
            y.push(m)
            for q in y.attacks(m.to_square):
                p = y.piece_at(q)
                if p and p.color != us and q not in forb and VAL[p.piece_type] >= 3 or (p and p.piece_type == chess.KING and p.color != us):
                    s = f"the {C.NAME[p.piece_type]} on {chess.square_name(q)}" if q not in forb else f"the {C.NAME[p.piece_type]}"
                    if p.piece_type == chess.KING and any("king" in t for t in targets):
                        continue
                    if s not in targets:
                        targets.append(s)
        x.push(m)
    if targets:
        parts.append("Targets: " + ", ".join(targets[:3]) + ".")
    kind = "a check" if start.gives_check(first) else ("a capture" if start.is_capture(first) else "a quiet move (no check, no capture)")
    piece = C.NAME[start.piece_type_at(first.from_square)]
    parts.append(f"It starts with {kind} by your {piece}.")
    # detectors on the line: one concrete fact about the defence, without squares of the first move
    ev = [e for e in C.detect_tactics(start, sol) if e.concept not in ("quiet-move",)]
    if ev and ev[0].detail:
        d = ev[0].detail
        if not any(chess.square_name(q) in d for q in forb) and not SAN.search(d):
            parts.append(f"Key point: {d}.")
    return " ".join(parts)


def sample(n_per_band: int, seed=3):
    ids = set(open(os.path.join(HERE, "..", "data", "hold_ids.txt")).read().split("\n"))
    rows = []
    with open("/home/claude/data_dl/puz.csv") as f:
        r = csv.reader(f)
        next(r)
        for x in r:
            if x[0] in ids and "mateIn1" not in x[7].split():
                rows.append(x)
    rng = np.random.RandomState(seed)
    out = []
    for lo, hi in ((0, 1200), (1200, 1600), (1600, 2000), (2000, 2400), (2400, 4000)):
        band = [x for x in rows if lo <= int(x[3]) < hi]
        for i in rng.choice(len(band), n_per_band, replace=False):
            out.append(band[i])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", type=int, default=8, help="puzzles per rating band")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    model, voc = load_model()
    puzzles, key, hints = [], {}, {}
    for k, x in enumerate(sample(a.build)):
        pid, fen, moves, rating, themes = x[0], x[1], x[2].split(), int(x[3]), x[7]
        b = chess.Board(fen)
        b.push_uci(moves[0])
        tag = f"Q{k + 1:02d}"
        puzzles.append(dict(q=tag, fen=b.fen(), to_move="White" if b.turn else "Black",
                            last_move=chess.Board(fen).san(chess.Move.from_uci(moves[0]))))
        key[tag] = dict(id=pid, rating=rating, themes=themes, fen_before=fen, moves=moves,
                        first_san=b.san(chess.Move.from_uci(moves[1])))
        h = template_hint(model, voc, fen, moves)
        bad = check_hint(h, b, chess.Move.from_uci(moves[1]))
        hints[tag] = dict(hint=h, violations=bad)
    json.dump(puzzles, open(os.path.join(OUT, "puzzles.json"), "w"), indent=1)
    json.dump(hints, open(os.path.join(OUT, "hints_template.json"), "w"), indent=1)
    json.dump(key, open("/tmp/hint_key.json", "w"), indent=1)     # kept out of the repo until the solvers are done
    print(len(puzzles), "puzzles;", sum(bool(h["violations"]) for h in hints.values()), "template hints with violations")
    for t in list(hints)[:4]:
        print(t, hints[t])


def cli_check():
    """python -m chessml.hint check Q07 'text'  -> PASS or the violations (uses the private key)."""
    tag, text = sys.argv[2], sys.argv[3]
    lvl2 = len(sys.argv) > 4 and sys.argv[4] == "--l2"
    k = json.load(open("/tmp/hint_key.json"))[tag]
    b = chess.Board(k["fen_before"])
    b.push_uci(k["moves"][0])
    v = (check_hint_l2 if lvl2 else check_hint)(text, b, chess.Move.from_uci(k["moves"][1]))
    print("PASS" if not v else "FAIL: " + "; ".join(v))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        cli_check()
    else:
        main()
