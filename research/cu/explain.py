"""The explanation layer of the coach review: what a human coach adds on top of the engine's verdicts.

    played_idea(board, move, after_result)      the idea of the move that was actually played (its own line)
    line_plan(fen, pv)                          what each side's pawns, king and pieces do along the engine line,
                                                as a concrete plan ("the a-pawn runs a5-a7; the king goes to d5 to stop
                                                the e-pawn; the rook gets behind the a-pawn")
    lessons(plies)                              2-3 lessons per player from the causes of their mistakes
    opening_summary(eco, name, board, ...)      what the opening is about: idea and plans from the knowledge base,
                                                the structure at the end of the opening, who left theory

Every sentence is built from a fact that can be checked on a board (a pawn that moved, a square reached, a piece
captured); nothing is said that the line or the board does not show.
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import chess

V = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
PN = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen",
      chess.KING: "king"}
SIDE = {chess.WHITE: "White", chess.BLACK: "Black"}


# ------------------------------------------------------------------------------------------------ the played move
def played_idea(b: chess.Board, mv: chess.Move, after, base_fen: str | None = None) -> str | None:
    """'The idea of Rd3: ...' — the move's own purpose and what its line does, read from the engine's best line after
    the move (so it is the idea the move really carries, not the one the player may have had in mind)."""
    from .line_effect import why_best
    pv = [mv.uci()] + (list(after.lines[0].pv) if after and after.lines and after.lines[0].pv else [])
    if after and after.lines:
        l0 = after.lines[0]
        cp = -(l0.cp or 0) if l0.mate is None else None
        mate = -l0.mate if l0.mate is not None else None
    else:
        cp, mate = 0, None
    fake = SimpleNamespace(pv=pv, cp=cp if cp is not None else 0, mate=mate, depth=0)
    w = why_best(b, [fake], base_fen=base_fen)
    if not w:
        return None
    return re.sub(r"^Why ", "The idea of ", w, count=1)


# ------------------------------------------------------------------------------------------------ concrete plan
def _passed(b: chess.Board, sq: int) -> bool:
    p = b.piece_at(sq)
    if not p or p.piece_type != chess.PAWN:
        return False
    f, r = chess.square_file(sq), chess.square_rank(sq)
    step = 1 if p.color == chess.WHITE else -1
    for ff in (f - 1, f, f + 1):
        if not 0 <= ff <= 7:
            continue
        rr = r + step
        while 0 <= rr <= 7:
            q = b.piece_at(chess.square(ff, rr))
            if q and q.piece_type == chess.PAWN and q.color != p.color:
                return False
            rr += step
    return True


def _path_front(sq: int, col: chess.Color) -> list[int]:
    f, r = chess.square_file(sq), chess.square_rank(sq)
    rng = range(r + 1, 8) if col == chess.WHITE else range(r - 1, -1, -1)
    return [chess.square(f, rr) for rr in rng]


def _route(path: list[int]) -> str:
    """a-b-c-b-d -> a-b-d: cut the loops out of a route, so a back-and-forth is not printed as a plan."""
    out = []
    for sq in path:
        if sq in out:
            out = out[:out.index(sq) + 1]
        else:
            out.append(sq)
    return "-".join(chess.square_name(x) for x in out)


def line_plan(fen: str, pv: list[str], plies: int = 16, base_fen: str | None = None) -> dict:
    """{'white': {'text': ..., 'facts': [...], 'arrows': [...]}, 'black': {...}} — what each side does in the line."""
    b0 = chess.Board(fen)
    b = b0.copy(stack=False)
    pawns = {c: {sq: [sq] for sq in b0.pieces(chess.PAWN, c)} for c in (chess.WHITE, chess.BLACK)}
    kings = {c: [b0.king(c)] for c in (chess.WHITE, chess.BLACK)}
    pieces = {}            # start square -> path, for knights, bishops, rooks, queens
    for sq, p in b0.piece_map().items():
        if p.piece_type not in (chess.PAWN, chess.KING):
            pieces[sq] = [sq]
    where = {sq: sq for sq in b0.piece_map()}   # current square -> start square
    taken = {chess.WHITE: [], chess.BLACK: []}  # what each side captured
    king_took = {chess.WHITE: 0, chess.BLACK: 0}
    checks = {chess.WHITE: 0, chess.BLACK: 0}
    promoted = {}
    castled = {chess.WHITE: None, chess.BLACK: None}
    n = 0
    for u in pv[:plies]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        col = b.turn
        cap = b.piece_at(m.to_square)
        if b.is_en_passant(m):
            ep = chess.square(chess.square_file(m.to_square), chess.square_rank(m.from_square))
            cap = b.piece_at(ep)
            where.pop(ep, None)
        if cap:
            taken[col].append(cap.piece_type)
            if b.piece_type_at(m.from_square) == chess.KING and cap.piece_type == chess.PAWN:
                king_took[col] += 1
            where.pop(m.to_square, None)
        if b.gives_check(m):
            checks[col] += 1
        start = where.pop(m.from_square, m.from_square)
        pt = b.piece_type_at(m.from_square)
        castle = b.is_castling(m)
        if castle:
            castled[col] = "kingside" if b.is_kingside_castling(m) else "queenside"
            # the rook's start square follows it
            rf = chess.H1 if col and castled[col] == "kingside" else chess.A1 if col else chess.H8 if castled[col] == "kingside" else chess.A8
            rt = chess.F1 if col and castled[col] == "kingside" else chess.D1 if col else chess.F8 if castled[col] == "kingside" else chess.D8
            if rf in where:
                where[rt] = where.pop(rf)
                if where[rt] in pieces:
                    pieces[where[rt]].append(rt)
        b.push(m)
        n += 1
        where[m.to_square] = start
        if pt == chess.PAWN and start in pawns[col]:
            pawns[col][start].append(m.to_square)
            if m.promotion:
                promoted[start] = m.to_square
        elif pt == chess.KING:
            if castle:
                kings[col] = [m.to_square if b.king(col) is None else b.king(col)]
            else:
                kings[col].append(m.to_square)
        elif start in pieces:
            pieces[start].append(m.to_square)
    out = {}
    for col in (chess.WHITE, chess.BLACK):
        them = not col
        facts, arrows = [], []
        # pawns that ran (two squares or more, or promoted)
        for s0, path in pawns[col].items():
            if len(path) < 2:
                continue
            end = path[-1]
            if b.piece_at(end) != chess.Piece(chess.PAWN, col) and s0 not in promoted:
                continue
            dist = abs(chess.square_rank(end) - chess.square_rank(s0))
            fl = chess.FILE_NAMES[chess.square_file(end)]
            fl = chess.FILE_NAMES[chess.square_file(s0)] if chess.square_file(s0) == chess.square_file(end) else fl
            if s0 in promoted:
                facts.append((10, f"the {fl}-pawn runs {chess.square_name(s0)}-{chess.square_name(end)} and promotes"))
            elif dist >= 2 and _passed(b, end) and chess.square_file(end) == chess.square_file(s0):
                # "passed" only if it is passed now; one that becomes passed in the line is said to become passed
                facts.append((8, f"the passed {fl}-pawn runs {chess.square_name(s0)}-{chess.square_name(end)}"
                              if _passed(b0, s0) else
                              f"the {fl}-pawn runs {chess.square_name(s0)}-{chess.square_name(end)} and becomes passed"))
            elif dist >= 2 or chess.square_file(end) != chess.square_file(s0):
                facts.append((4, f"the {chess.FILE_NAMES[chess.square_file(s0)]}-pawn goes "
                                 f"{'-'.join(chess.square_name(x) for x in path)}"
                                 + (" (capturing)" if chess.square_file(end) != chess.square_file(s0) else "")))
            else:
                continue
            arrows.append({"from": chess.square_name(s0), "to": chess.square_name(end), "dash": True, "opacity": 0.7})
        # the king's job
        kp = kings[col]
        if len(kp) >= 2 and kp[-1] is not None and chess.square_distance(kp[0], kp[-1]) >= 2:
            k = kp[-1]
            job = ""
            enemy_passers = [sq for sq in b.pieces(chess.PAWN, them) if _passed(b, sq)]
            own_passers = [sq for sq in b.pieces(chess.PAWN, col) if _passed(b, sq)]
            stop = [sq for sq in enemy_passers if any(chess.square_distance(k, f) <= 1 for f in _path_front(sq, them)[:3])]
            escort = [sq for sq in own_passers if chess.square_distance(k, sq) <= 1]
            hit = [t for t in b.attacks(k) if b.piece_at(t) == chess.Piece(chess.PAWN, them)]
            if checks[them] >= 2:
                job = " (out of the checks)"
            elif stop:
                job = f" to stop the {chess.FILE_NAMES[chess.square_file(stop[0])]}-pawn"
            elif escort:
                job = f" to escort the {chess.FILE_NAMES[chess.square_file(escort[0])]}-pawn"
            elif hit:
                job = f" to attack the pawn on {chess.square_name(hit[0])}"
            elif king_took[col]:
                job = " to collect pawns"
            facts.append((7, f"the king goes {_route(kp)}{job}"))
            arrows.append({"from": chess.square_name(kp[0]), "to": chess.square_name(k), "dash": True, "opacity": 0.7})
        # pieces: where they end up, and why it matters
        for s0, path in pieces.items():
            if len(path) < 2 or path[-1] == s0 or b.color_at(path[-1]) != col or where.get(path[-1]) != s0:
                continue
            end = path[-1]
            pt = b.piece_type_at(end)
            role = ""
            if pt == chess.ROOK:
                fl = chess.square_file(end)
                have_now = lambda c: any(chess.square_file(q) == fl for q in b0.pieces(chess.PAWN, c))
                own_p = [sq for sq in b.pieces(chess.PAWN, col) if chess.square_file(sq) == fl and _passed(b, sq)
                         and _passed(b0, next(q for q in b0.pieces(chess.PAWN, col) if chess.square_file(q) == fl))] \
                    if have_now(col) else []
                en_p = [sq for sq in b.pieces(chess.PAWN, them) if chess.square_file(sq) == fl and _passed(b, sq)] \
                    if have_now(them) else []
                behind = lambda sq, c: (chess.square_rank(end) < chess.square_rank(sq)) == (c == chess.WHITE)
                if own_p and behind(own_p[0], col):
                    role = f" behind its passed {chess.FILE_NAMES[fl]}-pawn"
                elif en_p and behind(en_p[0], them):
                    role = f" behind the enemy {chess.FILE_NAMES[fl]}-pawn"
                elif en_p:
                    role = f" in front of the enemy {chess.FILE_NAMES[fl]}-pawn"
                elif chess.square_rank(end) == (6 if col == chess.WHITE else 1) and \
                        chess.square_rank(s0) != chess.square_rank(end):
                    role = " on the 7th rank"
                elif not any(b.piece_type_at(chess.square(fl, r)) == chess.PAWN for r in range(8)):
                    now_open = not any(b0.piece_type_at(chess.square(fl, r)) == chess.PAWN for r in range(8))
                    role = (f" on the open {chess.FILE_NAMES[fl]}-file" if now_open
                            else f" on the {chess.FILE_NAMES[fl]}-file, which opens in the line")
            if not role and len(path) < 3:
                continue
            if path[-1] == path[0] or _route(path).count("-") == 0:
                continue
            route = _route(path)
            facts.append((5 if role else 2, f"the {PN[pt]} goes {route}{role}"))
            arrows.append({"from": chess.square_name(s0), "to": chess.square_name(end), "dash": True, "opacity": 0.7})
        if castled[col]:
            facts.append((3, f"castles {castled[col]}"))
        if checks[col] >= 3:
            facts.append((6, f"{checks[col]} checks keep the enemy king busy"))
        # material won along the line (net, by pieces)
        from .material import outcome as _oc
        oc_ = _oc(fen, pv, col, plies=min(plies, n), base_fen=base_fen)
        if oc_.mate:
            facts.append((9, "it mates"))
        elif oc_.gain and oc_.words():
            facts.append((9, ("it wins back " if oc_.back() else "it wins ") + oc_.words()))
        facts.sort(key=lambda x: -x[0])
        txt = [f for _, f in facts[:3]]
        out["white" if col else "black"] = dict(facts=txt, arrows=arrows[:4], plies=n,
                                                text=(f"{SIDE[col]}: " + "; ".join(txt) + ".") if txt else "")
    return out


# ------------------------------------------------------------------------------------------------ lessons
CAUSES = [
    ("mate", r"It allows mate", "Check every enemy check before you move: {n} {mistakes_word} let the opponent's "
                                "checks decide ({moves})."),
    ("tactic", r"The tactic: .* (forks|discovered|double check|pins|is mate)",
     "Look for the opponent's forks, pins and discovered attacks after your move ({moves})."),
    ("guard", r"no longer guards", "Before moving a piece, ask what it was guarding: {n_times} a square or piece it "
                                   "covered was used against you ({moves})."),
    ("trapped", r"takes \S+ away from", "Keep an escape square for your pieces ({moves})."),
    ("loose", r"without a defender", "Loose pieces drop off: a piece or pawn left without a defender was taken "
                                     "({moves})."),
    ("missed_win", r"Better was \S+, which (wins|forces|mates)",
     "Look at forcing moves first (checks, captures, threats): {examples}."),
    ("forcing", r"(?!x)x", "Before each move, list the opponent's checks and captures in reply: {n} {moves_word} "
                       "lost to a forcing answer ({moves})."),
    ("pin", r"The point: .*pinned", "Pinned defenders do not defend: count only the pieces that can really take back "
                                    "({moves})."),
]


def _cause(p: dict) -> str:
    t = p.get("text", "")
    bw = re.search(r"Better was (\S+?),", t)
    forcing_better = bool(bw and re.search(r"[x+#]", bw.group(1)))
    for key, pat, _ in CAUSES:
        if re.search(pat, t):
            if key == "missed_win" and not forcing_better:
                continue
            return key
    mw = re.match(r"Why (\S+)(?: \([^)]*\))?: (it wins|it starts a forced mate|it mates)", p.get("why") or "")
    if mw and re.search(r"[x+#]", mw.group(1)):
        return "missed_win"
    ref = next((ln for ln in p.get("lines", []) if ln.get("kind") == "refutation"), None)
    if ref and len(ref.get("moves", [])) >= 2:
        r1 = ref["moves"][1]["san"]
        if "+" in r1 or "x" in r1:
            return "forcing"
    if p.get("phase") == "endgame":
        return "endgame"
    return "plan"


def _manoeuvre(plies: list[dict], col: str) -> dict | None:
    """A piece that moved three or more times in a row of own moves (best or good), ending with a capture or a big
    gain: 'the knight trip Nb8-c6-b4-d3 won the exchange'."""
    own = [q for q in plies if q.get("color") == col and q.get("cls") in ("best", "good")]
    best_run = None
    by_piece = {}
    dead = set()
    for q in plies:
        if q.get("color") != col:
            # an opponent move onto a chain's square ends that chain (the piece was taken or blocked)
            for k, v in by_piece.items():
                if v and v[-1][1] == q["uci"][2:4]:
                    dead.add(k)
            continue
        if q.get("cls") == "book":
            continue
        u = q["uci"]
        frm, to = u[:2], u[2:4]
        ptq = chess.Board(q["fen"]).piece_type_at(chess.parse_square(frm))
        key = next((k for k, v in by_piece.items() if v[-1][1] == frm and k not in dead and len(v) < 6
                    and v[-1][2]["ply"] >= q["ply"] - 4           # moved on (nearly) consecutive turns
                    and chess.Board(v[0][2]["fen"]).piece_type_at(chess.parse_square(v[0][0])) == ptq), None)
        if q.get("cls") not in ("best", "good"):
            continue
        if key is None:
            key = (frm, q["ply"])
            by_piece[key] = []
        by_piece[key].append((frm, to, q))
    for key, hops in by_piece.items():
        if len(hops) < 3:
            continue
        b = chess.Board(hops[0][2]["fen"])
        pt = b.piece_type_at(chess.parse_square(hops[0][0]))
        if pt in (None, chess.PAWN, chess.KING):
            continue
        last = hops[-1][2]
        e0, e1 = hops[0][2]["eval"], last["eval_after"]
        gain = ((e1.get("cp") or 0) - (e0.get("cp") or 0)) * (1 if col == "w" else -1)
        captured = chess.Board(last["fen"]).piece_type_at(chess.parse_square(last["uci"][2:4]))
        if gain < 80 and not (captured and captured != chess.PAWN and gain >= 0):
            continue
        route = "-".join([hops[0][0]] + [h[1] for h in hops])
        cand = dict(cause="strength", moves=[h[2]["ply"] for h in hops], loss=0,
                    text=f"Keep doing: the {PN[pt]} trip {route} ({hops[0][2]['num']}{hops[0][2]['san']} to "
                         f"{last['num']}{last['san']}) found the right square"
                         + (f" and ended with {last['san']}" if "x" in last["san"] else "")
                         + f"; evaluation {(e0.get('cp') or 0) / 100:+.1f} to {(e1.get('cp') or 0) / 100:+.1f} (White's view).")
        if not best_run or len(hops) > len(best_run["moves"]):
            best_run = cand
    return best_run


def _shared_reason(p: dict, reason: str) -> bool:
    """Difference test: the reason given for the better move also holds for the move played (then it explains
    nothing). Uses the same purpose and rescue detectors for both moves."""
    try:
        from .review import move_purpose
        from .line_effect import _saves
        b = chess.Board(p["fen"])
        mv = chess.Move.from_uci(p["uci"])
        r = reason.replace("it ", "", 1).strip()
        from .tactic_words import parried_threat
        own = {(move_purpose(b, mv) or "").replace("it ", "", 1).strip(), (_saves(b, mv) or "").replace("it ", "", 1).strip()}
        if r.startswith("stops "):
            # the better move stops a threat: does the move played stop it too?
            t_ = r.split()[1]
            x = b.copy(stack=False)
            x.push(mv)
            try:
                tm = x.parse_san(t_)
                from .tactic_words import threat_value
                if threat_value(x, tm)[0] < 2:
                    return True
            except ValueError:
                return True                       # the threatened move is not even legal after the move played
        return r in own
    except Exception:    # noqa: BLE001
        return False


def lessons(plies: list[dict], names: dict | None = None) -> dict:
    """{'white': [{'text', 'moves': [...plies]}...], 'black': [...]} — at most 3 each, by the winning chances lost."""
    out = {}
    for col in ("w", "b"):
        side = "white" if col == "w" else "black"
        errs = [p for p in plies if p.get("color") == col and p.get("cls") in ("inaccuracy", "mistake", "blunder")]
        groups = {}
        for p in errs:
            groups.setdefault(_cause(p), []).append(p)
        ranked = sorted(groups.items(), key=lambda kv: -sum(x.get("loss", 0) for x in kv[1]))
        res = []
        for key, ps in ranked:
            mv = ", ".join(f"{x['num']}{x['san']}" for x in ps[:6]) + (f" and {len(ps) - 6} more" if len(ps) > 6 else "")
            tmpl = next((t for k, _, t in CAUSES if k == key), None)
            exs = []
            for x in ps[:3]:
                mb = re.search(r"Better was (\S+), which (wins [^.]+|forces mate in \d+|mates)", x.get("text", ""))
                mw = re.match(r"Why (\S+)(?: \([^)]*\))?: (it wins [^;.]+|it starts a forced mate in \d+)", x.get("why") or "")
                if mb:
                    exs.append(f"instead of {x['num']}{x['san']}, {mb.group(1)} {mb.group(2)}")
                elif mw:
                    exs.append(f"instead of {x['num']}{x['san']}, {mw.group(1)} {mw.group(2).replace('it ', '', 1)}")
            examples = "; ".join(exs) or mv
            if key == "endgame":
                tmpl = ("In the endgame every tempo counts: {n} {moves_word} gave away winning chances ({moves}); "
                        "compare them with the engine's plan shown at those moves.")
            if key in ("plan", "endgame"):
                ex = []
                for x in ps[:2]:
                    mw = re.match(r"Why (\S+)(?: \([^)]*\))?: ([^;.]+)", x.get("why") or "")
                    epl = ((x.get("endgame") or {}).get("plan") or {}).get("white" if col == "w" else "black") or {}
                    if mw and epl.get("facts") and re.match(r"(it )?(improves|develops)|a waiting", mw.group(2)):
                        ex.append(f"at {x['num']}{x['san']}, the engine's {mw.group(1)} and then {epl['facts'][0]}")
                        continue
                    if mw and "waiting" not in mw.group(2) and not _shared_reason(x, mw.group(2)):
                        ex.append(f"at {x['num']}{x['san']}, the engine's {mw.group(1)}: {mw.group(2).replace('it ', '', 1)}")
                if ex:
                    head = "A better plan was available: " if key == "plan" else "In the endgame every tempo counts: "
                    res.append(dict(cause=key, moves=[x["ply"] for x in ps], loss=round(sum(x.get("loss", 0) for x in ps), 1),
                                    text=head + "; ".join(ex) + "."))
                    continue
                tmpl = ("Follow the plan of the position, not a single move: {n} {moves_word} without a tactical reason lost "
                        "ground ({moves}); the Why and the steps at those moves show the better idea.")
            res.append(dict(cause=key, moves=[x["ply"] for x in ps],
                            text=tmpl.format(n=len(ps), moves=mv, examples=examples, moves_word="move" if len(ps) == 1 else "moves",
                                             mistakes_word="mistake" if len(ps) == 1 else "mistakes",
                                             n_times="once" if len(ps) == 1 else ("twice" if len(ps) == 2 else f"{len(ps)} times")), loss=round(sum(x.get("loss", 0) for x in ps), 1)))
        def _recapture(p):
            k = p["ply"] - 1
            if k == 0:
                return False
            q = plies[k - 1]
            return "x" in p["san"] and "x" in q["san"] and p["uci"][2:4] == q["uci"][2:4]
        man = _manoeuvre(plies, col)
        if man and len(res) < 3:
            res.append(man)
        good = [p for p in plies if p.get("color") == col and p.get("cls") == "best" and not _recapture(p)
                and not chess.Board(p["fen"]).is_check()
                and (p.get("phase") == "endgame" or p.get("why", "").find("forced mate") >= 0)]
        if len(res) < 3 and len(good) >= 3 and not any(r["cause"] == "strength" for r in res):
            res.append(dict(cause="strength", moves=[x["ply"] for x in good[:4]], loss=0,
                            text=f"Keep doing: {len(good)} moves matched the engine's first choice in the critical "
                                 f"phase, e.g. {', '.join(x['num'] + x['san'] for x in good[:4])}."))
        out[side] = res[:3]
    return out


# ------------------------------------------------------------------------------------------------ opening summary
_PROFILES = None


def _profiles() -> list[dict]:
    global _PROFILES
    if _PROFILES is None:
        import yaml
        p = Path(__file__).resolve().parents[2] / "knowledge" / "openings" / "profiles.yaml"
        _PROFILES = yaml.safe_load(p.read_text()) if p.exists() else []
    return _PROFILES


def _eco_in(eco: str, spec: str) -> bool:
    for part in re.split(r",\s*", str(spec)):
        m = re.match(r"([A-E])(\d\d)(?:[–-]([A-E])?(\d\d))?", part.strip())
        if not m:
            continue
        lo = (m.group(1), int(m.group(2)))
        hi = (m.group(3) or m.group(1), int(m.group(4))) if m.group(4) else lo
        e = (eco[0], int(eco[1:3]))
        if lo <= e <= hi:
            return True
    return False


def profile_for(eco: str | None) -> dict | None:
    if not eco or not re.match(r"[A-E]\d\d", eco):
        return None
    hits = [p for p in _profiles() if _eco_in(eco, p.get("eco", ""))]
    if not hits:
        return None

    def width(p):
        m = re.findall(r"[A-E](\d\d)", str(p.get("eco", "")))
        return (int(m[-1]) - int(m[0])) if len(m) >= 2 else 0
    return min(hits, key=width)                 # the most specific profile


_BLACK_MOVE = re.compile(r"\.\.\.([a-h])(x[a-h])?([1-8])(?![0-9])")
_WHITE_CAP = re.compile(r"(?<![.A-Za-z])([a-h])x([a-h])([1-8])(?![0-9])")
_LEVER = re.compile(r"(?<![A-Za-z.])([a-h][1-8])-([a-h][1-8])(?![0-9])")


def _pawn_move_ok(b: chess.Board, col: chess.Color, f: int, to: int, capture: bool) -> bool:
    if b.piece_at(to) == chess.Piece(chess.PAWN, col):
        return True                                   # already there
    own = [q for q in b.pieces(chess.PAWN, col) if chess.square_file(q) == f]
    if not own:
        return False
    if not any((chess.square_rank(q) < chess.square_rank(to)) == (col == chess.WHITE) for q in own):
        return False
    if capture and b.color_at(to) != (not col):
        return False
    return True


def _castling_ok(text: str, b: chess.Board) -> bool:
    """A plan that castles (O-O-O, 'castle long') is only kept while that side can still castle that way; 'castling
    on opposite sides' only while the kings are not on the same wing."""
    t = text.replace("0-0", "O-O")
    if "opposite sides" in t:
        kw, kb = b.king(chess.WHITE), b.king(chess.BLACK)
        if kw is not None and kb is not None and (chess.square_file(kw) >= 4) == (chess.square_file(kb) >= 4) \
                and chess.square_file(kw) != 4 and chess.square_file(kb) != 4:
            return False
    for col, pre in ((chess.WHITE, ""), (chess.BLACK, "...")):
        if pre + "O-O-O" in t or (col == chess.WHITE and "O-O-O" in t and "...O-O-O" not in t):
            if not b.has_queenside_castling_rights(col):
                return False
    return True


_PIECE_MOVE = re.compile(r"(\.\.\.)?\b([NBRQ])x?([a-h][1-8])\b")
_BISHOP_TO = re.compile(r"(light|dark)-squared bishop[^.;]*?\b(?:to|on) ([a-h][1-8])(?:/([a-h][1-8]))?")


def _reach(b: chess.Board, col: chess.Color, pt: int, target: int, steps: int = 2,
           only: set | None = None) -> bool:
    """A piece of type pt and colour col stands on target or gets there in `steps` moves on this board (other pieces
    standing still; own pieces block, enemy pieces can be taken)."""
    starts = [sq for sq in b.pieces(pt, col) if only is None or sq in only]
    if target in starts:
        return True
    frontier = set(starts)
    seen = set(starts)
    for _ in range(steps):
        nxt = set()
        for sq in frontier:
            x = b.copy(stack=False)
            x.remove_piece_at(sq)
            x.set_piece_at(sq, chess.Piece(pt, col))
            for t in x.attacks(sq):
                if x.color_at(t) == col:
                    continue
                if t == target:
                    return True
                if t not in seen and x.piece_at(t) is None:
                    nxt.add(t)
        seen |= nxt
        frontier = nxt
    return False


def _pieces_ok(text: str, b: chess.Board) -> bool:
    """Piece moves named in a plan ('...Bf5', 'Nf3') must still be reachable: the piece is there or gets there in two
    moves. A bishop shut in by its own pawns ('...e6' in front of the c8-bishop) no longer 'gets out to f5'."""
    for m in _PIECE_MOVE.finditer(text):
        col = chess.BLACK if m.group(1) else chess.WHITE
        pt = {"N": chess.KNIGHT, "B": chess.BISHOP, "R": chess.ROOK, "Q": chess.QUEEN}[m.group(2)]
        if not b.pieces(pt, col):
            return False
        if not _reach(b, col, pt, chess.parse_square(m.group(3))):
            return False
    for m in _BISHOP_TO.finditer(text):
        sqs = [chess.parse_square(x) for x in m.groups()[1:] if x]
        light = m.group(1) == "light"
        ok = False
        home = {chess.C1, chess.F1, chess.C8, chess.F8}
        shade = [(col, {q for q in b.pieces(chess.BISHOP, col)
                        if ((chess.square_file(q) + chess.square_rank(q)) % 2 == 1) == light}) for col in chess.COLORS]
        # a bishop still at home is the one the sentence is about ("gets out to f5"): judge that one
        stuck = [(col, {q for q in m_ if q in home}) for col, m_ in shade if any(q in home for q in m_)]
        for col, mine in (stuck or shade):
            if mine and any(_reach(b, col, chess.BISHOP, t, 2, mine) for t in sqs):
                ok = True
        if not ok:
            return False
    return True


def _feasible(text: str, b: chess.Board) -> bool:
    """A plan sentence that names pawn moves ('...dxc4 and ...b5', 'exd5', 'c4-c5') is kept only if every such pawn
    move is still possible: a pawn of that side on the file, behind the target, and for a capture something to take.
    Plain squares ('the pawn on d6') are not moves and are not checked here."""
    text = text.replace("–", "-").replace("—", "-")
    if not _castling_ok(text, b):
        return False
    if not _pieces_ok(text, b):
        return False
    for m in _BLACK_MOVE.finditer(text):
        f = "abcdefgh".index(m.group(1))
        to = chess.square("abcdefgh".index(m.group(2)[1]) if m.group(2) else f, int(m.group(3)) - 1)
        if not _pawn_move_ok(b, chess.BLACK, f, to, bool(m.group(2))):
            return False
    for m in _WHITE_CAP.finditer(text):
        f = "abcdefgh".index(m.group(1))
        to = chess.square("abcdefgh".index(m.group(2)), int(m.group(3)) - 1)
        if not _pawn_move_ok(b, chess.WHITE, f, to, True):
            return False
    for m in _LEVER.finditer(text):
        fr, to = chess.parse_square(m.group(1)), chess.parse_square(m.group(2))
        if chess.square_file(fr) != chess.square_file(to):
            continue                                  # a chain like d4-e5, not a move
        col = chess.WHITE if chess.square_rank(to) > chess.square_rank(fr) else chess.BLACK
        if not _pawn_move_ok(b, col, chess.square_file(fr), fr, False):
            return False
    # a wing attack on the enemy king needs the enemy king on that wing (castled long changes the plans)
    for m in re.finditer(r"(White|Black)[^.;]*?\b(storms?|attacks?|pawn storm|pushes)[^.;]*?\b(kingside|queenside)", text):
        att = chess.WHITE if m.group(1) == "White" else chess.BLACK
        ek = b.king(not att)
        if ek is not None and not b.has_castling_rights(not att):
            on_k = chess.square_file(ek) >= 5
            on_q = chess.square_file(ek) <= 2
            if (m.group(3) == "kingside" and on_q) or (m.group(3) == "queenside" and on_k):
                return False
    ms_ = re.search(r"\b(kingside|queenside) (pawn )?storm|storm(s)? (on|against) the (kingside|queenside)", text)
    if ms_ and not re.search(r"\b(White|Black)\b", text):
        wing_ = ms_.group(1) or ms_.group(5)
        att = chess.BLACK if "..." in text else chess.WHITE
        ek = b.king(not att)
        if ek is not None and not b.has_castling_rights(not att):
            if (wing_ == "kingside" and chess.square_file(ek) <= 2) or (wing_ == "queenside" and chess.square_file(ek) >= 5):
                return False
    # "the c5 break" / "the ...c5 break": some pawn of that file must still exist for the side (or either side if
    # the side is not marked)
    for m in re.finditer(r"(\.\.\.)?\b([a-h])([1-8]) break", text):
        f = "abcdefgh".index(m.group(2))
        cols = [chess.BLACK] if m.group(1) else [chess.WHITE, chess.BLACK]
        if not any(any(chess.square_file(q) == f for q in b.pieces(chess.PAWN, c)) for c in cols):
            return False
    return True


def opening_summary(eco: str | None, name: str | None, theory_until: int | None, plies: list[dict],
                    structure: str | None = None, board: chess.Board | None = None) -> dict | None:
    prof = profile_for(eco)
    if not (prof or name):
        return None
    lines = []
    if name:
        lines.append(f"{name}" + (f" ({eco})" if eco else "") + ".")
    if prof:
        idea = prof.get("idea", "").strip()
        if board is not None:
            sents = re.split(r"(?<=[.;])\s+", idea)
            idea = " ".join(x for x in sents if _feasible(x, board) and not (
                re.match(r"In (the )?[A-Z]", x) and not all(w in (name or "") for w in re.findall(r"[A-Z][a-z]+", x.split("(")[0]) if w not in ("In", "The"))))
        lines.append(idea)
    if structure:
        lines.append(f"At the end of the opening the structure is: {structure}.")
    left = None
    if theory_until is not None and theory_until < len(plies):
        q = plies[theory_until]
        left = f"{SIDE[chess.WHITE] if q['color'] == 'w' else SIDE[chess.BLACK]} left the master games with " \
               f"{q['num']}{q['san']}."
        lines.append(left)
    # the game's own opening ideas: the first moves out of the book whose purpose is concrete
    ideas = []
    for q in plies[theory_until or 0:(theory_until or 0) + 14]:
        src = q.get("why") if q.get("cls") == "best" else q.get("idea")
        mm = re.match(r"(?:Why|The idea of) (\S+)(?: \([^)]*\))?: ([^;.]+)", src or "")
        if not mm or mm.group(1) != q["san"]:
            continue
        what = mm.group(2).replace("it ", "", 1)
        if re.search(r"attacks|threatens|trades|wins|storms|prepares|challenges|sacrifices|outpost|open", what):
            ideas.append(f"{q['num']}{q['san']} {what}")
        if len(ideas) >= 4:
            break
    if ideas:
        lines.append("In this game: " + "; ".join(ideas) + ".")
    # traps the opening set (a natural developing move that walks into mate)
    for q in plies[:(theory_until or 0) + 10]:
        mt = re.search(r"Trap for (White|Black): if ([^,]+), then (\S+) is mate", q.get("text", ""))
        if mt:
            lines.append(f"{q['num']}{q['san']} sets a trap for {mt.group(1)}: {mt.group(2)} is answered by {mt.group(3)}.")
            break
    plans = list(prof.get("plans", [])) if prof else []
    if board is not None:
        plans = [x for x in plans if _feasible(x, board)]
        named = ["Carlsbad", "IQP", "isolated", "Maroczy", "Hedgehog", "Stonewall", "hanging pawns", "minority attack",
                 "French chain", "King's Indian"]
        plans = [x for x in plans if not any(n.lower() in x.lower() and n.lower() not in (structure or "").lower()
                                             for n in named)]
        # a plan named after another variation or system ("Tartakower (...b6) or Lasker (...Ne4) systems") only
        # belongs to that variation
        ctx = f"{name or ''} {structure or ''}"
        plans = [x for x in plans if all(w in ctx for w in re.findall(r"\b[A-Z][a-z]{3,}\b", x)
                                         if w not in ("White", "Black", "Then", "Often", "With", "After", "Play"))]
    plans = plans[:3]
    # the structure's own plans for both sides (already filtered for pawns that exist)
    splans = {}
    if board is not None:
        try:
            from .structures import named_structures
            ns = named_structures(board)
            if ns:
                for sd in ("white", "black"):
                    ps_ = ns[0].get("plans", {}).get(chess.WHITE if sd == "white" else chess.BLACK, []) or \
                        ns[0].get("plans", {}).get(sd, [])
                    splans[sd] = [x["text"] if isinstance(x, dict) else str(x) for x in ps_
                                  if _feasible(x["text"] if isinstance(x, dict) else str(x), board)][:2]
        except Exception:    # noqa: BLE001
            splans = {}
    who = ("White" if prof and prof.get("side") == "w" else "Black") if prof else None
    return dict(name=name, eco=eco, text=" ".join(x for x in lines if x), plans=plans, plans_for=who,
                structure_plans=splans,
                profile=prof.get("name") if prof else None)


# ------------------------------------------------------------------------------------------------ plan card
# the same bands as the Coach's first look (winning chances): one evaluation language everywhere
BANDS = [(85, "winning"), (65, "better"), (55, "slightly better"), (45, "balanced"), (35, "slightly worse"),
         (15, "worse"), (-1, "losing")]
GOAL = {"winning": "Win it", "better": "Press", "slightly better": "Press gently, keep the edge",
        "balanced": "Keep the balance and improve", "slightly worse": "Keep the balance, neutralise the opponent's play",
        "worse": "Hold", "losing": "Save the game"}


def win_pct(cp: float) -> float:
    import math
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def band(cp_side: float | None) -> str:
    w = win_pct(cp_side if cp_side is not None else 0)
    return next(name for lim, name in BANDS if w >= lim)


def _king_aim(b: chess.Board, col: chess.Color) -> int:
    k = b.king(col)
    if k is None:
        return 0
    zone = chess.SquareSet(chess.BB_KING_ATTACKS[k]) | chess.SquareSet.from_square(k)
    return len({a for sq in zone for a in b.attackers(not col, sq) if b.piece_type_at(a) not in (chess.PAWN, chess.KING)})


def plan_card(b: chess.Board, white_cp: float | None, assess_res: dict, pv: list[str],
              mate: int | None = None) -> dict:
    """A short, stable card per side: goal (from the evaluation and the main asset), the plan (what the side's
    pieces and pawns do in the engine's line), and what to watch out for (the opponent's plan, a king under fire).
    `key` changes only when material, pawns or the evaluation band change; the review folds cards with the same key."""
    lp = line_plan(b.fen(), pv, 12) if pv else {}
    mat = sum(V[p.piece_type] * (1 if p.color else -1) for p in b.piece_map().values())
    out = {}
    bands = {}
    for col in (chess.WHITE, chess.BLACK):
        sd = "white" if col else "black"
        cps = (white_cp or 0) * (1 if col else -1)
        bd = band(cps)
        bands[sd] = bd
        wc = (assess_res.get(sd) or {}).get("win_condition", "")
        if bd in ("worse", "losing") and (not wc or wc.startswith("no clear target")):
            wc = "defend first: cover the weak points, trade the most dangerous enemy piece, and wait for a chance"
        elif wc.startswith("no clear target"):
            wc = ""                                  # no target: say nothing generic
        # where does the engine's line actually play for this side? a wing-specific goal must agree with it
        tb, files = b.copy(stack=False), []
        for u in pv[:12]:
            try:
                mm = chess.Move.from_uci(u)
            except ValueError:
                break
            if mm not in tb.legal_moves:
                break
            if tb.turn == col and not tb.is_castling(mm):
                files.append(chess.square_file(mm.to_square))
            tb.push(mm)
        act = None
        if len(files) >= 3:
            ks = sum(1 for f in files if f >= 5)
            qs = sum(1 for f in files if f <= 2)
            act = "kingside" if ks > len(files) / 2 else "queenside" if qs > len(files) / 2 else None
        if act and (("queenside" in wc and act == "kingside") or ("kingside" in wc and act == "queenside")):
            wc = f"play on the {act}, where the engine's line puts the pieces and pawns"
        goal = f"{GOAL[bd]}: {wc}" if wc else GOAL[bd]
        mine = [f for f in (lp.get(sd) or {}).get("facts", []) if not f.startswith("it wins")]
        theirs = [f for f in (lp.get("black" if col else "white") or {}).get("facts", [])]
        plan = mine[:2]
        watch = []
        aim = _king_aim(b, col)
        if aim >= 3 and (b.pieces(chess.QUEEN, not col)):
            watch.append(f"your king: {aim} enemy pieces aim at it, keep defenders close")
        opp_band = band(-cps)
        if opp_band not in ("winning", "better", "slightly better"):
            theirs = [t for t in theirs if not t.startswith(("it wins", "it comes out"))]
        if theirs:
            t0 = theirs[0]
            if t0.startswith("it wins "):
                watch.append("the opponent can win " + t0[len("it wins "):])
            elif t0.startswith("it comes out "):
                watch.append("the opponent can come out " + t0[len("it comes out "):])
            else:
                watch.append("the opponent's plan: " + t0)
        if mate is not None and ((mate > 0) == (col == chess.WHITE)) and pv:
            mline = b.variation_san([chess.Move.from_uci(u) for u in pv[:min(len(pv), 2 * abs(mate) - 1)]])
            goal = f"Mate: the engine mates in {abs(mate)} ({mline})"
        elif mate is not None and pv:
            watch.insert(0, f"the opponent threatens a forced mate in {abs(mate)}")
        out[sd] = dict(goal=goal, plan=plan, watch=watch[:2], band=bd)
    pawns = tuple(sorted(chess.square_name(s) for s in b.pieces(chess.PAWN, chess.WHITE))) + \
        ("/",) + tuple(sorted(chess.square_name(s) for s in b.pieces(chess.PAWN, chess.BLACK)))
    out["key"] = f"{mat}|{bands['white']}|{' '.join(pawns)}"
    out["line"] = b.variation_san([chess.Move.from_uci(u) for u in pv[:(lp.get('white') or {}).get('plies', 0)]]) if pv else ""
    return out


# ------------------------------------------------------------------------------------------------ story per phase
THEMES = [
    ("storm", r"storms the enemy king", "{side} storms the enemy king with pawns"),
    ("mate", r"threatens mate|forced mate|mates", "{side} goes for mate"),
    ("sac", r"sacrifices", "{side} sacrifices material"),
    ("passer", r"passed pawn|pawn runs|promotes", "{side} pushes a passed pawn"),
    ("file", r"open [a-h]-file|7th rank", "{side} takes open files with the rooks"),
    ("king", r"king walks in|king goes|closer to the action|brings the king", "{side} activates the king"),
    ("material", r"it wins ", "{side} wins material"),
]


def _ev(e: dict) -> str:
    if e.get("mate") == 0:
        return "checkmate"
    if e.get("mate") is not None:
        return f"mate in {abs(e['mate'])} for {'White' if e['mate'] > 0 else 'Black'}"
    return f"{(e.get('cp') or 0) / 100:+.1f}"


def phase_story(plies: list[dict]) -> list[dict]:
    """One paragraph per phase: where it ran, how the evaluation moved, the themes of the moves played, the
    turning point."""
    out = []
    phases = []
    for q in plies:
        ph = q.get("phase")
        if not phases or phases[-1][0] != ph:
            phases.append([ph, []])
        phases[-1][1].append(q)
    by_ply = {int(q["ply"]): q for q in plies}

    def _real_gain(q) -> bool:
        """The game itself (not the engine line) shows the mover ahead in material after the reply."""
        from .material import balance
        col_ = chess.WHITE if q.get("color") == "w" else chess.BLACK
        b0_ = balance(chess.Board(q["fen"]), col_)
        later = [by_ply.get(int(q["ply"]) + k) for k in (1, 3)]
        later = [x for x in later if x]
        if not later:
            return balance(chess.Board(q["fen_after"]), col_) - b0_ >= 1
        return min(balance(chess.Board(x["fen_after"]), col_) for x in later) - b0_ >= 1

    for ph, qs in phases:
        if len(qs) < 4:
            continue
        a, z = qs[0], qs[-1]
        parts = [f"{ph.capitalize()} ({a['num']}{a['san']} to {z['num']}{z['san']}): the evaluation went from "
                 f"{_ev(a['eval'])} to {_ev(z['eval_after'])} (White's view)"]
        for col, name in (("w", "White"), ("b", "Black")):
            seen = {}
            for q in qs:
                if q.get("color") != col or q.get("cls") == "book":
                    continue
                src = q.get("why") if q.get("cls") == "best" else q.get("idea")
                mm = re.match(r"(?:Why|The idea of) ([^\s:]+)(?: \([^)]*\))?: ([^.;]+)", src or "")
                if not mm or mm.group(1) != q["san"]:
                    continue
                piece = q["san"][0] if q["san"][0] in "KQRBN" else "P"
                for key, pat, txt in THEMES:
                    if key == "passer" and piece != "P":
                        continue
                    if key == "king" and piece != "K":
                        continue
                    if key == "king":
                        mv_ = chess.Move.from_uci(q["uci"])
                        cen = lambda sq: chess.square_distance(sq, chess.E4) + chess.square_distance(sq, chess.D5)
                        fwd = (chess.square_rank(mv_.to_square) - chess.square_rank(mv_.from_square)) * (1 if q.get("color") == "w" else -1)
                        if not (cen(mv_.to_square) < cen(mv_.from_square) or fwd > 0):
                            continue                  # a retreat is not "activating the king"
                        wq_ = (q.get("eval") or {}).get("wp", 50)
                        if (wq_ if q.get("color") == "w" else 100 - wq_) < 15:
                            continue                  # in a lost ending the king only runs: not "activating" it
                    if key == "storm" and piece != "P":
                        continue
                    if key == "passer" and "x" in q["san"]:
                        continue                      # a capture is not "pushing" the passed pawn
                    if key == "material" and not _real_gain(q):
                        continue                      # only material the game really won, after the recapture
                    if re.search(pat, mm.group(2)):
                        seen.setdefault(key, (txt, []))[1].append(f"{q['num']}{q['san']}")
                        break
            best = sorted(seen.items(), key=lambda kv: -len(kv[1][1]))[:2]
            for key, (txt, mvs) in best:
                if len(mvs) >= 2 or key in ("sac", "mate"):
                    parts.append(txt.format(side=name) + f" ({', '.join(mvs[:3])})")
        # the turning point: the costly move after which the side that was better (or level) is worse
        def _w(e, white):
            if e.get("mate") is not None:
                v = 100.0 if e["mate"] > 0 else 0.0
            else:
                v = win_pct(e.get("cp") or 0)
            return v if white else 100 - v
        def _lasting(q) -> bool:
            """The swing still holds 3 moves later (the opponent did not hand it straight back)."""
            k = int(q["ply"])
            later = [by_ply.get(k + j) for j in (2, 4, 6)]
            later = [x for x in later if x]
            return bool(later) and all(_w(x["eval_after"], q["color"] == "w") < 45 for x in later)
        turns = [q for q in qs if q.get("cls") in ("mistake", "blunder", "inaccuracy")
                 and _w(q["eval"], q["color"] == "w") >= 45 and _w(q["eval_after"], q["color"] == "w") < 40
                 and _lasting(q)]
        if turns:
            worst = max(turns, key=lambda q: q.get("loss") or 0)
            parts.append(f"the turning point is {worst['num']}{worst['san']}{worst.get('symbol', '')}: after it "
                         f"{'White' if worst['color'] == 'w' else 'Black'} is worse")
        out.append(dict(phase=ph, ply=a["ply"], text="; ".join(parts) + "."))
    return out
