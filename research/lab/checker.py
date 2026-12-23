"""Grounding checker for LLM notes written on top of cu.bridge facts.

Rules (docs/llm/grounding.md, now implemented):
  R1 every sentence cites at least one fact: [F3] or [F3, F5]
  R2 every cited fact id exists
  R3 every move written in the sentence (SAN) occurs in the cited facts (moves or lines)
  R4 every square written in the sentence occurs in the cited facts (squares, lines or text)
  R5 every motif word (fork, pin, skewer, ...) occurs in the cited facts' text or tags
  R6 no numbers outside move notation (no centipawns, no point values, no "+2.3")
  R8 strategic words (file, outpost, initiative, space, ...) must occur in the cited facts
  R7 strong words need support: "mate" needs a fact mentioning mate; "winning"/"wins"/"lost"/"losing" need a fact with
     that standing or a material outcome
Returns a list of violations; an empty list means the note passes.
"""
from __future__ import annotations

import re

SAN_RE = re.compile(r"(?<![\w.])(?:\d+\.(?:\.\.)?\s*)?(?:\.\.\.)?((?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8](?:=[QRBN])?"
                    r"|[a-h][1-8](?:=[QRBN])?|O-O-O|O-O)[+#]?)(?![\w])")
SQ_RE = re.compile(r"(?<![\w])([a-h][1-8])(?![\w])")
CITE_RE = re.compile(r"\[(F\d+(?:\s*,\s*F\d+)*)\]")
MOTIFS = ["fork", "pin", "skewer", "deflection", "decoy", "attraction", "discovered attack", "double attack",
          "overload", "interference", "clearance", "zwischenzug", "intermezzo", "x-ray", "trapped", "boxed in",
          "back rank", "sacrifice", "promotion", "zugzwang", "stalemate"]
MOTIF_ALIASES = {"double attack": ["double-attack", "attacks", "fork"], "trapped": ["boxed-in", "trapped", "no safe"],
                 "boxed in": ["boxed-in", "boxed in", "no safe"], "pin": ["pin"], "promotion": ["promot", "queen"],
                 "sacrifice": ["sacrific", "gives"]}
STRATEGIC = ["file", "diagonal", "outpost", "weak square", "space", "initiative", "pawn break", "open line",
             "king attack", "attack on the king", "weakness", "zugzwang", "opposition", "fortress"]
STRONG = {"mate": ["mate"], "checkmate": ["mate"], "winning": ["winning", "has a forced mate", "loses", "gives"],
          "wins": ["winning", "loses", "gives", "has a forced mate"], "lost": ["losing", "gets mated", "loses"],
          "losing": ["losing", "gets mated", "loses"]}


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text.strip())
    # split after . ! ? followed by space + capital, but not inside move numbers like "42." or "..."
    parts = re.split(r"(?<=[.!?])(?<!\d\.)(?<!\.\.\.)\s+(?=[A-Z(\"])", text)
    return [p for p in parts if p.strip()]


def _norm(san: str) -> str:
    return san.replace("+", "").replace("#", "")


def check(note: str, facts: list[dict]) -> list[dict]:
    by_id = {f["id"]: f for f in facts if f.get("id")}
    out = []
    for s in _sentences(note):
        cites = [c.strip() for grp in CITE_RE.findall(s) for c in grp.split(",")]
        body = CITE_RE.sub("", s)
        if not cites:
            out.append(dict(rule="R1", sentence=s, detail="no citation"))
            continue
        missing = [c for c in cites if c not in by_id]
        if missing:
            out.append(dict(rule="R2", sentence=s, detail=f"unknown fact {missing}"))
            continue
        cf = [by_id[c] for c in cites]
        moves = {_norm(m) for f in cf for m in f.get("moves", [])}
        for f in cf:
            for ln in f.get("lines", []):
                moves |= {_norm(m) for m in SAN_RE.findall(ln)}
            moves |= {_norm(m) for m in SAN_RE.findall(f.get("text", ""))}
        blob = " ".join(f.get("text", "") + " " + " ".join(f.get("lines", [])) + " " + " ".join(f.get("tags", []))
                        for f in cf).lower()
        squares = {q for f in cf for q in f.get("squares", [])} | set(SQ_RE.findall(blob))
        for m in SAN_RE.findall(body):
            if _norm(m) not in moves and not re.fullmatch(r"[a-h][1-8]", m):
                out.append(dict(rule="R3", sentence=s, detail=f"move {m} not in cited facts"))
        for q in SQ_RE.findall(body):
            if q not in squares and _norm(q) not in moves:
                out.append(dict(rule="R4", sentence=s, detail=f"square {q} not in cited facts"))
        low = body.lower()
        for w in MOTIFS:
            if re.search(r"\b" + re.escape(w), low):
                keys = MOTIF_ALIASES.get(w, [w])
                if not any(k in blob for k in keys):
                    out.append(dict(rule="R5", sentence=s, detail=f"motif '{w}' not in cited facts"))
        if re.search(r"(?<![\w])[+-]?\d+\.\d|(?<![\w])[+-]\d|\bpoints?\b|\bcentipawns?\b", body.lower()):   # decimals or signed numbers: an evaluation
            out.append(dict(rule="R6", sentence=s, detail="numeric evaluation"))
            continue
        nums = re.sub(r"\d+\.(\.\.)?", " ", body)            # move numbers
        nums = SAN_RE.sub(" ", nums)
        nums = SQ_RE.sub(" ", nums)
        if re.search(r"[+-]?\d+(\.\d+)?\s*(cp|centipawn|point|pawns? (up|down|ahead)|%)|[+-]\d", nums.lower()):
            out.append(dict(rule="R6", sentence=s, detail="numeric evaluation"))
        for w in STRATEGIC:
            if re.search(r"\b" + re.escape(w), low) and w not in blob:
                out.append(dict(rule="R8", sentence=s, detail=f"strategic claim '{w}' not in cited facts"))
        for w, keys in STRONG.items():
            if re.search(r"\b" + w + r"\b", low) and not any(k in blob for k in keys):
                out.append(dict(rule="R7", sentence=s, detail=f"'{w}' not supported by cited facts"))
    return out
