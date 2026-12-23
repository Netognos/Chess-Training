"""Generate docs/chess-knowledge/<category>/README.md from the knowledge base (readable catalogue)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from lab.knowledge import KnowledgeBase  # noqa: E402

DOCS = os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "chess-knowledge")
GROUPS = {"tactics": ["tactic"], "strategy": ["strategy", "calculation"], "endgames": ["endgame"], "openings": ["opening"]}


def main():
    kb = KnowledgeBase.load()
    build = os.path.join(os.path.dirname(__file__), "..", "..", "..", "knowledge", "build", "concepts.json")
    ver = {c["id"]: c for c in json.load(open(build))} if os.path.exists(build) else {}
    for folder, cats in GROUPS.items():
        cs = [c for c in kb.concepts.values() if c["category"] in cats]
        L = [f"# {folder.capitalize()} ({len(cs)} concepts)", "",
             "Generated from `knowledge/concepts/*.yaml` by `research/lab/scripts/gen_knowledge_docs.py`. Edit the YAML, not this file.", ""]
        for c in cs:
            L += [f"## {c['name']} (`{c['id']}`)", "", f"**Definition.** {c['definition']}", "", c["explanation"], ""]
            if c.get("preconditions"):
                L.append("**Preconditions:** " + "; ".join(c["preconditions"]))
            if c.get("identify"):
                L.append(f"**How it is identified:** {c['identify']}" + (f" (detector `{c['detector']}`)" if c.get("detector") else ""))
            if c.get("decision"):
                L.append(f"**Decision-making:** {c['decision']}")
            if c.get("misconceptions"):
                L.append("**Misconceptions:** " + " ".join(c["misconceptions"]))
            for k in ("plans", "breaks", "tactics", "mistakes", "middlegame", "endgame"):
                if c.get(k):
                    L.append(f"**{k.capitalize()}:** " + "; ".join(map(str, c[k])))
            rel = (c.get("related") or []) + [f"→ {x}" for x in (c.get("leads_to") or [])]
            if rel:
                L.append("**Related:** " + ", ".join(rel))
            exs = (ver.get(c["id"], {}).get("examples") or c.get("examples") or [])
            for ex in exs:
                v = ex.get("verification", {})
                L.append(f"- Example `{ex.get('fen_resolved') or ex.get('fen') or ex.get('moves')}`"
                         + (f" — claim: {ex['claim']} ({v.get('method', 'unchecked')}{', OK' if v.get('ok') else ''})" if ex.get("claim") else "")
                         + (f" — {ex['note']}" if ex.get("note") else ""))
            for p in ver.get(c["id"], {}).get("puzzle_examples") or []:
                L.append(f"- Puzzle [{p['id']}](https://lichess.org/training/{p['id']}) (rating {p['rating']}): `{p['fen']}`")
            if c.get("sources"):
                L.append("**Sources:** " + "; ".join(f"{s.get('author', '')} {s.get('title', '')} ({s.get('year', '')}, {s.get('status', '')})" for s in c["sources"]))
            L.append("")
        os.makedirs(os.path.join(DOCS, folder), exist_ok=True)
        open(os.path.join(DOCS, folder, "README.md"), "w").write("\n".join(L))
    open(os.path.join(DOCS, "README.md"), "w").write(
        "# Chess knowledge\n\nCatalogue of the knowledge base (`knowledge/`): "
        + ", ".join(f"[{f}]({f}/README.md)" for f in GROUPS)
        + ".\n\nSee `knowledge/README.md` for the rules (own words, verified positions) and `knowledge/SOURCES.md` for licences.\n"
        + "\nRelations: every concept lists `related` concepts and `leads_to` concepts, e.g. "
        + " → ".join(kb.chain("minority-attack")[0]) + ".\n")
    print("ok")


if __name__ == "__main__":
    main()
