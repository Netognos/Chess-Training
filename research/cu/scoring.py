"""Score conversions shared with the app (engine.js / analysis.js), so both classify moves the same way.

All centipawn values here are from the point of view named in the function; mate scores are mapped
to +-MATE_CP minus the distance, exactly like `lineToCp` in engine.js.
"""
from __future__ import annotations

import math

MATE_CP = 10_000


def score_to_cp(cp: int | None, mate: int | None) -> int:
    """Engine score (side to move) -> a single number. Mate in n -> 10000 - n, mated in n -> -10000 + n."""
    if mate is not None:
        if mate == 0:
            return -MATE_CP
        return MATE_CP - mate if mate > 0 else -MATE_CP - mate
    return int(cp or 0)


def win_pct(cp: float) -> float:
    """Lichess winning chances in percent (same constant as lila and engine.js)."""
    c = max(-1000.0, min(1000.0, cp))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * c)) - 1)


def move_accuracy(wp_before: float, wp_after: float) -> float:
    """Lichess per-move accuracy from the mover's win% before and after the move."""
    d = max(0.0, wp_before - wp_after)
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * d) - 3.1669))


def classify(drop_wp: float) -> str | None:
    """Same thresholds as analysis.js classify(): win% drop of the mover."""
    if drop_wp >= 15:
        return "blunder"
    if drop_wp >= 10:
        return "mistake"
    if drop_wp >= 5:
        return "inaccuracy"
    return None


def harmonic_mean(xs: list[float]) -> float | None:
    xs = [max(x, 1e-3) for x in xs]
    return len(xs) / sum(1 / x for x in xs) if xs else None
