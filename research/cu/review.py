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
SYMBOL = {"best": "", "good": "", "inaccuracy": "?!", "mistake": "?", "blunder": "??", "book": ""}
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
        best_line = dict(name=(f"Engine's choice: {bsan}" if cls in ("best", "good") else f"Better: {bsan}"), kind="best", start=b.fen(), moves=line_moves(b.fen(), best.pv))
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


def route(b: chess.Board, frm: int, to: int, max_len: int = 3) -> list[int] | None:
    """Shortest route of the piece on `frm` to `to` (at most max_len moves) over empty squares that no enemy pawn
    attacks (the last square may hold an enemy piece). Returns the squares after `frm`, or None."""
    p = b.piece_at(frm)
    if p is None or p.piece_type == chess.PAWN:
        return None
    col = p.color
    enemy_pawn_att = chess.SquareSet()
    for q in b.pieces(chess.PAWN, not col):
        enemy_pawn_att |= b.attacks(q)
    base = b.copy(stack=False)
    base.remove_piece_at(frm)
    prev, frontier = {frm: None}, [frm]
    for _ in range(max_len):
        nxt = []
        for s in frontier:
            base.set_piece_at(s, p)
            att = base.attacks(s)
            base.remove_piece_at(s)
            for t in att:
                if t in prev or base.color_at(t) == col:
                    continue
                if t != to and (base.piece_at(t) is not None or t in enemy_pawn_att):
                    continue
                prev[t] = s
                if t == to:
                    path = [t]
                    while prev[path[-1]] != frm:
                        path.append(prev[path[-1]])
                    return list(reversed(path))
                nxt.append(t)
        frontier = nxt
    return None


def _route_arrows(b: chess.Board, frm: int, to: int, color: str) -> list[dict]:
    r = route(b, frm, to)
    if not r:
        return [dict(_arrow(chess.square_name(frm) + chess.square_name(to), color), dash=True)]
    pts = [frm] + r
    return [dict(_arrow(chess.square_name(a) + chess.square_name(c), color), dash=True) for a, c in zip(pts, pts[1:])]


def move_purpose(b: chess.Board, m: chess.Move) -> str:
    """A few words on what a move does."""
    pt = b.piece_type_at(m.from_square)
    us = b.turn
    if b.is_castling(m):
        return "castles: the king to safety, the rook into play"
    words = []
    cap = b.piece_type_at(m.to_square) if not b.is_en_passant(m) else chess.PAWN
    if cap:
        a = b.copy(stack=False)
        a.push(m)
        recap = any(True for _ in a.attackers(not us, m.to_square))
        words.append(("trades " if recap and VAL.get(cap) == VAL.get(pt) else "takes ") + f"the {PIECE_NAMES[cap]}")
    if m.promotion:
        words.append("promotes")
    if b.gives_check(m):
        words.append("check")
    if not words:
        if pt in (chess.KNIGHT, chess.BISHOP) and m.from_square in (
                (chess.B1, chess.G1, chess.C1, chess.F1) if us else (chess.B8, chess.G8, chess.C8, chess.F8)):
            words.append(f"develops the {PIECE_NAMES[pt]}")
        else:
            ks = decide.kinds_of(b.fen(), m.uci()) - {"prophylaxis"}
            if ks:
                k = sorted(ks)[0]
                words.append(decide.KIND_TEXT.get(k, k))
            elif "prophylaxis" in decide.kinds_of(b.fen(), m.uci()):
                words.append("prophylaxis: stops an enemy idea")
            elif pt == chess.PAWN:
                words.append("gains space" if (chess.square_rank(m.to_square) >= 4 if us else chess.square_rank(m.to_square) <= 3)
                             else "a pawn move")
            else:
                words.append(f"improves the {PIECE_NAMES[pt]}")
    return ", ".join(words)


def next_moves(fen: str, pv: list[str], col: chess.Color, color: str, n: int = 3) -> list[dict]:
    """The engine's next n moves for one side, each with its purpose and a numbered arrow (the blue plan)."""
    b, out = chess.Board(fen), []
    for u in pv[:2 * n + 1]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        if b.turn == col:
            last = b.peek() if b.move_stack else None
            purpose = move_purpose(b, m)
            if last is not None and last.to_square == m.to_square and b.is_capture(m):
                purpose = "takes back" + (", check" if b.gives_check(m) else "")
            out.append(dict(san=b.san(m), uci=u, purpose=purpose,
                            arrow=dict(_arrow(u, color, str(len(out) + 1)), layer="plan")))
            if len(out) >= n:
                break
        b.push(m)
    return out


def plan_arrows(d: dict, cl: list[dict], steps: list[dict], nm: list[dict] | None = None) -> tuple[list, list, list]:
    """Arrows for the threat and for each long-term step (routes over several moves), plus whether the engine's next
    moves (nm) carry a step out."""
    b = chess.Board(d["fen"])
    us = b.turn
    arrows, marks, per_step = [], {}, []
    th = next((x for x in cl if x["type"] == "threat"), None)
    if th and th.get("line"):
        arrows.append(dict(_arrow(th["line"][0], COLORS["threat"]), layer="threat"))
    for s in steps:
        sa, sm = [], {}
        if s.get("move"):
            sa.append(dict(_arrow(s["move"], COLORS["step"]), dash=True))
        elif s.get("square"):
            sq = chess.parse_square(s["square"])
            mt = __import__("re").search(r"from ([a-h][1-8]) to", s["text"])
            frm = chess.parse_square(mt.group(1)) if mt else None
            if frm is None:
                best_d = 99
                for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                    for p in b.pieces(pt, us):
                        r = route(b, p, sq)
                        dd = (len(r) if r else 9) + (0 if pt == chess.KNIGHT else 0.5)
                        if p != sq and dd < best_d:
                            best_d, frm = dd, p
            if frm is not None and frm != sq:
                sa += _route_arrows(b, frm, sq, COLORS["step"])
            sm[s["square"]] = "hl"
        elif s.get("file"):
            rooks = list(b.pieces(chess.ROOK, us))
            if rooks:
                r0 = rooks[0]
                to = chess.square(chess.FILE_NAMES.index(s["file"]), chess.square_rank(r0))
                if to != r0:
                    sa += _route_arrows(b, r0, to, COLORS["step"])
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
                        sa.append(dict(_arrow(chess.square_name(chess.square(f, rr)) + s["to"], COLORS["step"]), dash=True))
                    break
                rr += step
            sm[s["to"]] = "hl"
        elif s.get("opp_move"):
            sa.append(dict(_arrow(s["opp_move"], COLORS["threat"]), dash=True))
            sm[s["opp_move"][2:4]] = "hl"
        elif s.get("pawn"):
            p = chess.parse_square(s["pawn"])
            prom = chess.square(chess.square_file(p), 7 if us == chess.WHITE else 0)
            sa.append(dict(_arrow(s["pawn"] + chess.square_name(prom), COLORS["step"]), dash=True))
        elif s["step"] == "king" and b.king(us) is not None:
            tgt = chess.E4 if us == chess.WHITE else chess.E5
            sa += _route_arrows(b, b.king(us), tgt, COLORS["step"])
        # does the engine's next moves carry it out?
        when = None
        if nm and s.get("kind"):
            for k in range(len(nm)):
                if decide.step_hit(s, [(_fen_before(d["fen"], d, nm, k), nm[k]["uci"])]):
                    when = k + 1
                    break
        per_step.append(dict(text=s["text"], step=s["step"], kind=s.get("kind"), arrows=sa, marks=sm, engine_move=when))
        marks.update(sm)
    return arrows, marks, per_step


def _fen_before(fen: str, d: dict, nm: list[dict], k: int) -> str:
    """The position before the engine's k-th own move (replaying the engine line)."""
    root = decide._root(d, "base")
    b = chess.Board(fen)
    if not root:
        return fen
    own = 0
    for u in root[0]["pv"]:
        m = chess.Move.from_uci(u)
        if b.turn == chess.Board(fen).turn:
            if own == k:
                return b.fen()
            own += 1
        b.push(m)
    return b.fen()


# ------------------------------------------------------------------------------------------------ the review
def _own_arrows(fen: str, pv: list[str], col: chess.Color, color: str, n: int = 3, layer: str = "plan") -> list[dict]:
    """Numbered arrows for the first n moves of one side in a line."""
    b, out, k = chess.Board(fen), [], 0
    for u in pv[:2 * n + 2]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        if b.turn == col:
            k += 1
            out.append(dict(_arrow(u, color, str(k)), layer=layer))
            if k >= n:
                break
        b.push(m)
    return out


def _structure_steps(b: chess.Board, col: chess.Color, pv_fen: str, pv: list[str], color: str) -> tuple[str | None, list]:
    """The named pawn structure and its plans for one side (knowledge/structures), with arrows; plans that the
    engine's line also carries out come first and say so."""
    a = ST.analyse(b)
    name = a["named"][0]["name"] if a.get("named") else None
    own = []
    bb = chess.Board(pv_fen)
    for u in pv[:14]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in bb.legal_moves:
            break
        if bb.turn == col:
            own.append((bb.piece_type_at(m.from_square), m))
        bb.push(m)
    out = []
    for p in a["plans"].get(col, []):
        if p["source"].startswith("generic") and len(out) >= 2:
            continue
        arrows, marks, hit = [], {}, False
        if p["kind"] in ("outpost", "blockade") and p.get("squares"):
            sq = chess.parse_square(p["squares"][0])
            occ = b.piece_at(sq)
            if occ and occ.piece_type == chess.PAWN:
                continue
            frm, best_d = None, 99
            for pt in (chess.KNIGHT, chess.BISHOP):
                for q in b.pieces(pt, col):
                    dd = chess.square_distance(q, sq) + (0 if pt == chess.KNIGHT else 1)
                    if dd < best_d:
                        best_d, frm = dd, q
            if frm is not None and frm != sq:
                arrows.append(dict(_arrow(chess.square_name(frm) + p["squares"][0], color), dash=True))
            marks[p["squares"][0]] = "hl"
            hit = any(m.to_square == sq and pt != chess.PAWN for pt, m in own)
        elif p["kind"] in ("break", "majority") and p.get("to"):
            t = chess.parse_square(p["to"])
            step = -1 if col == chess.WHITE else 1
            rr = chess.square_rank(t) + step
            while 0 <= rr <= 7:
                q = b.piece_at(chess.square(chess.square_file(t), rr))
                if q:
                    if q.piece_type == chess.PAWN and q.color == col:
                        arrows.append(dict(_arrow(chess.square_name(chess.square(chess.square_file(t), rr)) + p["to"], color),
                                           dash=True))
                    break
                rr += step
            marks[p["to"]] = "hl"
            hit = any(m.to_square == t and pt == chess.PAWN for pt, m in own)
        elif p["kind"] == "file" and p.get("files"):
            f = p["files"][0]
            for rk in range(8):
                marks[f"{f}{rk + 1}"] = "file"
            rooks = list(b.pieces(chess.ROOK, col))
            if rooks:
                r0 = rooks[0]
                to = chess.square(chess.FILE_NAMES.index(f), chess.square_rank(r0))
                if to != r0:
                    arrows.append(dict(_arrow(chess.square_name(r0) + chess.square_name(to), color), dash=True))
            hit = any(pt == chess.ROOK and chess.FILE_NAMES[chess.square_file(m.to_square)] == f for pt, m in own)
        txt = p["text"].split(": a pawn break")[0].split(": A half-open")[0]
        mc = __import__("re").match(r"the opponent's chain ([a-h][1-8](?:-[a-h][1-8])+).*Base: ([a-h][1-8])", txt, __import__("re").S)
        if mc:
            txt = f"attack the enemy pawn chain {mc.group(1)} at its base, the pawn on {mc.group(2)}"
        txt = txt[0].upper() + txt[1:] if not __import__("re").match(r"[a-h][1-8]", txt) else txt
        out.append(dict(text=txt + (" (the engine's line goes for it)" if hit else ""),
                        arrows=arrows, marks=marks, engine=hit, named=not p["source"].startswith("generic")))
    out.sort(key=lambda x: (not x["engine"], not x["named"]))
    return name, out[:4]


def _cp_side(line, white_view: bool) -> float | None:
    """Centipawns for White from a line of the side to move (mate = +-10000)."""
    if line is None:
        return None
    v = line.cp if line.mate is None else (10000 if line.mate > 0 else -10000)
    return v if white_view else -v


def _sac_job(b: chess.Board, mv: chess.Move):
    """If the move leaves the moved piece en prise (static exchange loses), the opponent's natural capture."""
    from .tactic_words import hanging_after, see_move
    if see_move(b, mv) >= 0:
        return None
    h = hanging_after(b, mv)
    if not h or h[0] != mv.to_square:
        return None
    a = b.copy(stack=False)
    a.push(mv)
    caps = [m for m in a.legal_moves if m.to_square == mv.to_square]
    if not caps:
        return None
    from .tactic_words import VAL
    c = min(caps, key=lambda m: VAL[a.piece_type_at(m.from_square)])
    a.push(c)
    return dict(move=mv.uci(), capture=c.uci(), fen=a.fen(), san=b.san(mv), csan=_san_after(b, mv, c), piece=a.piece_type_at(c.to_square))


def _san_after(b, mv, c):
    a = b.copy(stack=False)
    a.push(mv)
    return a.san(c)


def review_game(game: chess.pgn.Game, pool: EnginePool, nodes: int = 150_000, coach: str = "middlegame",
                side: str | None = None, progress=None, endgame_min_cp: int = 10) -> dict:
    from . import book as BK
    from . import endgame_ideas as EG
    from .tactic_words import NAME as PNAME, motif
    from . import assess as AS
    from .line_effect import why_best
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
    # opening theory: a move is theory while masters played it often (or it is a named line), up to the first deviation
    theo, opening = [], (None, None)
    in_book = boards[0].fen() == chess.STARTING_FEN
    for i, mv in enumerate(moves):
        t = BK.theory(boards[i], mv) if in_book and i < 30 else dict(book=False, games=0, total=0, alternatives=[])
        if not t["book"]:
            in_book = False
        theo.append(t)
        nm = BK.opening_name(boards[i + 1])
        if nm[1] and t["book"]:
            opening = nm
    out_of_book = next((i for i, t in enumerate(theo) if not t["book"]), len(moves))
    # end of the opening: development done (both sides: at most one minor piece at home, king castled or castling
    # gone; or queens off), not before theory ends and not before move 5; at the latest move 20
    mid = next((i for i, ph in enumerate(phases) if ph != "opening"), len(moves))
    done = next((i for i in range(len(moves)) if AS.opening_done(boards[i])), len(moves))
    end_op = min(max(out_of_book, min(done, mid + 8), 8), 40, len(moves) - 2) if len(moves) > 10 else None
    # not in the middle of an exchange: move on while the last move was a capture or the best move is one
    while end_op is not None and end_op < len(moves) - 2 and end_op < 48:
        r_ = res.get(fens[end_op])
        bm = chess.Move.from_uci(r_.lines[0].pv[0]) if r_ and r_.lines and r_.lines[0].pv else None
        if boards[end_op - 1].is_capture(moves[end_op - 1]) or (bm and boards[end_op].is_capture(bm)) or boards[end_op].is_check():
            end_op += 1
        else:
            break
    want = {"white": chess.WHITE, "black": chess.BLACK}.get((side or "").lower())
    full = [i for i in range(len(moves)) if coach != "none" and (coach == "all" or phases[i] == "middlegame")
            and (want is None or boards[i].turn == want)]
    if end_op is not None and coach != "none":
        full = sorted(set(full) | {end_op, end_op + 1})
    # moves that look like they hang a piece: the best move and the move played -> search the natural capture
    jobs = {}
    for i, mv in enumerate(moves):
        if theo[i]["book"]:
            continue
        b = boards[i]
        r = res.get(fens[i])
        cands = [mv]
        if r and r.lines and r.lines[0].pv:
            cands.append(chess.Move.from_uci(r.lines[0].pv[0]))
        for c in cands:
            j = _sac_job(b, c)
            if j:
                jobs[(i, c.uci())] = j
    if jobs:
        say(f"tactics: {len(jobs)} sacrifice checks")
        sr = pool.analyse(list({j["fen"] for j in jobs.values()}), nodes=nodes)
        sres = dict(zip(list({j["fen"] for j in jobs.values()}), sr))
        for j in jobs.values():
            j["res"] = sres.get(j["fen"])
    if full:
        say(f"coach: {len(full)} positions")
        warm(pool, [boards[i] for i in full], [moves[i].uci() for i in full], nodes)
    plies, coach_out = [], {}
    tot = {"white": [0.0, 0, 0, 0, 0], "black": [0.0, 0, 0, 0, 0]}   # accuracy sum, n, ?!, ?, ??
    for i, mv in enumerate(moves):
        b = boards[i]
        us = b.turn
        col = "white" if us else "black"
        before, after = res.get(fens[i]), res.get(fens[i + 1])
        e0 = ev(before.best if before else None, us == chess.WHITE)
        e1 = ev(after.best if after else None, boards[i + 1].turn == chess.WHITE) if not boards[i + 1].is_game_over() else (
            dict(wp=100.0 if us else 0.0, cp=None, mate=0) if boards[i + 1].is_checkmate() else dict(wp=50.0, cp=0, mate=None))
        mover0 = e0["wp"] if us else 100 - e0["wp"]
        mover1 = e1["wp"] if us else 100 - e1["wp"]
        loss = max(0.0, mover0 - mover1)
        best_uci = before.lines[0].pv[0] if before and before.lines and before.lines[0].pv else None
        if best_uci == mv.uci():
            loss = 0.0
        cp0 = _cp_side(before.best if before else None, us == chess.WHITE)
        cp1 = _cp_side(after.best if after else None, boards[i + 1].turn == chess.WHITE) if after else cp0
        cp_loss = 0 if cp0 is None or cp1 is None else max(0, (cp0 - cp1) if us else (cp1 - cp0))
        th = theo[i]
        san = b.san(mv)
        arrows, lines, extra = [], [], []
        if th["book"]:
            cls, loss = "book", 0.0
            nm = BK.opening_name(boards[i + 1])
            text = (f"Theory{': ' + nm[0] + ' ' + nm[1] if nm[1] else ''}. "
                    + (f"Masters played {san} {'more than 65,000' if th.get('capped') else th['games']} times here"
                       + (f" (the side that played it scored {th['score']}%)" if th.get("score") is not None else "") + "."
                       if th["games"] else f"{san} is a known opening line."))
            best_line = refute = None
            arrows.append(dict(_arrow(mv.uci(), "#7a6a3a", opacity=0.7), layer="played"))
        else:
            cls = CLS[decide._cls(loss)]
            quiet_end = phases[i] == "endgame" and cp_loss < endgame_min_cp and abs(mover1 - mover0) < 5
            if quiet_end:
                cls = "best" if best_uci == mv.uci() else "good"
            text, best_line, refute = explain(b, mv, before, after, cls, loss)
            if quiet_end and best_uci != mv.uci():
                text = f"{san} keeps the evaluation (within {endgame_min_cp} cp of the best move)."
                best_line = None
            if i == out_of_book and i < 30 and boards[0].fen() == chess.STARTING_FEN:
                alts = th.get("alternatives") or []
                text = ("Out of theory: " + (f"{san} was played {th['games']} time{'s' if th['games'] != 1 else ''} by "
                                             f"masters here; " if th["games"] else f"masters never played {san} here; ")
                        + (("they chose " + ", ".join(f"{a['san']} ({a['games']})" for a in alts) + ". ") if alts else "")
                        + text)
            if phases[i] == "endgame" and best_line and best_uci and best_uci != mv.uci():
                bsan_ = b.san(chess.Move.from_uci(best_uci))
                why = EG.move_reason(b, chess.Move.from_uci(best_uci))
                if cls in ("best", "good"):
                    text = f"{san} is fine, but {bsan_} is {cp_loss / 100:.1f} pawns better" + (f": {why}." if why else ".")
                elif why:
                    text += f" {bsan_} is better because {why}."
                arrows += _own_arrows(fens[i], before.lines[0].pv, us, COLORS["plan"])
            # sacrifices: the best move or the move played looks like it hangs a piece
            for u, who in ((best_uci, "best"), (mv.uci(), "played")):
                j = jobs.get((i, u)) if u else None
                if not j or (who == "best" and (u == mv.uci() or cls in ("best", "good"))) or \
                        (who == "played" and cls not in ("best", "good")):
                    continue
                r = j.get("res")
                if not r or not r.best or not r.best.pv:
                    continue
                mot = motif(j["fen"], r.best.pv, us)
                if not mot:
                    continue
                piece = PNAME[b.piece_type_at(chess.Move.from_uci(u).from_square)]
                csan = j["csan"]
                start = chess.Board(fens[i])
                mv1 = chess.Move.from_uci(u)
                seq = [dict(san=start.san(mv1), uci=u)]
                start.push(mv1)
                seq[-1]["fen"] = start.fen()
                c = chess.Move.from_uci(j["capture"])
                seq.append(dict(san=start.san(c), uci=j["capture"]))
                start.push(c)
                seq[-1]["fen"] = start.fen()
                seq += line_moves(start.fen(), r.best.pv, 8)
                nm_ = f"Why {csan} fails"
                lines.append(dict(name=nm_, kind="tactic", start=fens[i], moves=seq))
                if who == "best":
                    text += (f" {j['san']} looks like it gives away the {piece}, but if {csan}, then {mot}. "
                             f"That tactic was the point.")
                else:
                    text += f" {san} looks like it hangs the {piece}, but if {csan}, then {mot}."
            # the punishing line: name its tactic
            if refute and after and after.lines and after.lines[0].pv:
                mot = motif(fens[i + 1], after.lines[0].pv, not us)
                if mot:
                    from .tactic_words import see_move
                    looks = see_move(b, mv) > 0
                    text += (f" {san} looks like it wins material, but " if looks else " The tactic: ") + mot + "."
        t = tot[col]
        t[0] += accuracy(loss)
        t[1] += 1
        if cls in ("inaccuracy", "mistake", "blunder"):
            t[{"inaccuracy": 2, "mistake": 3, "blunder": 4}[cls]] += 1
        if best_line and best_line["moves"] and (cls not in ("best", "good") or phases[i] == "endgame"):
            arrows.append(dict(_arrow(best_line["moves"][0]["uci"], COLORS["best"]), layer="best"))
        if cls != "book":
            played_col = COLORS["best"] if cls == "best" else "#5b8f5e" if cls == "good" else \
                COLORS["played_dubious"] if cls == "inaccuracy" else COLORS["played_bad"]
            arrows.append(dict(_arrow(mv.uci(), played_col, opacity=0.6 if cls in ("best", "good") else 0.9), layer="played"))
        p = dict(ply=i + 1, num=f"{i // 2 + 1}{'.' if us else '...'}", san=san, uci=mv.uci(),
                 color=col[0], fen=fens[i], fen_after=fens[i + 1], phase=phases[i], eval=e0, eval_after=e1,
                 loss=round(loss, 1), cls=cls, symbol=SYMBOL.get(cls, ""), text=text, arrows=arrows, marks={},
                 lines=[x for x in (best_line, refute) if x] + lines, coach=None, steps=[])
        if th["book"] and th.get("alternatives"):
            p["theory"] = dict(games=th["games"], score=th.get("score"), total=th["total"],
                               alternatives=th["alternatives"])
        if before and len(before.lines) > 1 and not th["book"]:
            p["alternatives"] = [dict(san=b.san(chess.Move.from_uci(x.pv[0])), uci=x.pv[0],
                                      eval=ev(x, us == chess.WHITE), line=line_san(fens[i], x.pv, 6),
                                      moves=line_moves(fens[i], x.pv, 10))
                                 for x in before.lines[:3] if x.pv]
        wcp = _cp_side(before.best if before else None, us == chess.WHITE)
        if phases[i] == "endgame":
            p["endgame"] = EG.ideas(b, wcp)
        nm = []
        if not th["book"] and before and before.lines and before.lines[0].pv:
            nm = next_moves(fens[i], before.lines[0].pv, us, COLORS["plan"])
            p["next_moves"] = [dict(san=x["san"], uci=x["uci"], purpose=x["purpose"]) for x in nm]
            p["arrows"] += [x["arrow"] for x in nm]
            prev_cap = i > 0 and boards[i - 1].is_capture(moves[i - 1])
            try:
                w = why_best(b, before.lines, mv.uci(), after.best if after else None, fens[i - 1] if prev_cap else None)
            except Exception:    # noqa: BLE001
                w = None
            if w:
                p["why"] = w
        if not th["book"] and (phases[i] != "opening" or i in (end_op, (end_op or 0) + 1)):
            try:
                bm_ = chess.Move.from_uci(before.lines[0].pv[0]) if before and before.lines and before.lines[0].pv else None
                ab = decide.settled(fens[i], before.lines[0].pv) if bm_ and b.is_capture(bm_) else b  # after the exchange
                a_ = AS.assess(ab, wcp, phases[i])
                p["assess"] = dict(zones=a_["zones"], marks=a_["marks"], white=a_["white"], black=a_["black"],
                                   after=(b.variation_san(ab.move_stack) if ab is not b and ab.move_stack else None))
            except Exception as e:    # noqa: BLE001
                p["assess_error"] = str(e)
        if i in full:
            try:
                d = collect(pool, b, mv.uci(), [m.uci() for m in moves[i + 1:i + 7]], base=nodes, deep=None)
                cl = decide.claims(d, CFG)
                secs = decide.render(d, cl, CFG, sections=True)
                steps = decide.setup_plan(d, cl, CFG)
                pa, pm, per = plan_arrows(d, cl, steps, nm)
                coach_out[i] = dict(d=d, cl=cl, steps=per)
                if phases[i] == "middlegame" or coach == "all":
                    p["coach"] = [dict(title=t_, text=x_) for t_, x_ in secs]
                    p["arrows"] += pa
                    p["marks"] = pm
                    p["steps"] = per
                    root = decide._root(d, "base")
                    tp = next((x for x in cl if x["type"] == "the_plan"), None)
                    if tp and root:
                        p["lines"].append(dict(name=f"Plan: {tp['text']}", kind="plan", start=fens[i],
                                               moves=line_moves(fens[i], root[0]["pv"])))
                    th_ = next((x for x in cl if x["type"] == "threat"), None)
                    if th_ and th_.get("line") and d.get("null"):
                        p["lines"].append(dict(name=f"The threat: {th_['san']}", kind="threat", start=d["null"]["fen"],
                                               moves=line_moves(d["null"]["fen"], th_["line"])))
                    ho = next((x for x in cl if x["type"] == "hands_over"), None)
                    rep_m = after.lines[0].pv[0] if after and after.lines and after.lines[0].pv else None
                    if ho and ho.get("value") and not (rep_m and rep_m[2:4] == mv.uci()[2:4]):   # not a plain recapture
                        p["text"] += f" It hands the opponent a tactic ({ho['reply']})."
            except Exception as e:   # noqa: BLE001  (a coach failure must not lose the engine review)
                p["coach_error"] = str(e)
        plies.append(p)
    # plans for both sides at the end of the opening
    opening_plans = None
    if end_op is not None and end_op + 1 < len(moves):
        opening_plans = dict(ply=end_op + 1, name=" ".join(x for x in opening if x) or None,
                             left_theory=out_of_book + 1 if out_of_book < len(moves) else None, sides={})
        for k_, idx in ((boards[end_op].turn, end_op), (boards[end_op + 1].turn, end_op + 1)):
            sidename = "white" if k_ else "black"
            color = COLORS["plan"] if k_ else "#16a085"
            r = res.get(fens[idx])
            pv = r.lines[0].pv if r and r.lines and r.lines[0].pv else []
            co = coach_out.get(idx)
            txt, steps = [], []
            if co:
                tp = next((x for x in co["cl"] if x["type"] == "the_plan"), None)
                if tp:
                    txt.append(tp["text"])
                steps = [dict(s_, arrows=[dict(a, color=color) for a in s_["arrows"]]) for s_ in co["steps"]
                         if s_["step"] not in ("defend", "critical")]
            sans = []
            bb = chess.Board(fens[idx])
            for u in pv[:7]:
                m = chess.Move.from_uci(u)
                if bb.turn == k_:
                    sans.append(bb.san(m))
                bb.push(m)
            sname, ssteps = _structure_steps(boards[end_op], k_, fens[idx], pv, color)
            try:
                ass = AS.assess(boards[end_op], _cp_side(res[fens[end_op]].best, boards[end_op].turn == chess.WHITE)
                                if res.get(fens[end_op]) else None, "middlegame")[sidename]
            except Exception:    # noqa: BLE001
                ass = None
            nmo = next_moves(fens[idx], pv, k_, color)
            opening_plans["structure"] = sname
            opening_plans["sides"][sidename] = dict(
                plan=txt, steps=steps, structure_plans=ssteps, engine_moves=sans[:3], assess=ass,
                next_moves=[dict(san=x["san"], purpose=x["purpose"]) for x in nmo],
                arrows=[dict(x["arrow"], layer="opening") for x in nmo],
                line=dict(name=f"{sidename.title()}'s way to continue", kind="plan", start=fens[idx],
                          moves=line_moves(fens[idx], pv)))
        plies[end_op]["opening_plans"] = True
    summary = {}
    for col, t in tot.items():
        summary[col] = dict(accuracy=round(t[0] / t[1], 1) if t[1] else None, moves=t[1], inaccuracies=t[2],
                            mistakes=t[3], blunders=t[4])
    key = sorted([p for p in plies if p["cls"] in ("mistake", "blunder")], key=lambda p: -p["loss"])[:6]
    h = dict(game.headers)
    first = {ph: next((i for i, x in enumerate(phases) if x == ph), None) for ph in ("middlegame", "endgame")}
    return dict(version=2, headers=h, start_fen=fens[0], end_fen=fens[-1], result=h.get("Result", "*"),
                engine=dict(name="Stockfish", nodes=nodes, coach=coach), summary=summary,
                opening=dict(eco=opening[0], name=opening[1], theory_until=out_of_book),
                opening_plans=opening_plans,
                key_moments=[p["ply"] for p in sorted(key, key=lambda p: p["ply"])],
                phase_start={k: (v + 1 if v is not None else None) for k, v in first.items()},
                plies=plies, seconds=round(time.time() - t0, 1))


def review_pgn(text: str, nodes: int = 150_000, workers: int | None = None, cache_path: str | None = DEFAULT_CACHE,
               coach: str = "middlegame", side: str | None = None, progress=None, pool: EnginePool | None = None,
               endgame_min_cp: int = 10) -> list[dict]:
    games = []
    f = io.StringIO(text)
    while True:
        g = chess.pgn.read_game(f)
        if g is None:
            break
        if list(g.mainline_moves()):
            games.append(g)
    if pool is not None:
        return [review_game(g, pool, nodes, coach, side, progress, endgame_min_cp) for g in games]
    with EnginePool(workers=workers, cache_path=cache_path) as pl:
        return [review_game(g, pl, nodes, coach, side, progress, endgame_min_cp) for g in games]
