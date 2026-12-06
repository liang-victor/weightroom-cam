"""Depth Calibration, Depth Fraction and depth verdicts.

Depth is judged from bar height, not body landmarks: see
docs/adr/0001-depth-from-bar-height.md.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from weightroom_cam.reps import Rep, fill_gaps

DEFAULT_DEPTH_THRESHOLD = 0.95


@dataclass(frozen=True)
class DepthCalibration:
    """Heights (pixels, upward) from the Session's Depth Calibration rep."""

    standing_height: float
    depth_line: float

    def fraction(self, height: float) -> float:
        """Depth Fraction of a bar height: 0 standing, 1 at the Depth Line."""
        return (self.standing_height - height) / (self.standing_height - self.depth_line)


@dataclass(frozen=True)
class RepDepth:
    max_fraction: float
    reached_depth: bool


def calibrate(heights: np.ndarray, rep: Rep) -> DepthCalibration:
    """Depth Calibration from an empty-bar rep taken to true depth."""
    h = fill_gaps(heights)
    return DepthCalibration(
        standing_height=float(h[rep.eccentric_start]),
        depth_line=float(h[rep.eccentric_start : rep.concentric_end + 1].min()),
    )


def assess_rep(
    heights: np.ndarray,
    rep: Rep,
    calibration: DepthCalibration,
    threshold: float = DEFAULT_DEPTH_THRESHOLD,
) -> RepDepth:
    """How deep a Rep went, and whether it reached the Depth Threshold."""
    lowest = float(fill_gaps(heights)[rep.eccentric_start : rep.concentric_end + 1].min())
    max_fraction = calibration.fraction(lowest)
    return RepDepth(max_fraction, reached_depth=max_fraction >= threshold - 1e-9)
