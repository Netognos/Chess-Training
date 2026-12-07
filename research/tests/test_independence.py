"""The solver must not see the ground truth: no import of the Lichess tagger or cu.groundtruth."""
import ast
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOLVER_SIDE = ["cu/solver.py", "cu/concepts.py", "cu/engine.py", "cu/understand.py"]
FORBIDDEN = {"cook", "model", "util", "cu.groundtruth", "groundtruth", "tagger"}


def imports(path):
    tree = ast.parse(open(path).read())
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            out.add((n.module or "") if n.level == 0 else (n.module or ""))
    return out


def test_solver_side_does_not_import_ground_truth():
    for rel in SOLVER_SIDE:
        p = os.path.join(HERE, rel)
        if not os.path.exists(p):
            continue
        bad = imports(p) & FORBIDDEN
        assert not bad, f"{rel} imports {bad}"


def test_solver_source_never_mentions_third_party():
    for rel in SOLVER_SIDE:
        p = os.path.join(HERE, rel)
        if os.path.exists(p):
            src = open(p).read()
            assert "third_party" not in src.split('"""', 2)[-1] or rel == "cu/solver.py" and src.count("third_party") == 1
