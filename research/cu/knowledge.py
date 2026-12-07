"""Load, validate and query the chess knowledge base in knowledge/.

    kb = KnowledgeBase.load()
    kb.concept("pin"), kb.by_theme("fork"), kb.chain("minority-attack")  # follows leads_to edges
"""
from __future__ import annotations

import csv
import io
import json
import os
from dataclasses import dataclass

import chess
import chess.pgn
import yaml

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "knowledge"))
CONCEPT_FILES = ["tactics.yaml", "strategy.yaml", "endgames.yaml", "openings.yaml"]


def moves_to_board(moves: str) -> chess.Board:
    """'1. e4 e5 2. Nf3' -> Board after those moves (raises on an illegal move)."""
    g = chess.pgn.read_game(io.StringIO(moves))
    if g is None or g.errors:
        raise ValueError(f"bad move sequence: {moves!r} {g.errors if g else ''}")
    b = g.board()
    for m in g.mainline_moves():
        b.push(m)
    if not list(g.mainline_moves()):
        raise ValueError(f"no moves parsed: {moves!r}")
    return b


@dataclass
class KnowledgeBase:
    concepts: dict
    openings_tsv: list
    profiles: list

    @staticmethod
    def load(root: str = ROOT) -> "KnowledgeBase":
        concepts = {}
        for f in CONCEPT_FILES:
            for c in yaml.safe_load(open(os.path.join(root, "concepts", f))) or []:
                if c["id"] in concepts:
                    raise ValueError(f"duplicate concept id {c['id']}")
                c["_file"] = f
                concepts[c["id"]] = c
        rows = list(csv.DictReader(open(os.path.join(root, "openings", "lichess_openings.tsv")), delimiter="\t"))
        profiles = yaml.safe_load(open(os.path.join(root, "openings", "profiles.yaml")))
        return KnowledgeBase(concepts, rows, profiles)

    # ------------------------------------------------------------------ queries
    def concept(self, cid: str) -> dict:
        return self.concepts[cid]

    def by_theme(self, theme: str) -> list[dict]:
        return [c for c in self.concepts.values() if theme in (c.get("lichess_themes") or [])]

    def by_detector(self, det: str) -> list[dict]:
        return [c for c in self.concepts.values() if c.get("detector") == det]

    def chain(self, cid: str, depth: int = 4) -> list[list[str]]:
        """All leads_to paths starting at cid (up to depth), e.g. minority-attack -> isolated-pawn -> weak-square."""
        out = []

        def walk(path):
            nxt = [n for n in self.concepts.get(path[-1], {}).get("leads_to", []) if n in self.concepts]
            if not nxt or len(path) > depth:
                out.append(path)
                return
            for n in nxt:
                if n not in path:
                    walk(path + [n])
        walk([cid])
        return out

    _pos_index: dict | None = None

    def _index(self) -> dict:
        """position key (FEN without counters) -> (eco, name): transpositions find the same name."""
        if self._pos_index is None:
            idx = {}
            for r in self.openings_tsv:
                try:
                    b = moves_to_board(r["pgn"])
                except ValueError:
                    continue
                k = " ".join(b.fen().split(" ")[:4])
                if k not in idx or len(r["pgn"]) < len(idx[k][2]):
                    idx[k] = (r["eco"], r["name"], r["pgn"])
            self._pos_index = idx
        return self._pos_index

    def book_index(self) -> dict:
        """position keys of all named-line positions, plus ("moves", key) -> next book moves (SAN), like book.js."""
        idx: dict = {}
        for r in self.openings_tsv:
            try:
                g = moves_to_board(r["pgn"])
            except ValueError:
                continue
            b = chess.Board()
            for m in g.move_stack:
                k = " ".join(b.fen().split(" ")[:4])
                san = b.san(m)
                lst = idx.setdefault(("moves", k), [])
                if san not in lst:
                    lst.append(san)
                b.push(m)
                idx[" ".join(b.fen().split(" ")[:4])] = True
        return idx

    def opening_name(self, board_or_moves) -> dict | None:
        """Name of the last named position the game passed through (like the app's book.js)."""
        ucis = [m.uci() for m in board_or_moves.move_stack] if isinstance(board_or_moves, chess.Board) else board_or_moves
        idx = self._index()
        b = chess.Board()
        found = None
        for i, u in enumerate(ucis):
            b.push(chess.Move.from_uci(u))
            k = " ".join(b.fen().split(" ")[:4])
            if k in idx:
                found = dict(eco=idx[k][0], name=idx[k][1], ply=i + 1)
        return found

    # ------------------------------------------------------------------ validation
    def validate(self) -> list[str]:
        """Schema + referential checks. Returns a list of problems (empty = OK)."""
        import jsonschema
        schema = json.load(open(os.path.join(ROOT, "schema.json")))
        errs = []
        for cid, c in self.concepts.items():
            body = {k: v for k, v in c.items() if not k.startswith("_")}
            try:
                jsonschema.validate(body, schema)
            except jsonschema.ValidationError as e:
                errs.append(f"{cid}: schema: {e.message}")
            for ref in (c.get("related") or []) + (c.get("leads_to") or []):
                if ref not in self.concepts and ref not in ("winning-material", "draw", "plan", "double-attack"):
                    errs.append(f"{cid}: unknown reference {ref}")
            for ex in c.get("examples") or []:
                try:
                    b = chess.Board(ex["fen"]) if "fen" in ex else moves_to_board(ex["moves"])
                    if not b.is_valid():
                        errs.append(f"{cid}: invalid position {ex}")
                except Exception as e:  # noqa: BLE001
                    errs.append(f"{cid}: example error {e}")
        return errs
