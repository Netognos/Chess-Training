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


def line_plan(fen: str, pv: list[str], plies: int = 16) -> dict:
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
    checks = {chess.WHITE: 0, chess.BLACK: 0}
    promoted = {}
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
            where.pop(m.to_square, None)
        if b.gives_check(m):
            checks[col] += 1
        start = where.pop(m.from_square, m.from_square)
        pt = b.piece_type_at(m.from_square)
        b.push(m)
        n += 1
        where[m.to_square] = start
        if pt == chess.PAWN and start in pawns[col]:
            pawns[col][start].append(m.to_square)
            if m.promotion:
                promoted[start] = m.to_square
        elif pt == chess.KING:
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
            if b.piece_at(end) is None or b.piece_at(end).color != col:
                if s0 not in promoted:
                    continue
            dist = abs(chess.square_rank(end) - chess.square_rank(s0))
            fl = chess.FILE_NAMES[chess.square_file(end)]
            fl = chess.FILE_NAMES[chess.square_file(s0)] if chess.square_file(s0) == chess.square_file(end) else fl
            if s0 in promoted:
                facts.append((10, f"the {fl}-pawn runs {chess.square_name(s0)}-{chess.square_name(end)} and promotes"))
            elif dist >= 2 and _passed(b, end):
                facts.append((8, f"the passed {fl}-pawn runs {chess.square_name(s0)}-{chess.square_name(end)}"))
            elif dist >= 2:
                facts.append((4, f"the pawn on {chess.square_name(s0)} advances to {chess.square_name(end)}"))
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
            if stop:
                job = f" to stop the {chess.FILE_NAMES[chess.square_file(stop[0])]}-pawn"
            elif escort:
                job = f" to escort the {chess.FILE_NAMES[chess.square_file(escort[0])]}-pawn"
            elif hit:
                job = f" to attack the pawn on {chess.square_name(hit[0])}"
            elif chess.PAWN in taken[col]:
                job = " to collect pawns"
            facts.append((7, f"the king goes {chess.square_name(kp[0])}-{chess.square_name(k)}{job}"))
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
                own_p = [sq for sq in b.pieces(chess.PAWN, col) if chess.square_file(sq) == fl and _passed(b, sq)]
                en_p = [sq for sq in b.pieces(chess.PAWN, them) if chess.square_file(sq) == fl and _passed(b, sq)]
                behind = lambda sq, c: (chess.square_rank(end) < chess.square_rank(sq)) == (c == chess.WHITE)
                if own_p and behind(own_p[0], col):
                    role = f" behind its passed {chess.FILE_NAMES[fl]}-pawn"
                elif en_p and behind(en_p[0], them):
                    role = f" behind the enemy {chess.FILE_NAMES[fl]}-pawn"
                elif en_p:
                    role = f" in front of the enemy {chess.FILE_NAMES[fl]}-pawn"
                elif chess.square_rank(end) == (6 if col == chess.WHITE else 1):
                    role = " on the 7th rank"
                elif not any(b.piece_type_at(chess.square(fl, r)) == chess.PAWN for r in range(8)):
                    role = f" on the open {chess.FILE_NAMES[fl]}-file"
            if not role and len(path) < 3:
                continue
            facts.append((5 if role else 2, f"the {PN[pt]} goes {chess.square_name(s0)}-{chess.square_name(end)}{role}"))
            arrows.append({"from": chess.square_name(s0), "to": chess.square_name(end), "dash": True, "opacity": 0.7})
        if checks[col] >= 3:
            facts.append((6, f"{checks[col]} checks keep the enemy king busy"))
        # material won along the line (net, by pieces)
        from .review import material_words
        net_ = sum(V[x] for x in taken[col]) - sum(V[x] for x in taken[them])
        won = material_words(list(taken[col]), list(taken[them]))
        if net_ >= 1 and won:
            simple = len(taken[col]) + len(taken[them]) <= 3
            facts.append((9, f"it wins {won}" if simple else f"it comes out {net_} point{'s' if net_ > 1 else ''} ahead in material"))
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
    for key, pat, _ in CAUSES:
        if re.search(pat, t):
            return key
    if re.match(r"Why \S+(?: \([^)]*\))?: (it wins|it starts a forced mate|it mates)", p.get("why") or ""):
        return "missed_win"
    ref = next((ln for ln in p.get("lines", []) if ln.get("kind") == "refutation"), None)
    if ref and len(ref.get("moves", [])) >= 2:
        r1 = ref["moves"][1]["san"]
        if "+" in r1 or "x" in r1:
            return "forcing"
    if p.get("phase") == "endgame":
        return "endgame"
    return "plan"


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
            mv = ", ".join(f"{x['num']}{x['san']}" for x in ps[:4])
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
            elif key == "plan":
                ex = []
                for x in ps[:2]:
                    mw = re.match(r"Why (\S+)(?: \([^)]*\))?: ([^;.]+)", x.get("why") or "")
                    if mw:
                        ex.append(f"at {x['num']}{x['san']}, the engine's {mw.group(1)}: {mw.group(2).replace('it ', '', 1)}")
                if ex:
                    res.append(dict(cause=key, moves=[x["ply"] for x in ps], loss=round(sum(x.get("loss", 0) for x in ps), 1),
                                    text="Quiet moves need a plan: " + "; ".join(ex) + "."))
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
        good = [p for p in plies if p.get("color") == col and p.get("cls") == "best" and not _recapture(p)
                and not chess.Board(p["fen"]).is_check()
                and (p.get("phase") == "endgame" or p.get("why", "").find("forced mate") >= 0)]
        if len(res) < 3 and len(good) >= 3:
            res.append(dict(cause="strength", moves=[x["ply"] for x in good[:4]], loss=0,
                            text=f"Keep doing: {len(good)} engine moves found in the critical phase "
                                 f"({', '.join(x['num'] + x['san'] for x in good[:4])})."))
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


_PAWN_TOK = re.compile(r"(?<![A-Za-z])(\.\.\.)?([a-h])(x[a-h])?([1-8])(?![0-9])")


def _feasible(text: str, b: chess.Board) -> bool:
    """A plan sentence that names pawn moves ('...dxc4 and ...b5', 'c3 + d4') is kept only if every such pawn move
    is still possible: a pawn of that side on the file, behind the target, and for a capture a target to take."""
    for m in _PAWN_TOK.finditer(text):
        black = bool(m.group(1))
        col = chess.BLACK if black else chess.WHITE
        f = "abcdefgh".index(m.group(2))
        to = chess.square("abcdefgh".index(m.group(3)[1]) if m.group(3) else f, int(m.group(4)) - 1)
        own = [q for q in b.pieces(chess.PAWN, col) if chess.square_file(q) == f]
        if b.piece_at(to) == chess.Piece(chess.PAWN, col):
            continue                                  # already there
        if not own:
            return False
        if not any((chess.square_rank(q) < chess.square_rank(to)) == (col == chess.WHITE) for q in own):
            return False
        if m.group(3) and b.color_at(to) != (not col):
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
    plans = list(prof.get("plans", [])) if prof else []
    if board is not None:
        plans = [x for x in plans if _feasible(x, board)]
    plans = plans[:3]
    who = ("White" if prof and prof.get("side") == "w" else "Black") if prof else None
    return dict(name=name, eco=eco, text=" ".join(x for x in lines if x), plans=plans, plans_for=who,
                profile=prof.get("name") if prof else None)


# ------------------------------------------------------------------------------------------------ plan card
BANDS = [(250, "winning"), (100, "better"), (-100, "balanced"), (-250, "worse"), (-100000, "losing")]
GOAL = {"winning": "Win it", "better": "Press", "balanced": "Keep the balance and improve",
        "worse": "Hold", "losing": "Save the game"}


def band(cp_side: float | None) -> str:
    c = cp_side if cp_side is not None else 0
    return next(name for lim, name in BANDS if c >= lim)


def _king_aim(b: chess.Board, col: chess.Color) -> int:
    k = b.king(col)
    if k is None:
        return 0
    zone = chess.SquareSet(chess.BB_KING_ATTACKS[k]) | chess.SquareSet.from_square(k)
    return len({a for sq in zone for a in b.attackers(not col, sq) if b.piece_type_at(a) not in (chess.PAWN, chess.KING)})


def plan_card(b: chess.Board, white_cp: float | None, assess_res: dict, pv: list[str]) -> dict:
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
            wc = "no fixed target yet: improve the worst-placed piece"
        goal = f"{GOAL[bd]}: {wc}" if wc else GOAL[bd]
        mine = [f for f in (lp.get(sd) or {}).get("facts", []) if not f.startswith("it wins")]
        theirs = [f for f in (lp.get("black" if col else "white") or {}).get("facts", [])]
        plan = mine[:2]
        watch = []
        aim = _king_aim(b, col)
        if aim >= 3 and (b.pieces(chess.QUEEN, not col)):
            watch.append(f"your king: {aim} enemy pieces aim at it, keep defenders close")
        if theirs:
            t0 = theirs[0]
            if t0.startswith("it wins "):
                watch.append("the opponent can win " + t0[len("it wins "):])
            elif t0.startswith("it comes out "):
                watch.append("the opponent can come out " + t0[len("it comes out "):])
            else:
                watch.append("the opponent's plan: " + t0)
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
                for key, pat, txt in THEMES:
                    if re.search(pat, mm.group(2)):
                        seen.setdefault(key, (txt, []))[1].append(f"{q['num']}{q['san']}")
                        break
            best = sorted(seen.items(), key=lambda kv: -len(kv[1][1]))[:2]
            for key, (txt, mvs) in best:
                if len(mvs) >= 2 or key in ("sac", "mate"):
                    parts.append(txt.format(side=name) + f" ({', '.join(mvs[:3])})")
        worst = max(qs, key=lambda q: q.get("loss") or 0)
        if (worst.get("loss") or 0) >= 10 and worst.get("cls") in ("mistake", "blunder"):
            parts.append(f"the turning point is {worst['num']}{worst['san']}{worst.get('symbol', '')}")
        out.append(dict(phase=ph, ply=a["ply"], text="; ".join(parts) + "."))
    return out
