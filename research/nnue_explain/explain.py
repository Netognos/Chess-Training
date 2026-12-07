"""Explanation layer (WP8).

The LLM never sees raw activations. It receives an *evidence packet*: a small,
structured JSON with verdict tags, the strongest concept changes and an
evidence level for each statement. The system prompt forbids claims that are
not in the packet.

Evidence levels
  measured     - computed directly from the board (features) or the engine
                 (evals, PV, material). Facts about the position.
  reference    - classical SF 15.1 evaluation terms. Reliable but a model.
  verified / probable / weak - network concepts, from the concept registry.
  unidentified - a network signal without an accepted interpretation.
"""
from __future__ import annotations

import json

import chess

LABELS = {
    "feat:material": "material balance",
    "feat:mobility_total": "piece mobility",
    "feat:mobility_knight": "knight mobility", "feat:mobility_bishop": "bishop mobility",
    "feat:mobility_rook": "rook mobility", "feat:mobility_queen": "queen mobility",
    "feat:king_zone_attack_weight": "pressure on our king zone",
    "feat:king_zone_attackers": "attackers near our king",
    "feat:king_pawn_shield": "pawn shield in front of the king",
    "feat:king_exposure": "king exposure (open lines towards the king)",
    "feat:king_open_files": "open files next to the king",
    "feat:isolated_pawns": "isolated pawns", "feat:doubled_pawns": "doubled pawns",
    "feat:backward_pawns": "backward pawns", "feat:pawn_islands": "pawn islands",
    "feat:passed_pawns": "passed pawns", "feat:passed_pawn_advancement": "advanced passed pawns",
    "feat:space": "space", "feat:center_control": "central control",
    "feat:control_enemy_half": "control of the opponent's half",
    "feat:squares_controlled": "squares controlled",
    "feat:enemy_holes": "weak squares (holes) in the opponent's camp",
    "feat:outposts_occupied": "pieces on outposts", "feat:holes_controlled": "control of weak squares",
    "feat:rook_open_file": "rooks on open files", "feat:rook_semi_open_file": "rooks on half-open files",
    "feat:rook_seventh": "rooks on the 7th rank", "feat:bishop_pair": "bishop pair",
    "feat:hanging_pieces": "undefended attacked pieces",
    "feat:threatened_by_lower": "pieces attacked by cheaper pieces",
    "feat:defence_edges": "pieces defending each other", "feat:defended_share": "share of defended pieces",
}
# features where a HIGHER 'us - them' value is BAD for us
NEGATIVE = {"feat:king_zone_attack_weight", "feat:king_zone_attackers", "feat:king_exposure",
            "feat:king_open_files", "feat:isolated_pawns", "feat:doubled_pawns", "feat:backward_pawns",
            "feat:pawn_islands", "feat:hanging_pieces", "feat:threatened_by_lower", "feat:enemy_holes"}


def evidence_level(concept: str, registry: dict[str, str] | None = None) -> str:
    if concept.startswith("feat:"):
        return "measured"
    if concept.startswith("cls:"):
        return "reference"
    return (registry or {}).get(concept[3:], "unidentified")


def label(concept: str) -> str:
    if concept in LABELS:
        return LABELS[concept]
    return concept.split(":", 1)[1].replace("_", " ")


def evidence_packet(result: dict, registry: dict[str, str] | None = None, top_n: int = 3) -> dict:
    """Compress a VariationAnalyzer result into what the LLM may talk about."""
    board = chess.Board(result["fen"])
    side = "White" if board.turn else "Black"
    cands = []
    for v, line in zip(result["verdicts"], result["candidates"]):
        pv_san = chess.Board(result["fen"]).variation_san(
            [chess.Move.from_uci(s.move_played) for s in line.snapshots[1:]]) if len(line.snapshots) > 1 else ""
        changes = []
        for c in v["key_changes"]:
            good = (c["end"] > 0) != (c["concept"] in NEGATIVE)
            changes.append(dict(concept=label(c["concept"]),
                                direction="increases" if c["end"] > 0 else "decreases",
                                good_for_us=good,
                                after_move=round(c["after_move"], 2), end_of_line=round(c["end"], 2),
                                sustained=c["sustained"], evidence=evidence_level(c["concept"], registry)))
        prevents = [dict(concept=label(p["concept"]), threat_delta=round(p["threat_delta"], 2),
                         evidence=evidence_level(p["concept"], registry)) for p in v["prevents"]]
        cands.append(dict(rank=v["rank"], move=v["san"], eval_cp=v["score_cp"], line=pv_san,
                          primary_reason=v["primary"], tags=v["tags"], evidence=v["evidence"],
                          changes=changes[:6], prevents=prevents))
    threat = None
    if result.get("threat") and len(result["threat"].snapshots) > 1:
        t = result["threat"]
        nb = chess.Board(result["fen"])
        nb.push(chess.Move.null())
        threat = dict(line_if_we_pass=nb.variation_san(
            [chess.Move.from_uci(s.move_played) for s in t.snapshots[1:]]), eval_cp_if_we_pass=t.score_cp)
    return dict(fen=result["fen"], side_to_move=side, candidates=cands, opponent_threat=threat,
                engine_verified_reasons=result.get("causal"),
                notes="eval_cp is from the side-to-move perspective; changes are 'us minus them'.")


SYSTEM_PROMPT = """You are a chess coach explaining an engine recommendation.
You receive an EVIDENCE PACKET (JSON). Rules:
0. The ONLY causal reasons you may give are in 'engine_verified_reasons': the engine removed
   each piece and re-searched, so 'move relies on it' / 'it stands in the move's way' with
   effect_cp are tested facts. Describe those pieces with their 'facts'. Use 'next_best_square'
   to say why the piece goes to this square. Everything under 'candidates.changes' is
   background description, never a cause ("because ..."). If 'practically_equal' is true,
   say the top moves are about equal and do not invent a reason for preferring one.
   If the best move is at least 100 cp better than every alternative, it is an ONLY MOVE:
   lead with necessity ("played so as not to lose ..."), explain how the alternatives are
   refuted, and do not present positional side effects as the reason.
1. Only state things that are in the packet. Never invent plans, squares or ideas.
2. Respect evidence levels:
   - 'measured' and 'reference' -> state as fact.
   - 'verified' -> state as fact ("the engine's evaluation reflects ...").
   - 'probable' -> hedge ("this likely reflects ...").
   - 'weak' / 'unidentified' -> mention only as "an unexplained factor", or skip.
3. Lead with 'primary_reason'. Use the tags: 'tactical' / 'wins_material' / 'mating_attack' -> explain via the concrete
   line, not positional talk. 'sacrifice' -> name what is given and what is gained.
   'prevents_threat' -> start with the opponent's threat (line_if_we_pass).
   'positional' -> explain via the sustained concept changes.
   Each change has 'direction' and 'good_for_us' - never reverse them.
4. Explain why the best move beats the 2nd candidate using their differences.
5. Use SAN moves from the packet. 4-8 sentences, plain language for a club player.
"""


def llm_messages(packet: dict) -> list[dict]:
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "EVIDENCE PACKET:\n" + json.dumps(packet, indent=1)}]


def template_explanation(packet: dict) -> str:
    """Deterministic fallback (no LLM) - also useful to test the packet."""
    c = packet["candidates"][0]
    cr = packet.get("engine_verified_reasons")
    gap = c["eval_cp"] - packet["candidates"][1]["eval_cp"] if len(packet["candidates"]) > 1 else 0
    necessity = gap >= 100
    out = [("ONLY MOVE - played out of necessity: every alternative is at least "
            f"{gap} cp worse. " if necessity else "") + f"Best move: {c['move']} (eval {c['eval_cp']:+d} cp for {packet['side_to_move']}). Line: {c['line']}."]
    if c["primary_reason"] == "mating_attack":
        out.append("It is a forced mate; no positional explanation is needed.")
        return " ".join(out)
    if cr and cr.get("practically_equal"):
        if cr["advantage_cp"] < 0:
            out.append(f"At the verification depth {cr['best']} and {cr['alternative']} swap places "
                       f"({cr['advantage_cp']} cp): the engine has no stable preference, so no reason is given.")
        else:
            out.append(f"{cr['best']} and {cr['alternative']} are practically equal ({cr['advantage_cp']} cp): "
                       "the engine has no clear preference, so there is no single reason to explain.")
    elif cr and c["primary_reason"] not in ("mating_attack",):
        out.append(f"It is {cr['advantage_cp']} cp better than {cr['alternative']}.")
        nb = cr["moved_piece"]["next_best_square"]
        if nb:
            out.append(f"The {cr['moved_piece']['piece']} belongs on {cr['moved_piece']['to_sq']}: "
                       f"the best other square ({nb['move']}) is {nb['deficit_cp']} cp worse.")
        for kp in cr["key_pieces"][:2]:   # lower-ranked pieces are unstable across depths
            facts = (" (" + ", ".join(kp["facts"]) + ")") if kp["facts"] else ""
            who = "our" if kp["side"] == "ours" else "the opponent's"
            out.append(f"Engine check: {kp['relation']} - {who} {kp['piece']} on {kp['square']}{facts}; "
                       f"without it the edge changes by {abs(kp['effect_cp'])} cp.")
        if not cr["key_pieces"]:
            out.append("No single other piece carries the idea (no removal changed the edge by "
                       f"{cr['threshold_cp']}+ cp): the advantage comes from the move as a whole.")
    if c["primary_reason"] == "wins_material":
        out.append("It wins material by force.")
    if "prevents_threat" in c["tags"] and packet["opponent_threat"]:
        t = packet["opponent_threat"]
        out.append(f"If we did nothing, the opponent would play {t['line_if_we_pass']} "
                   f"(eval would be {t['eval_cp_if_we_pass']:+d}); {c['move']} stops this.")
    if "sacrifice" in c["tags"]:
        out.append("It gives up material for a lasting advantage.")
    if "tactical" in c["tags"] or "wins_material" in c["tags"]:
        out.append("The point is concrete: the evaluation depends on the forcing line, not on the static picture.")
    sus = [x for x in c["changes"] if x["sustained"]][:3]
    if sus and not necessity:   # side effects are not the reason for a forced move
        out.append("Background (descriptive, not causal): " + "; ".join(
            f"{x['direction']} {x['concept']} ({'good' if x['good_for_us'] else 'bad'} for us, {x['evidence']})"
            for x in sus) + ".")
    if len(packet["candidates"]) > 1:
        c2 = packet["candidates"][1]
        out.append(f"Alternative {c2['move']} scores {c2['eval_cp']:+d} cp.")
    return " ".join(out)
