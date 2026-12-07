"""Step 3 seam: a finished Set's track in; per-Rep metrics out."""

import math

import numpy as np
import pytest

from weightroom_cam.depth import DepthCalibration
from weightroom_cam.report import analyse_track
from weightroom_cam.synth import SquatScript, session_motion

FPS = 30.0
MM_PER_PX = 3.0


def track_of(script, noise_px=0.2, seed=0):
    motion = session_motion([script])
    n = int(motion.duration * FPS)
    rng = np.random.default_rng(seed)
    xs = np.array([motion.position(i / FPS)[0] for i in range(n)]) + rng.normal(0, noise_px, n)
    hs = np.array([motion.position(i / FPS)[1] for i in range(n)]) + rng.normal(0, noise_px, n)
    return xs, hs, motion


def calibration_for(script):
    standing = script.rack_height_px + script.unrack_lift_px
    return DepthCalibration(standing, standing - script.descent_px)


@pytest.mark.parametrize("concentric_s", [0.6, 0.9, 1.5])
def test_concentric_velocity_and_acceleration_in_real_units(concentric_s):
    # Cosine-eased Concentric of D metres over T seconds:
    #   mean speed D/T, peak speed (pi/2)·D/T, peak acceleration (pi²/2)·D/T².
    script = SquatScript(rep_depths=[1.0, 1.0], concentric_s=concentric_s)
    xs, hs, _ = track_of(script)
    d = script.descent_px * MM_PER_PX / 1000
    t = script.concentric_s

    report = analyse_track(xs, hs, FPS, calibration_for(script), mm_per_px=MM_PER_PX)

    assert report.units == "m"
    assert len(report.reps) == 2
    for rep in report.reps:
        assert rep.concentric_s == pytest.approx(t, rel=0.1)
        assert rep.eccentric_s == pytest.approx(script.eccentric_s, rel=0.1)
        assert rep.mean_concentric_velocity == pytest.approx(d / t, rel=0.06)
        assert rep.peak_concentric_velocity == pytest.approx(math.pi / 2 * d / t, rel=0.05)
        # Acceleration is a second derivative of a 30 fps signal: smoothing
        # blunts fast peaks and smears the bottom turnaround into the
        # Concentric. 25% is what 30 fps honestly supports (docs/accuracy.md).
        assert rep.peak_concentric_acceleration == pytest.approx(math.pi**2 / 2 * d / t**2, rel=0.25)


def test_without_scale_speeds_are_in_pixels():
    script = SquatScript(rep_depths=[1.0])
    xs, hs, _ = track_of(script)

    report = analyse_track(xs, hs, FPS, calibration_for(script), mm_per_px=None)

    assert report.units == "px"
    assert report.reps[0].mean_concentric_velocity == pytest.approx(
        script.descent_px / script.concentric_s, rel=0.05
    )
    assert report.reps[0].peak_force_n is None


def test_time_at_depth_counts_time_at_or_beyond_the_depth_threshold():
    # Bottom pause of 1 s at 100%; the bar is beyond 95% for the pause plus the
    # last/first stretch of each phase: T·acos(1 - 2·0.05)/pi on either side.
    script = SquatScript(rep_depths=[1.0, 0.85], bottom_pause_s=1.0)
    xs, hs, _ = track_of(script)
    edge = math.acos(1 - 2 * 0.05) / math.pi
    expected = 1.0 + edge * (script.eccentric_s + script.concentric_s)

    report = analyse_track(xs, hs, FPS, calibration_for(script), threshold=0.95)

    deep, short = report.reps
    assert deep.reached_depth and deep.time_at_depth_s == pytest.approx(expected, abs=2 / FPS)
    assert not short.reached_depth and short.time_at_depth_s == 0.0
    assert short.max_fraction == pytest.approx(0.85, abs=0.01)


def test_peak_force_uses_bar_weight_and_gravity():
    script = SquatScript(rep_depths=[1.0])
    xs, hs, _ = track_of(script)

    report = analyse_track(xs, hs, FPS, calibration_for(script), mm_per_px=MM_PER_PX, weight_kg=100.0)

    rep = report.reps[0]
    assert rep.peak_force_n == pytest.approx(100.0 * (rep.peak_concentric_acceleration + 9.81))


def test_bar_path_of_each_rep_is_reported_relative_to_where_the_rep_started():
    script = SquatScript(rep_depths=[1.0, 1.0])
    xs, hs, _ = track_of(script, noise_px=0.0)

    report = analyse_track(xs, hs, FPS, calibration_for(script), mm_per_px=MM_PER_PX)

    for path in report.bar_paths:
        assert path[0] == pytest.approx((0.0, 0.0), abs=1e-6)
        lowest = min(y for _, y in path)
        assert lowest == pytest.approx(-script.descent_px * MM_PER_PX, rel=0.01)
