"""firstlook.js: what is loose, against python-chess on many positions."""
import json
import os
import random
import shutil
import subprocess

import chess
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VAL = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 99}


def loose(b):
    out = set()
    for s, p in b.piece_map().items():
        if p.piece_type == 6:
            continue
        at, df = b.attackers(not p.color, s), b.attackers(p.color, s)
        if at and (not df or min(VAL[b.piece_type_at(a)] for a in at) < VAL[p.piece_type]):
            out.add(chess.square_name(s) + str(p.color == b.turn))
    return sorted(out)


def test_loose_men():
    if not shutil.which("node"):
        pytest.skip("needs Node")
    random.seed(4)
    fens, want = [], []
    for _ in range(12):
        b = chess.Board()
        for _ in range(60):
            if b.is_game_over():
                break
            b.push(random.choice(list(b.legal_moves)))
            fens.append(b.fen())
            want.append(loose(b))
    js = f"""import * as F from "file://{ROOT}/firstlook.js"; import fs from "fs";
const f = JSON.parse(fs.readFileSync(0)); console.log(JSON.stringify(f.map((x) => F.loose(x).map((l) => l.sq + (l.mine ? "True" : "False")).sort())));"""
    r = subprocess.run(["node", "--input-type=module", "-e", js], input=json.dumps(fens), capture_output=True, text=True, check=True)
    got = json.loads(r.stdout)
    assert got == want
