"""Seam 2: a track of Bar Marker heights in; Rack Height and Reps out."""

import numpy as np
import pytest

from weightroom_cam.reps import segment_set
from weightroom_cam.synth import SquatScript, squat_motion

FPS = 30.0
# Real (and generated) reps ease in and out of each phase, so a phase has no
# single exact first frame; 100 ms is plenty for timing phases.
FRAME_TOLERANCE = 3


def heights_of(script: SquatScript, noise_px: float = 0.3, seed: int = 0) -> tuple[np.ndarray, object]:
    motion = squat_motion(script)
    n = int(motion.duration * FPS)
    heights = np.array([motion.position(i / FPS)[1] for i in range(n)])
    heights += np.random.default_rng(seed).normal(0, noise_px, n)
    return heights, motion


def assert_rep_matches(found, truth):
    for phase in ("eccentric_start", "eccentric_end", "concentric_start", "concentric_end"):
        assert getattr(found, phase) == pytest.approx(getattr(truth, phase) * FPS, abs=FRAME_TOLERANCE), phase


def test_finds_each_rep_with_its_phase_boundaries_and_the_rack_height():
    heights, motion = heights_of(SquatScript(rep_depths=[1.0, 0.95, 1.05]))

    result = segment_set(heights, FPS)

    assert result.rack_height == pytest.approx(motion.script.rack_height_px, abs=1.0)
    assert len(result.reps) == 3
    for found, truth in zip(result.reps, motion.reps):
        assert_rep_matches(found, truth)


def test_a_pause_at_the_bottom_separates_the_end_of_the_eccentric_from_the_start_of_the_concentric():
    heights, motion = heights_of(SquatScript(rep_depths=[1.0, 1.0], bottom_pause_s=1.0))

    result = segment_set(heights, FPS)

    assert len(result.reps) == 2
    for found, truth in zip(result.reps, motion.reps):
        assert_rep_matches(found, truth)
        assert found.concentric_start - found.eccentric_end >= 0.8 * FPS


def test_frames_where_the_marker_was_lost_are_bridged():
    heights, motion = heights_of(SquatScript(rep_depths=[1.0, 1.0, 1.0]))
    rng = np.random.default_rng(3)
    heights[rng.choice(len(heights), size=len(heights) // 10, replace=False)] = np.nan
    heights[200:205] = np.nan  # a short occlusion mid-rep

    result = segment_set(heights, FPS)

    assert len(result.reps) == 3
    for found, truth in zip(result.reps, motion.reps):
        assert_rep_matches(found, truth)


def test_a_shallow_rep_still_counts_as_a_rep():
    heights, motion = heights_of(SquatScript(rep_depths=[1.0, 0.4, 1.0]))

    result = segment_set(heights, FPS)

    assert len(result.reps) == 3
    assert_rep_matches(result.reps[1], motion.reps[1])


def test_unracking_and_walking_out_without_squatting_is_not_a_rep():
    heights, _ = heights_of(SquatScript(rep_depths=[]))

    assert segment_set(heights, FPS).reps == []
