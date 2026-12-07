"""Step 3 seam: a generated Session video in; analysed, saved Sets out."""

import cv2
import pytest

from weightroom_cam.audio import RecordingSink
from weightroom_cam.session import CalibrationProposed, Session, SetAnalysed, run_session
from weightroom_cam.synth import SquatScript, session_motion, write_video
from weightroom_cam.tracking import ColourTracker
from weightroom_cam.training_log import TrainingLog
from weightroom_cam.video import read_frames

FPS = 30.0
PLATE_RADIUS_PX = 68.0  # a 450 mm plate at ~3.3 mm/px


@pytest.fixture(scope="module")
def loaded_session_video(tmp_path_factory):
    path = tmp_path_factory.mktemp("analysis") / "session.avi"
    working = SquatScript(rep_depths=[1.0, 0.97, 0.85])
    motion = session_motion([SquatScript(rep_depths=[1.0]), working])
    write_video(path, motion, plate_radius=PLATE_RADIUS_PX)
    return path, motion, working


def test_each_working_set_is_analysed_in_real_units_and_saved_with_its_clip(loaded_session_video, tmp_path):
    path, motion, working = loaded_session_video
    log = TrainingLog(tmp_path / "training.sqlite")
    session = Session(FPS, RecordingSink(), threshold=0.95, log=log, clips_dir=tmp_path / "clips")
    analysed = []

    def on_event(event):
        if isinstance(event, CalibrationProposed):
            session.confirm_calibration()
            session.command("w 100")
        elif isinstance(event, SetAnalysed):
            analysed.append(event)

    run_session(read_frames(path), session, ColourTracker(), on_event=on_event)

    (result,) = analysed
    report = result.report
    expected_scale = 450.0 / (2 * PLATE_RADIUS_PX)
    assert report.mm_per_px == pytest.approx(expected_scale, rel=0.02)
    assert report.units == "m" and report.weight_kg == 100.0
    assert [r.reached_depth for r in report.reps] == [True, True, False]
    drop_m = working.descent_px * expected_scale / 1000
    assert report.reps[0].mean_concentric_velocity == pytest.approx(drop_m / working.concentric_s, rel=0.08)
    assert report.reps[0].peak_force_n > 100 * 9.81

    # The Set's clip covers the Set (from just before the unrack to the rerack).
    clip = cv2.VideoCapture(str(result.clip))
    frames = int(clip.get(cv2.CAP_PROP_FRAME_COUNT))
    clip.release()
    set_start, set_end = motion.sets[1]
    assert frames >= (set_end - set_start) * FPS

    # ...and it's in the Training Log.
    (logged_session,) = log.sessions()
    (logged_set,) = log.sets(logged_session.id)
    assert logged_set.id == result.set_id
    assert logged_set.clip == result.clip
    assert logged_set.report.reps == report.reps
