import chess
import pytest

from lab.knowledge import KnowledgeBase, moves_to_board


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase.load()


def test_schema_and_references(kb):
    assert kb.validate() == []


def test_counts(kb):
    cats = {c["category"] for c in kb.concepts.values()}
    assert {"tactic", "strategy", "endgame", "opening"} <= cats
    assert len(kb.concepts) >= 90
    assert len(kb.openings_tsv) > 3000
    assert len(kb.profiles) == 36


def test_relationship_chain(kb):
    chains = kb.chain("minority-attack")
    assert any(c[:3] == ["minority-attack", "isolated-pawn", "weak-square"] for c in chains)


def test_every_lichess_theme_mapping_points_to_a_tactic_or_mate(kb):
    for c in kb.concepts.values():
        if c.get("lichess_themes"):
            assert c["category"] in ("tactic",), c["id"]


def test_opening_names_by_transposition(kb):
    n = kb.opening_name(["d2d4", "d7d5", "c1f4", "g8f6", "g1f3"])
    assert n and "London" in n["name"]
    n2 = kb.opening_name(["e2e4", "c7c5"])
    assert n2["name"].startswith("Sicilian")


def test_structure_examples_have_the_structure(kb):
    from lab.concepts import structure
    b = moves_to_board(kb.concept("carlsbad")["examples"][0]["moves"])
    assert "carlsbad" in structure(b)["named"]
    b2 = moves_to_board(kb.concept("iqp-structure")["examples"][0]["moves"])
    assert any(n.startswith("iqp") for n in structure(b2)["named"])


def test_moves_to_board_rejects_illegal():
    with pytest.raises(ValueError):
        moves_to_board("1. e4 e5 2. Ke3")


def test_detector_names_exist(kb):
    """Every concept's `detector` is null or an existing function (audit: 16 dangling names)."""
    import lab.concepts as C
    for c in kb.concepts.values():
        d = c.get("detector")
        if d:
            assert hasattr(C, d) or hasattr(C, "det_" + d), f"{c['id']}: detector {d} does not exist"


def test_no_project_game_references(kb):
    """The knowledge base holds established knowledge only, no references to the project's own games."""
    for c in kb.concepts.values():
        txt = " ".join(str(v) for v in c.values())
        assert "reference game" not in txt and "Kg2!!" not in txt and "Rxc6" not in txt, c["id"]
