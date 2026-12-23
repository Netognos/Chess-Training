import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def stockfish_path():
    for c in (os.environ.get("STOCKFISH"), shutil.which("stockfish"), "/home/claude/engines/sf17/src/stockfish"):
        if c and os.path.exists(c):
            return c
    return None


@pytest.fixture(scope="session")
def pool():
    p = stockfish_path()
    if not p:
        pytest.skip("no Stockfish binary (set STOCKFISH)")
    from cu.engine import EnginePool
    ep = EnginePool(workers=2, path=p)
    yield ep
    ep.close()
