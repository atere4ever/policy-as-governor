"""Shared helper for domains whose world is divided into square quadrants."""
import math


def quadrant_bounds(cfg: dict):
    """(lo, hi) for a quadrant coordinate, from the scenario's grid block.

    Returns (None, None) when the config carries no grid (unit tests, benchmarks),
    so the lever is then unbounded. quadrant_size defaults to 5, as in
    environment/grid.py.
    """
    g = (cfg or {}).get("grid")
    if not g or "width" not in g or "height" not in g:
        return None, None
    q = g.get("quadrant_size", 5)
    n = max(math.ceil(g["width"] / q), math.ceil(g["height"] / q))
    return 0, n - 1
