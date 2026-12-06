"""Step 2 seam: a generated Session video in; calibration proposal and audio cues out."""

import pytest

from weightroom_cam.audio import Cue, RecordingSink
from weightroom_cam.depth import DepthCalibration
from weightroom_cam.session import CalibrationProposed, CalibrationStore, CueFired, Session, run_session
from weightroom_cam.synth import SquatScript, session_motion, write_video
from weightroom_cam.tracking import ColourTracker
from weightroom_cam.video import read_frames

FPS = 30.0


@pytest.fixture(scope="module")
def session_video(tmp_path_factory):
    path = tmp_path_factory.mktemp("live") / "session.avi"
    scripts = [SquatScript(rep_depths=[1.0]), SquatScript(rep_depths=[1.0, 0.97, 0.85])]
    motion = session_motion(scripts)
    write_video(path, motion)
    return path, motion, scripts[0]


def test_calibrate_then_lift_with_live_cues(session_video, tmp_path):
    path, motion, script = session_video
    sink = RecordingSink()
    store = CalibrationStore(tmp_path / "calibration.json")
    session = Session(FPS, sink, threshold=0.95, store=store)
    proposals = []

    def confirm(event):
        if isinstance(event, CalibrationProposed):
            proposals.append(event)
            session.confirm_calibration()

    events = run_session(read_frames(path), session, ColourTracker(), on_event=confirm)

    # Calibration from the empty-bar Set: Depth Line at that rep's bottom.
    (proposal,) = proposals
    standing = script.rack_height_px + script.unrack_lift_px
    assert proposal.calibration.standing_height == pytest.approx(standing, abs=1.5)
    assert proposal.calibration.depth_line == pytest.approx(standing - script.descent_px, abs=1.5)
    # The bottom frame shows the marker at the Depth Line.
    found = ColourTracker().locate(proposal.bottom_frame)
    assert proposal.bottom_frame.shape[0] - found.y == pytest.approx(proposal.calibration.depth_line, abs=1.5)

    # Cues during the working Set only: two good reps, then a short one.
    cues = [e for e in events if isinstance(e, CueFired)]
    assert sink.played == [Cue.DEPTH_REACHED, Cue.DEPTH_REACHED, Cue.SHORT_REP]
    working_reps = motion.reps[1:]
    for cue, rep in zip(cues, working_reps):
        assert rep.eccentric_start * FPS <= cue.frame <= rep.concentric_end * FPS

    # The confirmed calibration is saved for reuse.
    assert store.load() == proposal.calibration


def test_a_saved_calibration_can_be_reused_without_a_calibration_set(session_video, tmp_path):
    path, _motion, script = session_video
    store = CalibrationStore(tmp_path / "calibration.json")
    standing = script.rack_height_px + script.unrack_lift_px
    store.save(DepthCalibration(standing, standing - script.descent_px))
    sink = RecordingSink()
    session = Session(FPS, sink, threshold=0.95, store=store)

    assert session.reuse_saved_calibration()
    run_session(read_frames(path), session, ColourTracker())

    # Now the empty-bar Set is lifted against the saved calibration too.
    assert sink.played == [Cue.DEPTH_REACHED] * 3 + [Cue.SHORT_REP]
