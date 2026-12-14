"""Game review: a PGN in, a JSON file out with everything the Chess Coach app needs to show every move.

    from cu.review import review_pgn
    data = review_pgn(open("game.pgn").read(), nodes=150_000)

For every move: the evaluation before and after, the verdict (best / good / inaccuracy / mistake / blunder), the better
move, why the move played is wrong (the punishing line and what it wins), and lines to step through on a board. For
every middlegame position the full coach runs (dossier -> claims -> text and long-term plan), with arrows for the best
move, the threat, the plan and each long-term step. Opening and endgame moves get the engine part (the app has the
opening book and the endgame tablebase for those phases).

Speed: all engine work of the game is batched over every core (one Stockfish per core) and cached in SQLite, so the
coach's own per-position calls are cache hits. About 1-3 minutes per game on 2 cores at 150k nodes; reruns are instant.
"""
from __future__ import annotations

import io
import json
import math
import os
import time

import chess
import chess.pgn

from . import decide
from . import plan_play as PP
from . import structures as ST
from .dossier import _candidate_moves, collect, wp
from .engine import EnginePool

CFG = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "coach_config.json")))
VAL = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
CLS = ["best", "good", "inaccuracy", "mistake", "blunder"]
SYMBOL = {"best": "", "good": "", "inaccuracy": "?!", "mistake": "?", "blunder": "??"}
COLORS = dict(best="#15781B", played_bad="#c0392b", played_dubious="#d4a017", threat="#e67e22", plan="#1f6fd1",
              step="#7b4fc4", line="#15781B")
DEFAULT_CACHE = os.path.join(os.path.expanduser("~"), ".cache", "chess-coach", "engine.sqlite")
PIECE_NAMES = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook",
               chess.QUEEN: "queen", chess.KING: "king"}


# ------------------------------------------------------------------------------------------------ small helpers
def material(b: chess.Board, col: chess.Color) -> int:
    return sum(v * (len(b.pieces(pt, col)) - len(b.pieces(pt, not col))) for pt, v in VAL.items())


def line_moves(fen: str, pv: list[str], limit: int = 12) -> list[dict]:
    """[{san, uci, fen}] for an engine line; fen is the position after the move."""
    b, out = chess.Board(fen), []
    for u in pv[:limit]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        out.append(dict(san=b.san(m), uci=u))
        b.push(m)
        out[-1]["fen"] = b.fen()
    return out


def line_san(fen: str, pv: list[str], limit: int = 8) -> str:
    b = chess.Board(fen)
    try:
        return b.variation_san([chess.Move.from_uci(u) for u in pv[:limit]])
    except Exception:    # noqa: BLE001
        return ""


def ev(line, white: bool) -> dict:
    """Evaluation from White's side (line is from the side to move; white = White is to move): win% (0-100),
    centipawns, mate (+ White mates)."""
    if line is None:
        return dict(wp=50.0, cp=0, mate=None)
    w = wp(line)
    cp, mate = line.cp, line.mate
    if not white:
        w, cp, mate = 100 - w, (-cp if cp is not None else None), (-mate if mate is not None else None)
    return dict(wp=round(w, 1), cp=cp, mate=mate)


def eval_text(e: dict) -> str:
    if e["mate"] is not None:
        return f"#{e['mate']}" if e["mate"] > 0 else f"#-{-e['mate']}"
    return f"{e['cp'] / 100:+.1f}" if e["cp"] is not None else "0.0"


def accuracy(loss: float) -> float:
    """Lichess-style move accuracy from the win% the move gave away."""
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * loss) - 3.1669))


def swing_words(n: int) -> str:
    if n >= 9:
        return "the queen" if n < 12 else "decisive material"
    if n >= 5:
        return "a rook" if n == 5 else "an exchange and more"
    if n >= 3:
        return "a piece"
    if n == 2:
        return "two pawns"
    if n == 1:
        return "a pawn"
    return ""


def consequence(fen: str, pv: list[str], col: chess.Color, plies: int = 10) -> str:
    """What a line does for `col` in material, counted at the last quiet point of the line (no capture pending, no
    check), so a capture at the end of a line whose recapture is cut off does not count; or a mate."""
    b = chess.Board(fen)
    before = material(b, col)
    ms, t = [], b.copy(stack=False)
    for u in pv[:plies]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in t.legal_moves:
            break
        ms.append(m)
        t.push(m)
    n_at = 0
    for i, m in enumerate(ms):
        b.push(m)
        if b.is_checkmate():
            return "mate"
        nxt = ms[i + 1] if i + 1 < len(ms) else None
        if nxt is not None and not b.is_check() and not b.is_capture(nxt):
            n_at = material(b, col) - before
    return swing_words(abs(n_at)) if n_at > 0 else ""


def _arrow(u: str, color: str, label: str | None = None, opacity: float = 0.85) -> dict:
    a = dict(**{"from": u[:2], "to": u[2:4]}, color=color, opacity=opacity)
    if label:
        a["label"] = label
    return a


# ------------------------------------------------------------------------------------------------ batching
def warm(pool: EnginePool, boards: list[chess.Board], moves: list[str | None], nodes: int) -> None:
    """Run every search that collect() will ask for, for all positions at once (spread over all workers)."""
    from .piece_values import without
    mp2, mp1 = [], []
    for b, mv in zip(boards, moves):
        nb = None
        if not b.is_check():
            nb = b.copy(stack=False)
            nb.push(chess.Move.null())
            nb.ep_square = None
            if not nb.is_valid():
                nb = None
        for board in [b] + ([nb] if nb is not None else []):
            for c in _candidate_moves(board):
                for u in c["moves"]:
                    a = board.copy(stack=False)
                    a.push(chess.Move.from_uci(u))
                    if not a.is_game_over():
                        mp2.append(a.fen())
        if nb is not None:
            mp2.append(nb.fen())
        if mv:
            a = b.copy(stack=False)
            a.push(chess.Move.from_uci(mv))
            if not a.is_game_over():
                mp2.append(a.fen())
        bal = ST.pawn_balance(b)
        mp1.append(b.fen())
        for side, wishes in bal["trades"].items():
            col = chess.WHITE if side == "white" else chess.BLACK
            for w in wishes:
                if w["what"] == "queens":
                    prs = [(x, y) for x in b.pieces(chess.QUEEN, col) for y in b.pieces(chess.QUEEN, not col)]
                else:
                    mins = [s for pt in (chess.KNIGHT, chess.BISHOP) for s in b.pieces(pt, col)]
                    om = [s for pt in (chess.KNIGHT, chess.BISHOP) for s in b.pieces(pt, not col)]
                    prs = [(x, y) for x in mins for y in om]
                for x, y in prs:
                    mp1.append(without(b, [x, y]).fen())
    if mp2:
        pool.analyse(list(dict.fromkeys(mp2)), nodes=nodes, multipv=2)
    if mp1:
        pool.analyse(list(dict.fromkeys(mp1)), nodes=nodes)


# ------------------------------------------------------------------------------------------------ explanations
def explain(b: chess.Board, mv: chess.Move, before, after, cls: str, loss: float) -> tuple[str, dict | None, dict | None]:
    """A short verdict for any move (every phase), the better line and the punishing line."""
    us = b.turn
    san = b.san(mv)
    best = before.lines[0] if before and before.lines else None
    best_line = refute = None
    parts = []
    if best and best.pv and best.pv[0] == mv.uci():
        parts.append(f"{san} is the engine's choice.")
    elif best and best.pv:
        bsan = b.san(chess.Move.from_uci(best.pv[0]))
        best_line = dict(name=f"Better: {bsan}", kind="best", start=b.fen(), moves=line_moves(b.fen(), best.pv))
        if cls in ("best", "good"):
            parts.append(f"{san} is {'fine' if cls == 'good' else 'as good as the best move'}"
                         + (f"; {bsan} was a little more precise." if cls == "good" else "."))
        else:
            gain = consequence(b.fen(), best.pv, us)
            parts.append(f"{san} is {'an' if cls == 'inaccuracy' else 'a'} {cls} (it gives away {loss:.0f}% of the "
                         f"winning chances). Better was {bsan}"
                         + (f", which {'mates' if gain == 'mate' else 'wins ' + gain}" if gain else "") + ".")
    a = b.copy(stack=False)
    a.push(mv)
    if a.is_checkmate():
        return f"{san} is checkmate.", None, None
    rep = after.lines[0] if after and after.lines else None
    if rep and rep.pv and cls not in ("best", "good"):
        rsan = a.san(chess.Move.from_uci(rep.pv[0]))
        loss_what = consequence(b.fen(), [mv.uci()] + rep.pv, not us)   # counted from before the move played
        mate_in = rep.mate if rep.mate is not None and rep.mate > 0 else None
        refute = dict(name=f"Why {san} fails: {rsan}", kind="refutation", start=b.fen(),
                      moves=[dict(san=san, uci=mv.uci(), fen=a.fen())] + line_moves(a.fen(), rep.pv))
        if mate_in:
            parts.append(f"It allows mate in {mate_in}: {line_san(a.fen(), rep.pv, 2 * mate_in)}.")
        elif loss_what:
            parts.append(f"The answer {rsan} wins {loss_what} for the opponent: "
                         f"{line_san(a.fen(), rep.pv, 6)}.")
        else:
            parts.append(f"The opponent answers {rsan} ({line_san(a.fen(), rep.pv, 6)}) and is better off than "
                         f"after {b.san(chess.Move.from_uci(best.pv[0])) if best and best.pv else 'the best move'}.")
    return " ".join(parts), best_line, refute


def plan_arrows(d: dict, cl: list[dict], steps: list[dict]) -> tuple[list, list, list]:
    """Arrows and marked squares for the coach's claims and long-term steps, plus per-step arrows."""
    b = chess.Board(d["fen"])
    us = b.turn
    root = decide._root(d, "base")
    arrows, marks, per_step = [], {}, []
    th = next((x for x in cl if x["type"] == "threat"), None)
    if th and th.get("line"):
        arrows.append(dict(_arrow(th["line"][0], COLORS["threat"]), layer="threat"))
    tp = next((x for x in cl if x["type"] == "the_plan"), None)
    if tp and root:
        bb, n = chess.Board(d["fen"]), 0
        for u in root[0]["pv"][:8]:
            m = chess.Move.from_uci(u)
            if bb.turn == us:
                n += 1
                arrows.append(dict(_arrow(u, COLORS["plan"], str(n)), layer="plan"))
                if u == tp["move"]:
                    break
            bb.push(m)
    for s in steps:
        sa, sm = [], {}
        if s.get("move"):
            sa.append(_arrow(s["move"], COLORS["step"]))
        elif s.get("square"):
            sq = chess.parse_square(s["square"])
            frm = None
            mt = __import__("re").search(r"from ([a-h][1-8]) to", s["text"])
            if mt:
                frm = mt.group(1)
            else:
                best_d = 99
                for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                    for p in b.pieces(pt, us):
                        dd = chess.square_distance(p, sq) + (0 if pt == chess.KNIGHT else 1)
                        if p != sq and dd < best_d:
                            best_d, frm = dd, chess.square_name(p)
            if frm and frm != s["square"]:
                sa.append(_arrow(frm + s["square"], COLORS["step"]))
            sm[s["square"]] = "hl"
        elif s.get("file"):
            rooks = list(b.pieces(chess.ROOK, us))
            if rooks:
                r = rooks[0]
                to = chess.square(chess.FILE_NAMES.index(s["file"]), chess.square_rank(r))
                if to != r:
                    sa.append(_arrow(chess.square_name(r) + chess.square_name(to), COLORS["step"]))
            for rk in range(8):
                sm[f"{s['file']}{rk + 1}"] = "file"
        elif s.get("to"):
            t = chess.parse_square(s["to"])
            f, r = chess.square_file(t), chess.square_rank(t)
            step = -1 if us == chess.WHITE else 1
            rr = r + step
            while 0 <= rr <= 7:
                p = b.piece_at(chess.square(f, rr))
                if p:
                    if p.piece_type == chess.PAWN and p.color == us:
                        sa.append(_arrow(chess.square_name(chess.square(f, rr)) + s["to"], COLORS["step"]))
                    break
                rr += step
            sm[s["to"]] = "hl"
        per_step.append(dict(text=s["text"], step=s["step"], arrows=sa, marks=sm))
        marks.update(sm)
    return arrows, marks, per_step


# ------------------------------------------------------------------------------------------------ the review
def review_game(game: chess.pgn.Game, pool: EnginePool, nodes: int = 150_000, coach: str = "middlegame",
                side: str | None = None, progress=None) -> dict:
    t0 = time.time()
    say = progress or (lambda *_: None)
    moves = list(game.mainline_moves())
    boards = [game.board()]
    for m in moves:
        nb = boards[-1].copy()
        nb.push(m)
        boards.append(nb)
    fens = [x.fen() for x in boards]
    live = [f for f, x in zip(fens, boards) if not x.is_game_over()]
    say(f"engine: {len(live)} positions")
    res = dict(zip(live, pool.analyse(live, nodes=nodes, multipv=5)))
    phases = [PP.phase(x) for x in boards]
    want = {"white": chess.WHITE, "black": chess.BLACK}.get((side or "").lower())
    full = [i for i in range(len(moves)) if coach != "none" and (coach == "all" or phases[i] == "middlegame")
            and (want is None or boards[i].turn == want)]
    if full:
        say(f"coach: {len(full)} positions")
        warm(pool, [boards[i] for i in full], [moves[i].uci() for i in full], nodes)
    plies = []
    tot = {"white": [0.0, 0, 0, 0, 0], "black": [0.0, 0, 0, 0, 0]}   # accuracy sum, n, ?!, ?, ??
    for i, mv in enumerate(moves):
        b = boards[i]
        col = "white" if b.turn else "black"
        before, after = res.get(fens[i]), res.get(fens[i + 1])
        e0 = ev(before.best if before else None, b.turn == chess.WHITE)
        e1 = ev(after.best if after else None, boards[i + 1].turn == chess.WHITE) if not boards[i + 1].is_game_over() else (
            dict(wp=100.0 if b.turn else 0.0, cp=None, mate=0) if boards[i + 1].is_checkmate() else dict(wp=50.0, cp=0, mate=None))
        mover0 = e0["wp"] if b.turn else 100 - e0["wp"]
        mover1 = e1["wp"] if b.turn else 100 - e1["wp"]
        loss = max(0.0, mover0 - mover1)
        if before and before.lines and before.lines[0].pv and before.lines[0].pv[0] == mv.uci():
            loss = 0.0
        cls = CLS[decide._cls(loss)]
        text, best_line, refute = explain(b, mv, before, after, cls, loss)
        t = tot[col]
        t[0] += accuracy(loss)
        t[1] += 1
        if cls in ("inaccuracy", "mistake", "blunder"):
            t[{"inaccuracy": 2, "mistake": 3, "blunder": 4}[cls]] += 1
        arrows = []
        if best_line and best_line["moves"]:
            arrows.append(dict(_arrow(best_line["moves"][0]["uci"], COLORS["best"]), layer="best"))
        played_col = COLORS["best"] if cls == "best" else "#5b8f5e" if cls == "good" else \
            COLORS["played_dubious"] if cls == "inaccuracy" else COLORS["played_bad"]
        arrows.append(dict(_arrow(mv.uci(), played_col, opacity=0.6 if cls in ("best", "good") else 0.9), layer="played"))
        p = dict(ply=i + 1, num=f"{i // 2 + 1}{'.' if b.turn else '...'}", san=b.san(mv), uci=mv.uci(),
                 color=col[0], fen=fens[i], fen_after=fens[i + 1], phase=phases[i], eval=e0, eval_after=e1,
                 loss=round(loss, 1), cls=cls, symbol=SYMBOL[cls], text=text, arrows=arrows, marks={},
                 lines=[x for x in (best_line, refute) if x], coach=None, steps=[])
        if before and len(before.lines) > 1:
            p["alternatives"] = [dict(san=b.san(chess.Move.from_uci(x.pv[0])), uci=x.pv[0],
                                      eval=ev(x, b.turn == chess.WHITE), line=line_san(fens[i], x.pv, 6),
                                      moves=line_moves(fens[i], x.pv, 10))
                                 for x in before.lines[:3] if x.pv]
        if i in full:
            try:
                d = collect(pool, b, mv.uci(), [m.uci() for m in moves[i + 1:i + 7]], base=nodes, deep=None)
                cl = decide.claims(d, CFG)
                secs = decide.render(d, cl, CFG, sections=True)
                steps = decide.setup_plan(d, cl, CFG)
                pa, pm, per = plan_arrows(d, cl, steps)
                p["coach"] = [dict(title=t_, text=x_) for t_, x_ in secs]
                p["arrows"] += pa
                p["marks"] = pm
                p["steps"] = per
                root = decide._root(d, "base")
                tp = next((x for x in cl if x["type"] == "the_plan"), None)
                if tp and root:
                    p["lines"].append(dict(name=f"Plan: {tp['text']}", kind="plan", start=fens[i],
                                           moves=line_moves(fens[i], root[0]["pv"])))
                th = next((x for x in cl if x["type"] == "threat"), None)
                if th and th.get("line") and d.get("null"):
                    p["lines"].append(dict(name=f"The threat: {th['san']}", kind="threat", start=d["null"]["fen"],
                                           moves=line_moves(d["null"]["fen"], th["line"])))
                ho = next((x for x in cl if x["type"] == "hands_over"), None)
                if ho and ho.get("value"):
                    p["text"] += f" It hands the opponent a tactic ({ho['reply']})."
            except Exception as e:   # noqa: BLE001  (a coach failure must not lose the engine review)
                p["coach_error"] = str(e)
        plies.append(p)
        if full and i in full:
            say(f"  {p['num']}{p['san']} {cls}")
    summary = {}
    for col, t in tot.items():
        summary[col] = dict(accuracy=round(t[0] / t[1], 1) if t[1] else None, moves=t[1], inaccuracies=t[2],
                            mistakes=t[3], blunders=t[4])
    key = sorted([p for p in plies if p["cls"] in ("mistake", "blunder")], key=lambda p: -p["loss"])[:6]
    h = dict(game.headers)
    first = {ph: next((i for i, x in enumerate(phases) if x == ph), None) for ph in ("middlegame", "endgame")}
    end_fen = fens[-1]
    return dict(version=1, headers=h, start_fen=fens[0], end_fen=end_fen, result=h.get("Result", "*"),
                engine=dict(name="Stockfish", nodes=nodes, coach=coach), summary=summary,
                key_moments=[p["ply"] for p in sorted(key, key=lambda p: p["ply"])],
                phase_start={k: (v + 1 if v is not None else None) for k, v in first.items()},
                plies=plies, seconds=round(time.time() - t0, 1))


def review_pgn(text: str, nodes: int = 150_000, workers: int | None = None, cache_path: str | None = DEFAULT_CACHE,
               coach: str = "middlegame", side: str | None = None, progress=None, pool: EnginePool | None = None) -> list[dict]:
    games = []
    f = io.StringIO(text)
    while True:
        g = chess.pgn.read_game(f)
        if g is None:
            break
        if list(g.mainline_moves()):
            games.append(g)
    if pool is not None:
        return [review_game(g, pool, nodes, coach, side, progress) for g in games]
    with EnginePool(workers=workers, cache_path=cache_path) as pl:
        return [review_game(g, pl, nodes, coach, side, progress) for g in games]
