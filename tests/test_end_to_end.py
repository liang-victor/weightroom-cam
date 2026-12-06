"""Seam 4: generated video files in; Reps with Depth Fractions and verdicts out."""

import pytest

from weightroom_cam.pipeline import analyse_set, calibrate_from_video
from weightroom_cam.synth import SquatScript, squat_motion, write_video

FPS = 30.0


@pytest.fixture(scope="module")
def videos(tmp_path_factory):
    folder = tmp_path_factory.mktemp("videos")
    calibration = folder / "calibration.avi"
    working_set = folder / "set.avi"
    write_video(calibration, squat_motion(SquatScript(rep_depths=[1.0])))
    # Two good reps, then one cut high as the weight gets heavy, with the
    # marker briefly hidden (occluded) during the second rep.
    motion = squat_motion(SquatScript(rep_depths=[1.0, 0.97, 0.85]))
    second_rep = motion.reps[1]
    hidden = frozenset(range(int(second_rep.eccentric_end * FPS) - 3, int(second_rep.eccentric_end * FPS)))
    write_video(working_set, motion, dropout_frames=hidden)
    return calibration, working_set, motion


def test_a_set_is_split_into_reps_with_depth_fractions_and_verdicts(videos):
    calibration_video, set_video, motion = videos

    calibration = calibrate_from_video(calibration_video)
    result = analyse_set(set_video, calibration, threshold=0.95)

    assert result.rack_height == pytest.approx(motion.script.rack_height_px, abs=1.0)
    assert [r.depth.max_fraction for r in result.reps] == pytest.approx([1.0, 0.97, 0.85], abs=0.02)
    assert [r.depth.reached_depth for r in result.reps] == [True, True, False]
    for found, truth in zip(result.reps, motion.reps):
        assert found.rep.eccentric_start == pytest.approx(truth.eccentric_start * FPS, abs=3)
        assert found.rep.concentric_end == pytest.approx(truth.concentric_end * FPS, abs=3)
