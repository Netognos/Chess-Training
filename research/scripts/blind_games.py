"""Unseen test games, a different set for every seed (so the coach is never tuned on the games it is scored on).

  python3 scripts/blind_games.py --seed 101 --masters 6 --club 6 --db DIR --out blind.pgn

* masters: random games from a PGN database, at most one per database file (different openings);
* club: Maia-2 plays itself at a random rating between 900 and 1900 (sampled from its human move probabilities).
  These are NOT real games; they stand in for real club games, of which few are available offline.
"""
import argparse
import glob
import io
import os
import random
import sys

import chess
import chess.pgn

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def master_games(rng, db, n):
    files = [f for f in glob.glob(os.path.join(db, "**", "*.pgn"), recursive=True) if os.path.getsize(f) > 5_000_000]
    rng.shuffle(files)
    out = []
    for f in files:
        if len(out) >= n:
            break
        for _ in range(8):
            with open(f, "rb") as h:
                h.seek(rng.randrange(0, os.path.getsize(f) - 200_000))
                txt = h.read(60_000).decode("utf-8", "replace")
            k = txt.find("\n[Event ")
            g = chess.pgn.read_game(io.StringIO(txt[k + 1:])) if k >= 0 else None
            if g and not g.errors and 25 <= len(list(g.mainline_moves())) / 2 <= 65:
                g.headers["Source"] = "masters"
                out.append(g)
                break
    return out


def club_game(rng, k):
    from cu import maia
    we = rng.randrange(900, 1901, 50)
    be = max(900, min(1900, we + rng.randrange(-250, 251, 50)))
    b, g = chess.Board(), chess.pgn.Game()
    g.headers.update(dict(Event="Maia-2 self-play (not a real game)", Site="-", Round=str(k), White=f"Club{k}W", Black=f"Club{k}B",
                          WhiteElo=str(we), BlackElo=str(be), Source="club"))
    node = g
    while not b.is_game_over(claim_draw=True) and b.fullmove_number <= 70:
        p = maia.predict(b.fen(), we if b.turn else be, be if b.turn else we)
        mv = [(u, x) for u, x in p.items() if x >= 0.03] or list(p.items())[:1]
        m = chess.Move.from_uci(rng.choices([u for u, _ in mv], [x for _, x in mv])[0])
        b.push(m)
        node = node.add_variation(m)
    g.headers["Result"] = b.result(claim_draw=True)
    return g


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--masters", type=int, default=6)
    ap.add_argument("--club", type=int, default=6)
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    games, k = master_games(rng, a.db, a.masters), 0
    while sum(g.headers["Source"] == "club" for g in games) < a.club and k < 4 * a.club:
        k += 1
        g = club_game(rng, k)
        if len(list(g.mainline_moves())) >= 40:            # a three-move repetition is no test game
            games.append(g)
    with open(a.out, "w") as h:
        h.write("\n\n".join(str(g) for g in games) + "\n")
    for g in games:
        print(g.headers.get("ECO", "-"), g.headers["White"], "-", g.headers["Black"], g.headers["Result"],
              len(list(g.mainline_moves())) // 2, "moves")
