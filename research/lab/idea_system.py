"""One system: describe the idea of a position in words, without naming a move, from every component built so far.

Works on ANY position (no known solution needed): the engine supplies the candidate moves. Components:
  engine (MultiPV)          who is better; the set of GOOD moves (within GOOD_WP win% of the best)
  pass test                 the opponent's threat if we did nothing (cu.understand.problem_before)
  defensive relations       our units that are attacked / loose / pinned (the missing piece for defensive positions)
  attacking relations       the opponent's weaknesses along the best line (chessml.hint.relations)
  idea network              motif estimate for the best line (learned; reported as "likely")
  purpose of a move         what a (quiet) move threatens next and what it takes away from the opponent
  shared plan               for several good moves: the purposes they have in common
  why-not                   why the most natural non-good move fails (chessml.hint.why_not)
Output: dict(facts=..., text=...). The text obeys the multi-option rule (check_multi): no move notation, no
destination square of any good move, no instruction words.
"""
from __future__ import annotations

import os
import re
import sys

import chess

from lab import concepts as C
from cu.scoring import win_pct
from lab.solver import settle
from lab.understand import after, material_text, problem_before, side

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "ml"))

GOOD_WP = 5.0
NOTATION = re.compile(r"(?<![\w])(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8]|[a-h][1-8][a-h][1-8]|O-O(?:-O)?)"
                      r"(?:=[QRBN])?[+#]?(?![\w])")
SQ = re.compile(r"(?<![\w])([a-h][1-8])(?![\w])")
INSTR = re.compile(r"\b(put|place|move|moving|push|pushing|play|jump|bring|swing|advance|lift|retreat|step|take back|"
                   r"recapture with|check the|give check|giving check|start with|starts with|first move|begin with|"
                   r"you should|you must|go to|head for|aim for)\b", re.I)


def _wp(line) -> float:
    if line.mate is not None:
        return 100.0 if line.mate > 0 else 0.0
    return win_pct(line.cp)


def unit(b: chess.Board, sq: int) -> str:
    p = b.piece_at(sq)
    return f"the {C.NAME[p.piece_type]} on {chess.square_name(sq)}"


def check_multi(text: str, good_targets: set[int]) -> list[str]:
    bad = []
    for m in NOTATION.findall(text):
        if not re.fullmatch(r"[a-h][1-8]", m):
            bad.append(f"move notation '{m}'")
    names = {chess.square_name(q) for q in good_targets}
    for q in SQ.findall(text):
        if q in names:
            bad.append(f"destination square of a good move: {q}")
            break
    if INSTR.search(text):
        bad.append(f"instruction '{INSTR.search(text).group(0)}'")
    return bad


# ------------------------------------------------------------------------------------------------ components
def defensive_relations(b: chess.Board) -> list[str]:
    """Our units that are in trouble right now: attacked by something cheaper, or attacked and undefended, or pinned."""
    us, them = b.turn, not b.turn
    out = []
    for sq in chess.SquareSet(b.occupied_co[us]):
        pt = b.piece_type_at(sq)
        if pt == chess.KING:
            continue
        att = list(b.attackers(them, sq))
        if not att:
            continue
        cheaper = [a for a in att if C.VAL[b.piece_type_at(a)] < C.VAL[pt]]
        if cheaper:
            out.append(f"{unit(b, sq).capitalize()} is attacked by {unit(b, cheaper[0])}.")
        elif not b.is_attacked_by(us, sq):
            out.append(f"{unit(b, sq).capitalize()} is attacked and not defended.")
    for sq in chess.SquareSet(b.occupied_co[us]):
        if b.piece_type_at(sq) != chess.KING and b.is_pinned(us, sq):
            out.append(f"{unit(b, sq).capitalize()} is pinned to its king, so it defends only on paper.")
            break
    return out[:3]


def purpose(pool, b: chess.Board, mv: chess.Move, nodes: int) -> dict:
    """What a move threatens next (null-move test after it) and what it takes away (the opponent's best idea
    before vs. after). Returned as target squares/units, not as moves."""
    us, them = b.turn, not b.turn
    a = after(b, mv.uci())
    res = dict(threat=None, prevents=None, check=b.gives_check(mv), capture=b.is_capture(mv))
    if a.is_game_over() or a.is_check():
        return res
    # threat: if the opponent passed after mv, what would we win?
    nb = a.copy()
    nb.push(chess.Move.null())
    if not nb.is_check():
        r = pool.analyse([nb.fen()], nodes=nodes)[0].best
        if r:
            line = settle(pool, nb, r.pv[:6], nodes // 2)
            end = C.boards_along(nb, line)[-1]
            gain = C.balance(end, us) - C.balance(a, us)
            if end.is_checkmate() and end.turn == them:
                res["threat"] = "mate"
            elif gain >= 2:
                first = chess.Move.from_uci(line[0])
                tgt = first.to_square if nb.is_capture(first) else None
                res["threat"] = ("material", unit(nb, tgt) if tgt is not None and nb.piece_at(tgt) else None,
                                 material_text(a, end, them, would=True))
    # prevents: the opponent's best idea if we pass now, vs. after mv
    b0 = b.copy()
    if b.is_check():          # passing while in check is illegal (the engine crashes on it)
        return res
    b0.push(chess.Move.null())
    if not b0.is_check():
        p0 = pool.analyse([b0.fen()], nodes=nodes)[0].best
        p1 = pool.analyse([a.fen()], nodes=nodes)[0].best
        if p0 and p1 and p0.pv and p1.pv and p0.pv[0] != p1.pv[0]:
            m0 = chess.Move.from_uci(p0.pv[0])
            gain0 = (-_wp(p0)) if False else None  # noqa: F841 (kept simple: compare the targets)
            if b0.is_capture(m0) and b0.color_at(m0.to_square) == us:
                res["prevents"] = f"the threat against {unit(b0, m0.to_square)}"
            elif b0.gives_check(m0):
                res["prevents"] = "a dangerous check"
            elif b0.piece_at(m0.from_square):
                res["prevents"] = f"the opponent's idea with {unit(b0, m0.from_square)}"
    return res


def describe(pool, fen: str, nodes: int = 800_000, multipv: int = 6, net=None) -> dict:
    from chessml.hint import MECH, relations, why_not
    b = chess.Board(fen)
    us = b.turn
    me = side(us)
    top = pool.analyse([fen], nodes=nodes, multipv=multipv)[0].lines
    best = top[0]
    good = [ln for ln in top if _wp(best) - _wp(ln) <= GOOD_WP]
    good_moves = [chess.Move.from_uci(ln.pv[0]) for ln in good]
    good_targets = {m.to_square for m in good_moves}
    facts: dict = dict(n_good=len(good), good=[b.san(m) for m in good_moves], best=b.san(good_moves[0]))
    s = []
    # 1 standing + how many options
    from lab.bridge import standing
    st = standing(best.cp, best.mate)
    s.append(f"{me} {st}." + (" Several continuations are about equally good, so the plan matters more than one exact choice."
                               if len(good) >= 3 else " There is essentially one good way forward." if len(good) == 1 else ""))
    # 2 the problem
    prob = problem_before(pool, b, nodes)
    facts["problem"] = prob
    if prob and prob.get("kind") == "threat":
        if prob.get("mate"):
            s.append("The opponent threatens mate, so that comes first.")
        elif prob.get("target"):
            s.append(f"The {prob['target']} is attacked by the {prob['by']}; that has to be dealt with first.")
    elif prob and prob.get("kind") == "pressure":
        s.append("There is no direct threat, but the opponent has the initiative: doing nothing would cost a lot.")
    # 3 defensive relations
    dr = defensive_relations(b)
    facts["defensive"] = dr
    s += dr[:2]
    # 4 attacking relations along the best line (no solution known: use the engine's settled line)
    line = settle(pool, b, best.pv[:8], nodes // 2)
    ar = relations(b, line, good_targets)
    facts["attacking"] = ar
    s += ar[:3]
    # 5 idea network
    if net is not None:
        try:
            import torch
            from chessml.encode import encode_from_start
            from chessml.train import MOTIFS
            model, voc = net
            bd, mvv, n = encode_from_start(fen, line)
            with torch.no_grad():
                o = model(torch.from_numpy(bd[None].astype("int64")), torch.from_numpy(mvv[None].astype("int64")),
                          torch.tensor([n]))
            p = torch.sigmoid(o["themes"])[0].numpy()
            tops = sorted(((t, float(p[voc["themes"].index(t)])) for t in MOTIFS if t in voc["themes"]),
                          key=lambda t: -t[1])
            likely = [t for t, v in tops[:2] if v >= 0.6]
            facts["idea_net"] = tops[:3]
            if likely:
                s.append(f"The idea is most likely {likely[0]}: {MECH.get(likely[0], '')}.")
        except Exception:  # noqa: BLE001
            pass
    # 6 purposes of the good moves -> shared plan
    purps = [purpose(pool, b, m, nodes // 2) for m in good_moves[:4]]
    facts["purposes"] = purps
    threats = [p["threat"] for p in purps if p["threat"]]
    prevents = [p["prevents"] for p in purps if p["prevents"]]
    quiet = sum(1 for p in purps if not p["check"] and not p["capture"])
    if threats:
        t0 = threats[0]
        if t0 == "mate":
            s.append("The good continuations create a mating threat.")
        else:
            tgt = t0[1]
            s.append("The good continuations create a threat" + (f" against {tgt}" if tgt and not any(
                chess.square_name(q) in tgt for q in good_targets) else "") + ".")
    if prevents:
        common = max(set(prevents), key=prevents.count)
        if not any(chess.square_name(q) in common for q in good_targets):
            s.append(f"They also take away {common}.")
    if quiet >= 2 and len(good) >= 2:
        s.append("Most good continuations are quiet: improving and preparing, not forcing.")
    # 7 why the most natural non-good move fails
    natural = [m for m in b.legal_moves if (b.gives_check(m) or b.is_capture(m)) and m not in good_moves]
    if natural:
        nat = sorted(natural, key=lambda m: -(C.VAL.get(b.piece_type_at(m.to_square), 0) if b.piece_at(m.to_square) else 0))[0]
        conds = why_not(pool, b, b.san(nat), line)
        facts["why_not"] = dict(move=b.san(nat), conds=conds)
        if conds:
            s.append("The tempting forcing option fails: " + conds[0][0].lower() + conds[0][1:])
    seen, keep = set(), []
    for x in s:
        if x and x not in seen and not check_multi(x, good_targets):
            seen.add(x)
            keep.append(x)
    # the problem sentence already names an attacked unit: drop the defensive duplicate of it
    if prob and prob.get("target"):
        keep = [x for x in keep if not (x.startswith(f"The {prob['target']} is attacked by") and "dealt with" not in x)]
    text = " ".join(keep)
    return dict(facts=facts, text=text, violations=check_multi(text, good_targets),
                good_targets=sorted(chess.square_name(q) for q in good_targets))
