"""Public Health domain: SIR epidemic on a grid. Two levers.

resource_multiplier is not declared here: Public Health never used it (it was a
reserved field in v1), and an undeclared lever is refused rather than ignored.
"""
from policy.policy_layer import LeverSpec
from domains._quadrants import quadrant_bounds


def levers(cfg: dict):
    lo, hi = quadrant_bounds(cfg)
    return [
        LeverSpec("closed_quadrants", "cells", (), lo=lo, hi=hi,
                  doc="Quadrants closed to movement (a set of (x, y) quadrant coordinates)"),
        LeverSpec("campaign_intensity", "float", 0.0, lo=0.0, hi=1.0,
                  doc="Strength of a behavioural information campaign"),
    ]
