"""LLM <-> engine bridge: the LLM asks questions, the engine answers with verifiable facts.

Design (docs/llm/bridge.md):
  * The LLM never sees a free-form evaluation. Every answer is a FACT with an id (F1, F2, ...), a short canonical
    sentence, the SAN lines it rests on and the squares it mentions.
  * Questions are budgeted (default 8 per position).
  * The LLM writes its note with [F#] citations; cu.checker verifies the note against the facts it cites.

Tools (also exported as JSON function specs for Gemini / any function-calling LLM in TOOL_SPECS):
  overview()                 position summary: who is better, the engine's candidate moves, equal moves, boxed-in units
  pass_turn()                what would the opponent do if the side to move passed?
  try_move(move)             play a move: engine line, what the reply attacks, motifs, material outcome, vs. the best
  compare(a, b)              two moves side by side
  remove_piece(square)       how much does this unit matter? (engine with the unit removed)
  piece_squares(square)      where can this unit go, and which of those squares are safe?
  after_moves(moves)         play a given sequence, then: who is better and the engine line from there
"""
from __future__ import annotations

import json
import os

import chess

from lab import concepts as C
from cu.engine import EnginePool
from cu.scoring import win_pct
from lab.solver import settle
import sys as _sys
_sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__file__), "..", "..", "ml"))
from lab.understand import (attacked_by_reply, after, material_text, plan_step, problem_before, san_line, side)

BUDGET = 8

TOOL_SPECS = [
    dict(name="overview", description="Summary of the position: who is better, the engine's candidate moves, which "
         "moves are about equally good, units with almost no safe squares.", parameters=dict(type="object", properties={})),
    dict(name="pass_turn", description="What would the opponent do if the side to move did nothing? Reveals threats.",
         parameters=dict(type="object", properties={})),
    dict(name="try_move", description="Play one move (SAN) for the side to move and see how it turns out.",
         parameters=dict(type="object", properties=dict(move=dict(type="string")), required=["move"])),
    dict(name="compare", description="Compare two candidate moves (SAN).",
         parameters=dict(type="object", properties=dict(a=dict(type="string"), b=dict(type="string")), required=["a", "b"])),
    dict(name="remove_piece", description="How much does the unit on this square matter? (square like h8)",
         parameters=dict(type="object", properties=dict(square=dict(type="string")), required=["square"])),
    dict(name="piece_squares", description="Where can the unit on this square go, and which squares are safe?",
         parameters=dict(type="object", properties=dict(square=dict(type="string")), required=["square"])),
    dict(name="relations", description="Relational facts about the opponent's position that the engine's best line "
         "exploits: under-defended units, overloaded defenders, king flight squares, pins, blocked defences.",
         parameters=dict(type="object", properties={})),
    dict(name="idea", description="The idea network's estimate of the motif(s) behind the engine's best line, with "
         "confidence (a learned estimate, not engine-verified).", parameters=dict(type="object", properties={})),
    dict(name="why_not", description="Why a tempting move (SAN) is not the solution: what the right idea needs that "
         "this move lacks (tempo, a protected square, covering an escape square, hitting two targets, ...).",
         parameters=dict(type="object", properties=dict(move=dict(type="string")), required=["move"])),
    dict(name="purpose", description="What a move (SAN) threatens next and what it takes away from the opponent.",
         parameters=dict(type="object", properties=dict(move=dict(type="string")), required=["move"])),
    dict(name="describe", description="The full structure description of the position (all components), "
         "no moves named.", parameters=dict(type="object", properties={})),
    dict(name="structure", description="The pawn structure: named structure(s), each side's standard plans (pawn breaks, "
         "outposts, files, targets, majorities, chain bases, king shelter). Knowledge, not engine-verified.",
         parameters=dict(type="object", properties={})),
    dict(name="plan_fit", description="How a move (SAN) relates to the pawn structure: which plan it serves, which "
         "opponent pawn levers it stops, what it changes in the structure.",
         parameters=dict(type="object", properties=dict(move=dict(type="string")), required=["move"])),
    dict(name="plans_now", description="Middlegame only: static profile (bad bishops, outposts, weak pawns, shelter) and "
         "each structural plan for both sides checked by the engine: ready, playable, premature (with refutation) or "
         "not yet (with the reason).", parameters=dict(type="object", properties={})),
    dict(name="pawn_balance", description="Both sides' pawns compared: islands, isolated, doubled, doubled isolated, "
         "backward, hanging, passed (protected/outside/connected), majorities; the plans and trade wishes that follow, "
         "each trade wish checked by the engine.", parameters=dict(type="object", properties={})),
    dict(name="piece_values", description="Contextual piece values: which pieces are worth more or less than usual, "
         "which pairs work together, which equal trades each side wants. Slow (many engine searches).",
         parameters=dict(type="object", properties={})),
    dict(name="after_moves", description="Play a sequence of SAN moves from the current position, then evaluate.",
         parameters=dict(type="object", properties=dict(moves=dict(type="array", items=dict(type="string"))),
                         required=["moves"])),
]


def standing(cp: int | None, mate: int | None) -> str:
    """Human words for an evaluation from the side to move (no numbers)."""
    if mate is not None:
        return "has a forced mate" if mate > 0 else "gets mated by force"
    w = win_pct(cp)
    for lo, word in ((85, "is winning"), (62, "is clearly better"), (54, "is slightly better"), (46, "is about equal"),
                     (38, "is slightly worse"), (15, "is clearly worse")):
        if w >= lo:
            return word
    return "is losing"


def _score(line) -> tuple[int | None, int | None]:
    return (line.cp, line.mate)


class Session:
    def __init__(self, fen: str, facts: list | None = None, asked: int = 0, budget: int = BUDGET):
        self.fen, self.facts, self.asked, self.budget = fen, facts or [], asked, budget
        self.board = chess.Board(fen)

    # -------------------------------------------------------------- persistence (one JSON per position)
    def save(self, path: str):
        json.dump(dict(fen=self.fen, facts=self.facts, asked=self.asked, budget=self.budget), open(path, "w"), indent=1)

    @classmethod
    def load(cls, path: str) -> "Session":
        d = json.load(open(path))
        return cls(d["fen"], d["facts"], d["asked"], d.get("budget", BUDGET))

    # -------------------------------------------------------------- facts
    def _add(self, tool: str, args: dict, text: str, lines: list[str] = (), squares: list[str] = (),
             moves: list[str] = (), tags: list[str] = ()) -> dict:
        f = dict(id=f"F{len(self.facts) + 1}", tool=tool, args=args, text=text, lines=list(lines),
                 squares=sorted(set(squares)), moves=sorted(set(moves)), tags=list(tags))
        self.facts.append(f)
        return f

    def _parse(self, san: str) -> chess.Move:
        return self.board.parse_san(san)

    def _line_facts(self, b: chess.Board, ucis: list[str]) -> tuple[str, list[str], list[str]]:
        """SAN text, the SAN moves and the squares of a line."""
        moves, sq, x = [], [], b.copy()
        for u in ucis:
            m = chess.Move.from_uci(u)
            if m not in x.legal_moves:
                break
            moves.append(x.san(m))
            sq += [chess.square_name(m.from_square), chess.square_name(m.to_square)]
            x.push(m)
        return san_line(b, ucis), moves, sq

    # -------------------------------------------------------------- tools
    def call(self, pool: EnginePool, tool: str, args: dict, nodes: int = 600_000) -> list[dict]:
        if self.asked >= self.budget:
            return [dict(id=None, text=f"Question budget used up ({self.budget}). Write the note now.")]
        self.asked += 1
        try:
            return getattr(self, "t_" + tool)(pool, nodes, **args)
        except (ValueError, AssertionError) as e:
            self.asked -= 1
            return [dict(id=None, text=f"Not possible: {e}")]

    def t_overview(self, pool, nodes):
        b = self.board
        top = pool.analyse([b.fen()], nodes=nodes, multipv=5)[0].lines
        me = side(b.turn)
        out = []
        sq = []
        cands = []
        for ln in top:
            m = chess.Move.from_uci(ln.pv[0])
            cands.append(b.san(m))
            sq += [chess.square_name(m.from_square), chess.square_name(m.to_square)]
        text = f"{me} to move {standing(*_score(top[0]))}. Engine candidates in order: {', '.join(cands)}."
        out.append(self._add("overview", {}, text, moves=cands, squares=sq, tags=["standing", "candidates"]))
        if len(top) >= 2:
            best = top[0]
            gap = (win_pct(best.cp) - win_pct(top[1].cp)) if best.mate is None and top[1].mate is None else None
            if gap is not None and gap >= 10:
                out.append(self._add("overview", {}, f"{cands[0]} is clearly the best move; the next one, {cands[1]}, is "
                                     "clearly worse.", moves=cands[:2], tags=["only-move"]))
        pl = plan_step(b, top)
        if pl:
            out.append(self._add("overview", {}, f"{', '.join(pl['equal_moves'])} are about equally good, so the plan "
                                 "matters more than the exact move.", moves=pl["equal_moves"], tags=["equal-moves"]))
            for bx in pl["boxed"]:
                t = f"The {bx['unit']} has almost no safe squares (boxed in)"
                t += f"; in the engine lines it comes out with {bx['exit']}." if bx["exit"] else "."
                out.append(self._add("overview", {}, t, squares=[bx["unit"].split()[-1]],
                                     moves=[bx["exit"]] if bx["exit"] else [], tags=["boxed-in"]))
            if pl["shared"]:
                ks = [k for k, _ in pl["shared"]]
                out.append(self._add("overview", {}, "Moves that come back in several engine lines: " + ", ".join(ks) + ".",
                                     moves=ks, tags=["recurring"]))
        t, mv, s2 = self._line_facts(b, top[0].pv[:8])
        out.append(self._add("overview", {}, f"Engine main line: {t}.", lines=[t], moves=mv, squares=s2, tags=["line"]))
        return out

    def t_pass_turn(self, pool, nodes):
        b = self.board
        if b.is_check():
            return [self._add("pass_turn", {}, f"{side(b.turn)} is in check, so passing is impossible.", tags=["check"])]
        p = problem_before(pool, b, nodes)
        nb = b.copy()
        nb.push(chess.Move.null())
        r = pool.analyse([nb.fen()], nodes=nodes)[0]
        t, mv, sq = self._line_facts(nb, r.best.pv[:6])
        me = side(b.turn)
        if p and p.get("kind") == "threat":
            text = f"If {me} passed, the opponent would play {t}"
            text += ", ending in mate." if p.get("mate") else (f", and {p['material']}." if p.get("material") else ".")
            if p.get("target"):
                text += f" The {p['target']} is attacked by the {p['by']}."
            squares = sq + ([p["target_sq"]] if p.get("target_sq") else []) + [p["by"].split()[-1]]
            return [self._add("pass_turn", {}, text, lines=[t], moves=mv, squares=squares,
                              tags=["threat"] + (["mate"] if p.get("mate") else []))]
        if p and p.get("kind") == "pressure":
            return [self._add("pass_turn", {}, f"No direct threat, but if {me} passed, {t} would follow and {me}'s "
                              "position would get clearly worse: the opponent has the initiative.", lines=[t], moves=mv,
                              squares=sq, tags=["pressure"])]
        return [self._add("pass_turn", {}, f"If {me} passed, nothing serious would happen (the opponent's best: {t}). "
                          "There is no threat to meet.", lines=[t], moves=mv, squares=sq, tags=["no-threat"])]

    def _settled(self, pool, b, uci, nodes):
        a = after(b, uci)
        if a.is_game_over():
            return a, [uci], None
        r = pool.analyse([a.fen()], nodes=nodes)[0]
        line = [uci] + settle(pool, a, r.best.pv[:7], nodes // 2)
        return C.boards_along(b, line)[-1], line, r.best

    def t_try_move(self, pool, nodes, move: str):
        b = self.board
        m = self._parse(move)
        san = b.san(m)
        top = pool.analyse([b.fen()], nodes=nodes, multipv=3)[0].lines
        best_san = b.san(chess.Move.from_uci(top[0].pv[0]))
        end, line, rb = self._settled(pool, b, m.uci(), nodes)
        a = after(b, m.uci())
        t, mv, sq = self._line_facts(b, line)
        me = side(b.turn)
        if a.is_checkmate():
            return [self._add("try_move", dict(move=move), f"{san} is mate.", lines=[t], moves=mv, squares=sq,
                              tags=["mate"])]
        st = standing(-rb.cp if rb.cp is not None else None, -rb.mate if rb.mate is not None else None)
        parts = [f"After {san}, {me} {st}. Engine line: {t}."]
        tags = []
        if san == best_san:
            parts.append(f"{san} is the engine's first choice.")
            tags.append("best")
        else:
            wb = win_pct(top[0].cp) if top[0].mate is None else (100 if top[0].mate > 0 else 0)
            wa = 100 - (win_pct(rb.cp) if rb.mate is None else (100 if rb.mate > 0 else 0))
            mated = rb.mate is not None and rb.mate > 0          # the opponent mates after this move
            if mated and not (top[0].mate is not None and top[0].mate < 0):
                parts.append(f"That runs into a forced mate, which {best_san} avoids.")
                tags += ["worse", "mate"]
            elif mated and top[0].mate is not None and top[0].mate < 0 and abs(rb.mate) + 1 < abs(top[0].mate):
                parts.append(f"Both lose by force, but this one gets mated sooner than {best_san}.")
                tags += ["worse", "mate"]
            elif wb - wa >= 10:
                parts.append(f"That is clearly worse than {best_san}.")
                tags.append("worse")
            elif wb - wa >= 4:
                parts.append(f"That is a bit worse than {best_san}.")
                tags.append("slightly-worse")
            else:
                parts.append(f"That is about as good as {best_san}.")
                tags.append("equal")
            mv.append(best_san)
        reply = chess.Move.from_uci(line[1]) if len(line) > 1 else None
        if reply and reply in a.legal_moves and not a.is_capture(reply):
            hits = attacked_by_reply(a, reply)
            if len(hits) >= 2:
                parts.append(f"The reply {a.san(reply)} attacks {' and '.join(hits[:2])} at once.")
                sq += [h.split()[-1] for h in hits[:2]]
                tags.append("double-attack")
        last = chess.Move.from_uci(line[-1])
        prev = C.boards_along(b, line)[-2]
        unsettled = prev.is_capture(last) or end.is_check()   # line stops mid-exchange: no material claim
        mt = "" if unsettled else material_text(b, end, b.turn)
        theirs = "" if unsettled else material_text(b, end, not b.turn)
        if mt:
            parts.append(f"By the end of the line {mt}.")
        elif theirs:
            parts.append(f"By the end of the line {theirs}.")
        for e in C.detect_tactics(b, line)[:2]:
            if e.concept == "quiet-move":
                continue
            who = me if e.ply % 2 == 0 else side(not b.turn)
            detail = "material is given first and won back at the end of the line" if e.concept == "sacrifice" else e.detail
            parts.append(f"Motif for {who}: {e.concept.replace('-', ' ')} ({detail}).")
            sq += list(e.squares or [])
            tags.append(e.concept)
        return [self._add("try_move", dict(move=move), " ".join(parts), lines=[t], moves=mv, squares=sq, tags=tags)]

    def t_compare(self, pool, nodes, a: str, b: str):
        fa = self.t_try_move(pool, nodes, a)[0]
        fb = self.t_try_move(pool, nodes, b)[0]
        return [fa, fb]

    def t_remove_piece(self, pool, nodes, square: str):
        b = self.board
        s = chess.parse_square(square)
        pc = b.piece_at(s)
        assert pc and pc.piece_type != chess.KING, f"no removable unit on {square}"
        x = b.copy()
        x.remove_piece_at(s)
        assert x.is_valid() or not x.is_check(), "removing it leaves an illegal position"
        r0 = pool.analyse([b.fen()], nodes=nodes)[0].best
        r1 = pool.analyse([x.fen()], nodes=nodes)[0].best
        # internal-pawn scale (additive in material); win% saturates in decided positions (see lab/piece_values.py)
        from lab.piece_values import internal_pawns
        v0 = internal_pawns(b, r0.cp, r0.mate)
        v1 = internal_pawns(x, r1.cp, r1.mate)
        mine = pc.color == b.turn
        d = (v0 - v1) if mine else (v1 - v0)   # how much the owner loses by not having it (internal pawns)
        unit = f"{C.NAME[pc.piece_type]} on {square}"
        nominal = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9}[pc.piece_type] * 2.5      # typical internal value of the unit
        if d >= 1.6 * nominal:
            imp = "is essential to its side: it is worth far more than its usual value here"
        elif d >= 1.2 * nominal:
            imp = "is worth more than its usual value here"
        elif d >= 0.8 * nominal:
            imp = "is worth about its usual value"
        elif d >= 0.3 * nominal:
            imp = "is worth less than usual here"
        elif d <= -0.4:
            imp = "is in its own side's way: its side would be better off without it"
        else:
            imp = "does almost nothing right now"
        bm0 = b.san(chess.Move.from_uci(r0.pv[0]))
        bm1 = x.san(chess.Move.from_uci(r1.pv[0])) if r1.pv else None
        t = f"The {unit} {imp}."
        mv = [bm0]
        changed = False
        if bm1 and bm1 != bm0 and abs(d) >= 3 and chess.Move.from_uci(r0.pv[0]) in x.legal_moves:
            # confirm: in the position without the unit, the old best move must be clearly worse than the new one
            from lab.understand import value_of
            v_old = value_of(pool, x, r0.pv[0], nodes)
            v_new = value_of(pool, x, r1.pv[0], nodes)
            changed = win_pct(v_new) - win_pct(v_old) >= 5
        if changed:
            t += f" Without it the best move would change from {bm0} to {bm1}."
            mv.append(bm1)
        return [self._add("remove_piece", dict(square=square), t, squares=[square], moves=mv, tags=["importance"])]

    def t_piece_squares(self, pool, nodes, square: str):
        b = self.board
        s = chess.parse_square(square)
        pc = b.piece_at(s)
        assert pc, f"no unit on {square}"
        x = b.copy()
        x.turn = pc.color
        dests = sorted({chess.square_name(m.to_square) for m in x.pseudo_legal_moves if m.from_square == s})
        def ok(d):
            q = chess.parse_square(d)
            if not x.is_attacked_by(not pc.color, q):
                return True
            cap = x.piece_at(q)
            if cap and C.VAL[cap.piece_type] >= C.VAL[pc.piece_type]:
                return True
            y = x.copy()
            y.remove_piece_at(s)
            y.set_piece_at(q, pc)
            lowest = min(C.VAL[y.piece_type_at(t)] for t in y.attackers(not pc.color, q))
            return y.is_attacked_by(pc.color, q) and lowest >= C.VAL[pc.piece_type]   # defended, only an even trade
        safe = [d for d in dests if ok(d)]
        unit = f"{C.NAME[pc.piece_type]} on {square}"
        t = (f"The {unit} can go to {', '.join(dests) if dests else 'no square'}; safe among them: "
             f"{', '.join(safe) if safe else 'none'}.")
        return [self._add("piece_squares", dict(square=square), t, squares=[square] + dests,
                          tags=["boxed-in"] if len(safe) <= 1 else [])]

    # -------------------------------------------------------------- v2 tools (ML project): relations, idea, why_not
    def _best_line(self, pool, nodes):
        r = pool.analyse([self.board.fen()], nodes=nodes)[0].best
        return settle(pool, self.board, r.pv[:8], nodes // 2) if r else []

    def t_relations(self, pool, nodes):
        from chessml.hint import relations
        line = self._best_line(pool, nodes)
        rel = relations(self.board, line, set())
        if not rel:
            return [self._add("relations", {}, "No special relation found in the opponent's position.", tags=["relations"])]
        sq = [q for r_ in rel for q in __import__("re").findall(r"\b[a-h][1-8]\b", r_)]
        return [self._add("relations", {}, " ".join(rel), squares=sq, tags=["relations"])]

    def t_idea(self, pool, nodes):
        import torch
        from chessml.encode import encode_from_start
        from chessml.hint import load_model
        from chessml.train import MOTIFS
        if not hasattr(Session, "_net"):
            Session._net = load_model()
        net, voc = Session._net
        line = self._best_line(pool, nodes)
        boards, mv, n = encode_from_start(self.board.fen(), line)
        with torch.no_grad():
            o = net(torch.from_numpy(boards[None].astype("int64")), torch.from_numpy(mv[None].astype("int64")),
                    torch.tensor([n]))
        p = torch.sigmoid(o["themes"])[0].numpy()
        top = sorted(((t, float(p[voc["themes"].index(t)])) for t in MOTIFS if t in voc["themes"]), key=lambda t: -t[1])[:3]
        words = ", ".join(f"{t} ({'likely' if v >= 0.6 else 'possible'})" for t, v in top if v >= 0.25) or "no clear motif"
        return [self._add("idea", {}, f"Idea network estimate for the engine's best line: {words}.",
                          tags=["idea"] + [t for t, v in top if v >= 0.25])]

    def t_why_not(self, pool, nodes, move: str):
        from chessml.hint import why_not
        line = self._best_line(pool, nodes)
        m = self._parse(move)
        if line and chess.Move.from_uci(line[0]) == m:
            return [self._add("why_not", dict(move=move), f"{self.board.san(m)} is the engine's choice.", moves=[self.board.san(m)])]
        conds = why_not(pool, self.board, self.board.san(m), line)
        text = f"{self.board.san(m)} is not the solution. " + (" ".join(conds) if conds else "It is simply weaker.")
        return [self._add("why_not", dict(move=move), text, moves=[self.board.san(m)], tags=["why-not"])]

    def t_purpose(self, pool, nodes, move: str):
        from lab.idea_system import purpose
        m = self._parse(move)
        p = purpose(pool, self.board, m, nodes)
        parts = []
        if p["threat"] == "mate":
            parts.append("it creates a mating threat")
        elif p["threat"]:
            parts.append("it creates a threat" + (f" against {p['threat'][1]}" if p["threat"][1] else "") +
                         (f" ({p['threat'][2]} if ignored)" if p["threat"][2] else ""))
        if p["prevents"]:
            parts.append(f"it takes away {p['prevents']}")
        text = f"{self.board.san(m)}: " + ("; ".join(parts) if parts else "no direct threat or prevention; a positional move") + "."
        return [self._add("purpose", dict(move=move), text, moves=[self.board.san(m)], tags=["purpose"])]

    def t_describe(self, pool, nodes):
        from lab.idea_system import describe
        d = describe(pool, self.board.fen(), nodes)
        return [self._add("describe", {}, d["text"], moves=d["facts"]["good"], tags=["describe"])]

    def t_structure(self, pool, nodes):
        from lab import structures as ST
        text = ST.describe(self.board) or "No named structure and no clear structural plans."
        return [self._add("structure", {}, text, moves=[], tags=["structure"])]

    def t_plan_fit(self, pool, nodes, move: str):
        from lab import structures as ST
        m = self._parse(move)
        text = ST.explain_move(self.board, m) or f"{self.board.san(m)} does not follow a structural plan."
        return [self._add("plan_fit", dict(move=move), text, moves=[self.board.san(m)], tags=["structure"])]

    def t_plans_now(self, pool, nodes):
        from lab import plan_play as PP
        rep = PP.middlegame_report(pool, self.board, nodes)
        moves = [r["move"] for d in (rep["plans"] or {}).values() if d for r in d["rows"] if r.get("move")]
        return [self._add("plans_now", {}, PP.render(rep), moves=[], tags=["structure", "plan"])]

    def t_pawn_balance(self, pool, nodes):
        from lab import plan_play as PP
        from lab import structures as ST
        text = ST.describe_balance(ST.pawn_balance(self.board))
        rows = PP.check_trade_ideas(pool, self.board, nodes=(nodes, nodes * 3))
        tc = PP.render_trade_checks(rows)
        return [self._add("pawn_balance", {}, text + (" " + tc if tc else ""), tags=["structure"])]

    def t_piece_values(self, pool, nodes):
        from lab.piece_values import Evaluator, PieceValues, describe
        rep = PieceValues(Evaluator(pool, nodes=(nodes, nodes * 3)), self.board).report()
        text = describe(rep) or "No piece is clearly worth more or less than usual, and no equal trade stands out."
        return [self._add("piece_values", {}, text, tags=["importance"])]

    def t_after_moves(self, pool, nodes, moves: list[str]):
        b = self.board.copy()
        ucis = []
        for s in moves:
            m = b.parse_san(s)
            ucis.append(m.uci())
            b.push(m)
        t0, mv0, sq0 = self._line_facts(self.board, ucis)
        if b.is_game_over():
            return [self._add("after_moves", dict(moves=moves), f"After {t0} the game is over ({b.result()}).",
                              lines=[t0], moves=mv0, squares=sq0, tags=["game-over"])]
        r = pool.analyse([b.fen()], nodes=nodes)[0].best
        t1, mv1, sq1 = self._line_facts(b, r.pv[:6])
        st = standing(r.cp, r.mate)
        return [self._add("after_moves", dict(moves=moves), f"After {t0}, {side(b.turn)} to move {st}; engine line: {t1}.",
                          lines=[t0, t1], moves=mv0 + mv1, squares=sq0 + sq1, tags=["hypothesis"])]


def open_session(path: str, fen: str, budget: int = BUDGET) -> Session:
    s = Session(fen, budget=budget)
    if os.path.dirname(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    s.save(path)
    return s
