"""Fast game review: Lichess-style engine pass, then explanations for the critical moves only.

usage: python scripts/review_game.py GAME.pgn --out OUT.json [--md OUT.md] [--nodes 300000] [--cache cache.sqlite]
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chess  # noqa: E402

from cu.engine import EnginePool  # noqa: E402
from cu.gameanalysis import Settings, analyse_game, game_positions  # noqa: E402
from cu.knowledge import KnowledgeBase  # noqa: E402
from cu.understand import explain_move, render  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pgn")
    ap.add_argument("--out", required=True)
    ap.add_argument("--md")
    ap.add_argument("--nodes", type=int, default=300_000)
    ap.add_argument("--explain-nodes", type=int, default=300_000)
    ap.add_argument("--cache")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--polyglot", help="optional polyglot opening book (e.g. a GM-games book)")
    ap.add_argument("--deep", action="store_true", help="run the explanation steps on every non-forced move, not only critical ones")
    a = ap.parse_args()
    txt = open(a.pgn).read()
    t0 = time.perf_counter()
    kb = KnowledgeBase.load()
    book = kb.book_index()
    t_kb = time.perf_counter() - t0
    with EnginePool(workers=a.workers, cache_path=a.cache) as pool:
        t1 = time.perf_counter()
        res = analyse_game(pool, txt, Settings(nodes=a.nodes))
        t2 = time.perf_counter()
        game, fens, moves = game_positions(txt)
        mvs = list(game.mainline_moves())
        notes = []
        shown = {"white": [], "black": []}
        for p in res["plies"]:
            f = explain_move(pool, kb, mvs, p["ply"], p, nodes=a.explain_nodes, opening_book=book,
                             polyglot=a.polyglot, deep=a.deep)
            # do not repeat the same "why not X?" for the same side within 8 plies (noise found in the game test)
            if f.get("contrast"):
                f["contrast"] = [c for c in f["contrast"] if c["alt"] not in shown[p["mover"]][-4:]]
                shown[p["mover"]] += [c["alt"] for c in f["contrast"]]
            notes.append(dict(facts=f, text=render(f)))
        t3 = time.perf_counter()
    name = kb.opening_name([m.uci() for m in mvs])
    res["opening"] = name
    res["notes"] = notes
    res["timing"].update(knowledge_s=round(t_kb, 1), engine_s=round(t2 - t1, 1), explain_s=round(t3 - t2, 1),
                         wall_s=round(t3 - t0, 1))
    json.dump(res, open(a.out, "w"), indent=1, default=str)
    if a.md:
        L = [f"# {game.headers.get('White')} - {game.headers.get('Black')}", "",
             f"Opening: {name['eco']} {name['name']}" if name else "", "",
             f"Accuracy White {res['summary']['white']['accuracy_mean']} / Black {res['summary']['black']['accuracy_mean']}. "
             f"Time: {res['timing']['wall_s']} s ({res['timing']['searched']} positions searched, {res['timing']['cached']} from the cache).", ""]
        for p, n in zip(res["plies"], notes):
            num = f"{p['ply'] // 2 + 1}{'.' if p['mover'] == 'white' else '...'}"
            mark = {"blunder": "??", "mistake": "?", "inaccuracy": "?!"}.get(p["cls"], "")
            if n["text"]:
                L.append(f"**{num} {p['san']}{mark}** {n['text']}")
                L.append("")
        open(a.md, "w").write("\n".join(L))
    print(res["timing"])


if __name__ == "__main__":
    main()
