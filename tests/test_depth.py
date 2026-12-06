"""Seam 3: Depth Calibration in; Depth Fraction and depth verdicts out."""

import numpy as np
import pytest

from weightroom_cam.depth import DepthCalibration, assess_rep, calibrate
from weightroom_cam.reps import Rep

# A calibration rep standing at 600 px with its Depth Line at 400 px.
CALIBRATION = DepthCalibration(standing_height=600.0, depth_line=400.0)


def rep_track(bottom_height: float) -> tuple[np.ndarray, Rep]:
    """Stand at 600, go down to `bottom_height` at frame 5, back up by frame 10."""
    down = np.linspace(600, bottom_height, 6)
    heights = np.concatenate([[600, 600], down, down[::-1], [600, 600]])
    return heights, Rep(eccentric_start=2, eccentric_end=7, concentric_start=8, concentric_end=13, bottom=7)


@pytest.mark.parametrize(
    ("height", "fraction"),
    [(600, 0.0), (500, 0.5), (400, 1.0), (380, 1.1), (610, -0.05)],
)
def test_depth_fraction_is_the_share_of_the_calibration_descent(height, fraction):
    assert CALIBRATION.fraction(height) == pytest.approx(fraction)


def test_calibration_takes_standing_height_and_depth_line_from_the_calibration_rep():
    heights, rep = rep_track(bottom_height=400)

    assert calibrate(heights, rep) == DepthCalibration(standing_height=600.0, depth_line=400.0)


def test_a_rep_reaching_the_depth_threshold_counts_as_deep():
    heights, rep = rep_track(bottom_height=410)

    verdict = assess_rep(heights, rep, CALIBRATION, threshold=0.95)

    assert verdict.max_fraction == pytest.approx(0.95)
    assert verdict.reached_depth


def test_a_rep_turning_around_above_the_depth_threshold_is_a_short_rep():
    heights, rep = rep_track(bottom_height=420)

    verdict = assess_rep(heights, rep, CALIBRATION, threshold=0.95)

    assert verdict.max_fraction == pytest.approx(0.90)
    assert not verdict.reached_depth
